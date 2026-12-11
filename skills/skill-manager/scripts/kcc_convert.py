#!/usr/bin/env python
"""Local Claude -> Kiro skill converter (F2). Standard library only.

  python kcc_convert.py <skill-folder> [<skill-folder> ...] --dest <kiro-skills-folder>
        [--skill-dir-as <path>] [--python python] [--apply]

Dry run by default; --apply writes. Never modifies the original.
Changes (all listed on screen):
  - ${CLAUDE_SKILL_DIR}  -> <relative-dest>/<name>   (see --skill-dir-as)
  - $ARGUMENTS           -> equivalent natural-language phrase
  - python3              -> --python (default "python", valid on Windows)
  - argument-hint        -> metadata.argument_hint
  - allowed-tools, model, effort, context, agent, disable-model-invocation,
    user-invocable, paths, hooks -> warned about (not translated automatically in this version)
All other skill files (scripts, examples) are copied as-is.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

ARGS_TEXT = "the text the user typed after `/{name}` (or, if blank, their request in the chat)"
UNSUPPORTED = ("allowed-tools", "disallowed-tools", "model", "effort", "context", "agent",
               "disable-model-invocation", "user-invocable", "paths", "hooks", "shell", "background")


def split_front_matter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        raise ValueError("SKILL.md has no front-matter")
    return m.group(1), text[m.end():]


def top_level_keys(fm):
    return [ln.split(":", 1)[0] for ln in fm.splitlines() if re.match(r"^[A-Za-z_-]+:", ln)]


def convert(src, dest_root, skill_dir_as, python_cmd, name=None):
    text = (src / "SKILL.md").read_text(encoding="utf-8")
    fm, body = split_front_matter(text)
    name = name or src.name
    if not re.fullmatch(r"[a-z0-9-]{1,64}", name):
        raise ValueError(f"folder name not valid for Kiro: {name}")
    changes, warnings = [], []

    keys = top_level_keys(fm)
    for k in keys:
        if k in UNSUPPORTED:
            warnings.append(f"field '{k}' has no automatic translation (left as-is in the front-matter)")

    # argument-hint -> metadata.argument_hint
    hint = re.search(r'^argument-hint:\s*(.*)$', fm, re.M)
    if hint:
        fm = re.sub(r'^argument-hint:.*\n?', '', fm, flags=re.M).rstrip("\n")
        value = hint.group(1).strip()
        if "metadata:" in fm:
            warnings.append("'metadata:' already existed; argument_hint was NOT added")
        else:
            fm += f"\nmetadata:\n  argument_hint: {value}"
            changes.append("argument-hint -> metadata.argument_hint")

    skill_dir = f"{skill_dir_as.rstrip('/')}/{name}"
    n = body.count("${CLAUDE_SKILL_DIR}")
    body = body.replace("${CLAUDE_SKILL_DIR}", skill_dir)
    if n:
        changes.append(f"{n}x ${{CLAUDE_SKILL_DIR}} -> {skill_dir}")

    n = body.count("$ARGUMENTS")
    body = body.replace("$ARGUMENTS", ARGS_TEXT.format(name=name))
    if n:
        changes.append(f"{n}x $ARGUMENTS -> natural-language phrase")

    if python_cmd != "python3":
        n = len(re.findall(r"\bpython3\b", body))
        body = re.sub(r"\bpython3\b", python_cmd, body)
        if n:
            changes.append(f"{n}x python3 -> {python_cmd}")

    new_text = f"---\n{fm}\n---\n{body}"
    return name, new_text, changes, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skills", nargs="+", type=Path)
    ap.add_argument("--dest", required=True, type=Path, help="Kiro skills folder (e.g. .kiro/skills)")
    ap.add_argument("--skill-dir-as", default=".kiro/skills", help="path skills use to refer to themselves")
    ap.add_argument("--python", default="python")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    print("MODE:", "APPLY" if a.apply else "DRY RUN")
    bad = 0
    for src in a.skills:
        try:
            name, new_text, changes, warnings = convert(src, a.dest, a.skill_dir_as, a.python)
        except Exception as e:
            print(f"[ERROR  ] {src}: {e}")
            bad += 1
            continue
        out = a.dest / name
        print(f"[{'exists' if out.exists() else 'new':7}] {name} -> {out}")
        for c in changes:
            print(f"          change: {c}")
        for w in warnings:
            print(f"          WARNING: {w}")
        if not a.apply:
            continue
        if out.exists():
            print("          already exists: skipped (delete or rename the folder to reconvert)")
            continue
        shutil.copytree(src, out, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (out / "SKILL.md").write_text(new_text, encoding="utf-8", newline="\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
