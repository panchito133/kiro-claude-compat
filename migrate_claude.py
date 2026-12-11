#!/usr/bin/env python
"""Migrates a Claude Code project to Kiro (standard library only).

By default it SIMULATES. With --apply it copies what is safe and leaves the rest in a report.

  python migrate_claude.py "C:\\My Project"            # dry run + report on screen
  python migrate_claude.py "C:\\My Project" --apply    # apply

What it does (NEW files only; it never overwrites anything):
  .claude/skills/*          -> .kiro/skills/*            (same SKILL.md format)
  .claude/agents/*.md       -> .kiro/agents/*.md         (converts the tools field)
  .mcp.json                 -> .kiro/settings/mcp.json   (merges new servers)
  CLAUDE.md with content    -> AGENTS.md                 (only if AGENTS.md does not exist)
  --undo [--apply]          undoes what was created (manifest .kiro/kcc/migration.json; moves to undo-trash)
  permissions in settings   -> .kiro/kcc/permissions.from-claude.yaml  (PROPOSAL, to merge by hand)
What cannot be converted (hooks, commands, styles, memory paths) goes into the report
.kiro/kcc/migration.md with the reason and what to do.
"""
import argparse
import filecmp
import json
import re
import shutil
import sys
from pathlib import Path

TOOL_MAP = {
    "read": "read", "grep": "read", "glob": "read", "ls": "read", "notebookread": "read",
    "edit": "write", "write": "write", "multiedit": "write", "notebookedit": "write",
    "bash": "shell", "powershell": "shell",
    "webfetch": "web", "websearch": "web",
}


class Report:
    def __init__(self):
        self.done, self.manual = [], []
        self.created = []      # paths (relative to the project) created by the migration
        self.mcp_added = []    # servers added to .kiro/settings/mcp.json
        self.memory_section = False  # the KCC:memoria block was added to AGENTS.md

    def ok(self, kind, msg):
        self.done.append((kind, msg))
        print(f"[{kind:8}] {msg}")

    def todo(self, msg):
        self.manual.append(msg)
        print(f"[manual  ] {msg}")


def dirs_equal(a, b):
    cmp = filecmp.dircmp(a, b)
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return False
    return all(dirs_equal(a / d, b / d) for d in cmp.common_dirs)


def migrate_skills(proj, apply, rep):
    src = proj / ".claude" / "skills"
    if not src.is_dir():
        return
    dst = proj / ".kiro" / "skills"
    for d in sorted(p for p in src.iterdir() if p.is_dir()):
        if not (d / "SKILL.md").exists():
            rep.todo(f"skill '{d.name}': has no SKILL.md, not copied")
            continue
        target = dst / d.name
        if not target.exists():
            rep.ok("copy", f"skill {d.name}")
            if apply:
                shutil.copytree(d, target)
                rep.created.append(target.relative_to(proj).as_posix())
        elif dirs_equal(d, target):
            rep.ok("same", f"skill {d.name}")
        else:
            rep.todo(f"skill '{d.name}' already exists in .kiro/skills and differs: review which one to keep")


def split_frontmatter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.S)
    if not m:
        return None, text
    fm = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep and not line.startswith((" ", "\t", "-")):
            fm[k.strip()] = v.strip()
    return fm, m.group(2)


def convert_agent(text, name):
    fm, body = split_frontmatter(text)
    if fm is None:
        return None, "no frontmatter"
    desc = fm.get("description", "").strip().strip("\"'") or name
    raw = fm.get("tools", "")
    notes = []
    if raw:
        names = [t.strip().strip("[]\"'") for t in raw.split(",")]
        kiro, unknown = [], []
        for t in names:
            base = re.sub(r"\(.*", "", t).lower()
            if base in TOOL_MAP:
                if TOOL_MAP[base] not in kiro:
                    kiro.append(TOOL_MAP[base])
            elif base and not base.startswith("mcp__"):
                unknown.append(t)
        if unknown:
            notes.append("tools with no equivalent: " + ", ".join(unknown))
        tools = kiro
    else:
        tools = ["read", "write", "shell"]  # Claude: no tools field = inherits everything
    out = "---\nname: %s\ndescription: %s\ntools: %s\n---\n%s" % (
        name, json.dumps(desc, ensure_ascii=False), json.dumps(tools), body)
    return out, "; ".join(notes)


def migrate_agents(proj, apply, rep):
    src = proj / ".claude" / "agents"
    if not src.is_dir():
        return
    dst = proj / ".kiro" / "agents"
    for f in sorted(src.glob("*.md")):
        target = dst / f.name
        if target.exists():
            rep.todo(f"agent '{f.name}' already exists in .kiro/agents: not touched")
            continue
        out, note = convert_agent(f.read_text(encoding="utf-8"), f.stem)
        if out is None:
            rep.todo(f"agent '{f.name}': {note}")
            continue
        rep.ok("convert", f"agent {f.name}" + (f"  ({note})" if note else ""))
        if note:
            rep.todo(f"agent '{f.name}': {note}")
        if apply:
            dst.mkdir(parents=True, exist_ok=True)
            target.write_text(out, encoding="utf-8")
            rep.created.append(target.relative_to(proj).as_posix())


def migrate_mcp(proj, apply, rep):
    src = proj / ".mcp.json"
    if not src.exists():
        return
    try:
        servers = json.loads(src.read_text(encoding="utf-8")).get("mcpServers", {})
    except ValueError as e:
        rep.todo(f".mcp.json is not valid JSON ({e})")
        return
    dst = proj / ".kiro" / "settings" / "mcp.json"
    cur = {}
    if dst.exists():
        try:
            cur = json.loads(dst.read_text(encoding="utf-8"))
        except ValueError:
            rep.todo(".kiro/settings/mcp.json exists but is not valid JSON: not touched")
            return
    have = cur.setdefault("mcpServers", {})
    added = False
    for name, cfg in servers.items():
        if name in have:
            rep.ok("same", f"mcp {name} (already there)")
            continue
        rep.ok("copy", f"mcp {name}")
        have[name] = cfg
        added = True
        rep.mcp_added.append(name)
        if re.search(r"\$\{|\bapi[_-]?key|token|secret", json.dumps(cfg), re.I):
            rep.todo(f"mcp '{name}': uses variables or keys; check that Kiro receives them (secrets from elsewhere are not copied)")
    if apply and added:
        existed = dst.exists()
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if not existed:
            rep.created.append(dst.relative_to(proj).as_posix())


def rule_to_pattern(entry):
    """'Bash(git push:*)' -> ('shell', 'git push *'); other tools -> (None, entry)."""
    m = re.match(r"^(\w+)(?:\((.*)\))?$", entry.strip())
    if not m:
        return None, entry
    tool, arg = m.group(1).lower(), m.group(2)
    if tool not in ("bash", "powershell"):
        return None, entry
    if arg is None or arg == "*":
        return "shell", "*"
    arg = arg[:-2] + " *" if arg.endswith(":*") else arg
    return "shell", arg


def migrate_permissions(proj, apply, rep):
    rules = {"deny": [], "ask": [], "allow": []}
    other = []
    hooks_found = False
    for name in ("settings.json", "settings.local.json"):
        f = proj / ".claude" / name
        if not f.exists():
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            rep.todo(f".claude/{name} is not valid JSON")
            continue
        for eff in rules:
            for e in data.get("permissions", {}).get(eff, []):
                cap, pat = rule_to_pattern(e)
                if cap and pat not in rules[eff]:
                    rules[eff].append(pat)
                elif not cap:
                    other.append(f"{eff}: {e}")
        if data.get("hooks"):
            hooks_found = True
        for key in ("env", "model", "statusLine", "outputStyle", "enabledPlugins", "enabledMcpjsonServers"):
            if data.get(key):
                rep.todo(f".claude/{name}: '{key}' has no automatic equivalent in Kiro; review it by hand")
    if any(rules.values()):
        lines = ["# Proposal generated from .claude/settings*.json. NOT applied.",
                 "# Copy what you want to the top of ~/.kiro/settings/permissions.yaml (make a backup first).",
                 "rules:"]
        for eff in ("deny", "ask", "allow"):
            if rules[eff]:
                lines += ["  - capability: shell", f"    effect: {eff}", "    match:"]
                lines += [f"      - {json.dumps(p)}" for p in rules[eff]]
        out = proj / ".kiro" / "kcc" / "permissions.from-claude.yaml"
        n = sum(len(v) for v in rules.values())
        rep.ok("propose", f"{n} shell rules -> {out.relative_to(proj)} (to merge by hand)")
        if apply:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rep.created.append(out.relative_to(proj).as_posix())
    if other:
        rep.todo("non-shell permissions (Read/Edit/WebFetch/MCP...), no conversion: " + "; ".join(other[:8])
                 + (" ..." if len(other) > 8 else ""))
    if hooks_found:
        rep.todo("hooks in .claude/settings*.json: Kiro's events (V2 format, .kiro/hooks/*.json) are different; "
                 "recreate them by hand. Example of a valid hook: hooks/kcc-session-brief.json")


def migrate_instructions(proj, apply, rep):
    claude, agents = proj / "CLAUDE.md", proj / "AGENTS.md"
    if claude.exists():
        text = claude.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"@AGENTS\.md", text):
            rep.ok("same", "CLAUDE.md already points to AGENTS.md")
        elif agents.exists() and agents.read_text(encoding="utf-8").strip() == text:
            rep.ok("same", "AGENTS.md already has the same content as CLAUDE.md")
        elif agents.exists():
            rep.todo("CLAUDE.md and AGENTS.md both exist with their own content: Kiro only reads AGENTS.md; merge what is missing")
        else:
            rep.ok("copy", "CLAUDE.md -> AGENTS.md (CLAUDE.md stays as is)")
            if apply:
                agents.write_text(text + "\n", encoding="utf-8")
                rep.created.append("AGENTS.md")
            if "@" in text and re.search(r"^@\S+", text, re.M):
                rep.todo("CLAUDE.md uses '@file' imports: Kiro does not expand them in AGENTS.md; paste or link that content")
            if ".claude/" in text.replace("\\", "/"):
                rep.todo("CLAUDE.md mentions paths '.claude/...': change them to '.kiro/...' in AGENTS.md if Kiro should use them")
    elif not agents.exists():
        rep.todo("there is no CLAUDE.md or AGENTS.md: AGENTS.md will be created with the memory only (if any); add your rules "
                 "(see templates/AGENTS.md)")
    nested = [p for p in proj.rglob("CLAUDE.md")
              if p != claude and not {"node_modules", ".git", ".claude", ".kiro"} & set(p.parts)]
    for p in nested[:10]:
        rep.todo(f"{p.relative_to(proj)}: subfolder CLAUDE.md; Kiro does not load it on its own (use steering with fileMatch)")


MEM_BEGIN, MEM_END = "<!-- KCC:memoria:inicio -->", "<!-- KCC:memoria:fin -->"


def find_memory_dir(proj, override=None):
    """Claude Code memory of the project: ~/.claude/projects/<path with - instead of symbols>/memory."""
    if override:
        return Path(override)
    base = Path.home() / ".claude" / "projects"
    if not base.is_dir():
        return None
    want = re.sub(r"[^A-Za-z0-9]", "-", str(proj)).lower()
    for d in base.iterdir():
        if d.name.lower() == want and (d / "memory").is_dir():
            return d / "memory"
    return None


def memory_candidates(proj, limit=5):
    """Claude memory folders that COULD belong to this project (moved/copied, different path...).
    Scores by how many trailing path segments match (UNAB-Claude matches ...-ESC-UNAB-Claude)."""
    base = Path.home() / ".claude" / "projects"
    if not base.is_dir():
        return []
    want = re.sub(r"[^A-Za-z0-9]", "-", str(proj)).lower()
    exact = find_memory_dir(proj)
    mine = [t for t in want.split("-") if t][::-1]
    out = []
    for d in base.iterdir():
        mem = d / "memory"
        if not mem.is_dir() or (exact and mem == exact):
            continue
        notes = [p for p in mem.glob("*.md") if p.name != "MEMORY.md"]
        if not notes:
            continue
        theirs = [t for t in d.name.lower().split("-") if t][::-1]
        score = 0
        for a, b in zip(mine, theirs):
            if a != b:
                break
            score += 1
        if score:
            out.append({"mem": mem, "score": score, "notes": len(notes),
                        "mtime": max(p.stat().st_mtime for p in notes), "name": d.name})
    out.sort(key=lambda c: (-c["score"], -c["mtime"]))
    return out[:limit]


def read_note(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.S)
    head, body = (m.group(1), m.group(2).strip()) if m else ("", text.strip())

    def field(k):
        mm = re.search(r"^\s*%s:\s*(.+)$" % k, head, re.M)
        return mm.group(1).strip().strip("\"'") if mm else ""
    return {"file": path.name, "name": field("name") or path.stem, "description": field("description"),
            "type": field("type").lower(), "modified": field("modified")[:10], "body": body}


def render_memory_block(always, on_demand):
    lines = [MEM_BEGIN, "## Memory migrated from Claude Code",
             "<!-- Generated by KCC. Edit outside these markers; what is inside is regenerated when you migrate again. -->", ""]
    for n in always:
        lines += [f"### {n['name']}", f"_{n['description']}_" if n["description"] else "", "", n["body"], ""]
    if on_demand:
        lines += ["### Project notes and references",
                  "There are notes from Claude's memory in `.kiro/kcc/memory/` (index: `.kiro/kcc/memory/INDEX.md`). "
                  "Consult them when the task requires it; they may be outdated, so verify before relying on them.", ""]
    lines.append(MEM_END)
    return "\n".join(lines) + "\n"


def migrate_memory(proj, apply, rep, override=None, enabled=True):
    if not enabled:
        return
    mdir = find_memory_dir(proj, override)
    if not mdir or not mdir.is_dir():
        import datetime
        cands = memory_candidates(proj)
        if cands:
            print("[memory?] no Claude memory for this exact path, but there are similar folders:")
            for i, c in enumerate(cands, 1):
                when = datetime.datetime.fromtimestamp(c["mtime"]).strftime("%Y-%m-%d")
                print(f"          {i}. {c['name']}  ({c['notes']} notes, latest {when}, {c['score']} path segments in common)")
            rep.todo("possible memory under another path: if one of them belongs to this project, repeat with --memory-dir \"<memory folder>\" "
                     "(paths in ~/.claude/projects/<name>/memory). Ask the user which one it is; do not guess")
        return
    notes = [read_note(p) for p in sorted(mdir.glob("*.md")) if p.name != "MEMORY.md"]
    always = [n for n in notes if n["type"] in ("feedback", "user")]
    on_demand = [n for n in notes if n["type"] not in ("feedback", "user")]
    if not notes:
        return
    for n in always:
        rep.ok("memory", f"{n['name']} ({n['type']}) -> AGENTS.md (always loaded)")
    for n in on_demand:
        rep.ok("memory", f"{n['name']} ({n['type'] or 'no type'}) -> .kiro/kcc/memory/ (on demand)")
    rep.todo("review the migrated memory: notes may contain already stale state; delete what is not needed from AGENTS.md")
    if not apply:
        return
    agents = proj / "AGENTS.md"
    block = render_memory_block(always, on_demand)
    cur = agents.read_text(encoding="utf-8") if agents.exists() else "# Project rules\n\n"
    if not agents.exists():
        rep.created.append("AGENTS.md")
    if MEM_BEGIN in cur and MEM_END in cur:
        pre, rest = cur.split(MEM_BEGIN, 1)
        post = rest.split(MEM_END, 1)[1].lstrip("\n")
        new = pre + block + ("\n" + post if post else "")
    else:
        new = cur.rstrip("\n") + ("\n\n" if cur else "") + block
    agents.write_text(new, encoding="utf-8")
    rep.memory_section = True
    if on_demand:
        out = proj / ".kiro" / "kcc" / "memory"
        out.mkdir(parents=True, exist_ok=True)
        idx = ["# Index of project notes (Claude Code memory)", "",
               "They may be outdated: verify before relying on them.", ""]
        for n in on_demand:
            (out / n["file"]).write_text(n["body"] + "\n", encoding="utf-8")
            idx.append(f"- [{n['name']}]({n['file']}) - {n['description']} (modified {n['modified'] or '?'})")
        (out / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
        rep.created.append(".kiro/kcc/memory")


def report_unsupported(proj, rep):
    cmds = proj / ".claude" / "commands"
    if cmds.is_dir():
        names = [p.stem for p in cmds.glob("*.md")]
        if names:
            rep.todo(f"slash commands ({len(names)}: {', '.join(names[:6])}): Kiro does not have them; turn them into skills "
                     "or into steering with manual inclusion")
    if (proj / ".claude" / "output-styles").is_dir():
        rep.todo("output-styles: no equivalent; move the important parts to AGENTS.md")
    if not find_memory_dir(proj) and not memory_candidates(proj):
        rep.todo("no Claude memory found for this project; if you have it elsewhere, use --memory-dir")


MANIFEST = Path(".kiro") / "kcc" / "migration.json"


def undo(proj, apply):
    """Undoes what the migration created (per the manifest). Moves to .kiro/kcc/undo-trash, does not delete."""
    mf = proj / MANIFEST
    if not mf.exists():
        sys.exit("No migration manifest in this project: nothing to undo.")
    data = json.loads(mf.read_text(encoding="utf-8"))
    trash = proj / ".kiro" / "kcc" / "undo-trash"
    for rel in data.get("created", []):
        if rel == MANIFEST.as_posix():
            continue
        p = proj / rel
        print(f"[{'remove' if p.exists() else 'absent':8}] {rel}")
        if apply and p.exists():
            dest = trash / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                shutil.rmtree(dest) if dest.is_dir() else dest.unlink()
            shutil.move(str(p), str(dest))
    ag = proj / "AGENTS.md"
    if data.get("memory_section") and ag.exists() and MEM_BEGIN in ag.read_text(encoding="utf-8"):
        print("[remove  ] memory block in AGENTS.md")
        if apply:
            t = ag.read_text(encoding="utf-8")
            pre, rest = t.split(MEM_BEGIN, 1)
            post = rest.split(MEM_END, 1)[1]
            ag.write_text(pre.rstrip("\n") + ("\n" + post.lstrip("\n") if post.strip() else "\n"), encoding="utf-8")
    mcp = proj / ".kiro" / "settings" / "mcp.json"
    if data.get("mcp_added") and mcp.exists():
        cur = json.loads(mcp.read_text(encoding="utf-8"))
        for name in data["mcp_added"]:
            print(f"[remove  ] mcp {name}")
            if apply:
                cur.get("mcpServers", {}).pop(name, None)
        if apply:
            mcp.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if apply:
        mf.unlink()
        print("Undone. What was removed is in", trash, "(recoverable).")
    else:
        print("Nothing touched. Repeat with --apply to undo.")


def main():
    ap = argparse.ArgumentParser(description="Migrates a Claude Code project to Kiro")
    ap.add_argument("project")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-memory", action="store_true", help="do not migrate Claude's memory")
    ap.add_argument("--memory-dir", help="Claude memory folder (if it is not the usual one)")
    ap.add_argument("--undo", action="store_true", help="undo a previous migration (use --apply to execute)")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not proj.is_dir():
        sys.exit(f"Folder does not exist: {proj}")
    if a.undo:
        return undo(proj, a.apply)
    has_files = any((proj / n).exists() for n in (".claude", "CLAUDE.md", ".mcp.json"))
    if not has_files and not (a.memory_dir or find_memory_dir(proj) or memory_candidates(proj)):
        sys.exit("This does not look like a Claude Code project: no .claude, CLAUDE.md or .mcp.json, and I cannot find Claude memory "
                 "for this path. If the memory is elsewhere, use --memory-dir.")
    print("MODE:", "APPLY" if a.apply else "DRY RUN (nothing is written)", "| project:", proj)
    rep = Report()
    for step in (migrate_instructions, migrate_skills, migrate_agents, migrate_mcp, migrate_permissions):
        step(proj, a.apply, rep)
    migrate_memory(proj, a.apply, rep, a.memory_dir, not a.no_memory)
    report_unsupported(proj, rep)
    if a.apply:
        out = proj / ".kiro" / "kcc" / "migration.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Claude Code -> Kiro migration", "", "## Done"]
        lines += [f"- {k}: {m}" for k, m in rep.done] or ["- nothing"]
        lines += ["", "## To do by hand"] + [f"- [ ] {m}" for m in rep.manual]
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        mf = proj / MANIFEST
        old = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {"created": [], "mcp_added": []}
        created = old["created"] + [c for c in rep.created + [".kiro/kcc/migration.md", MANIFEST.as_posix()] if c not in old["created"]]
        mf.write_text(json.dumps({"created": created, "mcp_added": old["mcp_added"] + rep.mcp_added,
                                         "memory_section": bool(old.get("memory_section") or rep.memory_section)}, indent=2) + "\n", encoding="utf-8")
        print("\nReport saved in", out)
    else:
        print("\nNothing written. Repeat with --apply to apply.")
    print("Afterwards: open a NEW chat in Kiro in that folder.")


if __name__ == "__main__":
    main()
