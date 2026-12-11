#!/usr/bin/env python
"""Installer for the KCC kit (Kiro Claude Compatibility). Standard library only.

By default it SIMULATES (writes nothing). Use --apply to really copy.

  python install.py                         # dry run
  python install.py --apply                 # installs steering, agents and skill-manager into ~/.kiro
  python install.py --apply --workspace "C:\\My Project"   # also AGENTS.md/CLAUDE.md
  python install.py --uninstall --apply     # removes what this kit installed
  python install.py --migrate "C:\\My Project" [--apply]   # migrates a Claude Code project (--uninstall undoes it)

It never touches permissions.yaml: permissions/permissions.recommended.yaml is merged by hand.
If a destination already exists and differs, a copy is saved in ~/.kiro/kcc/backup/<date>/.
"""
import argparse
import datetime
import json
import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
KIRO = Path.home() / ".kiro"
BACKUP = KIRO / "kcc" / "backup" / datetime.date.today().isoformat()

# (kit folder, destination)
GLOBAL_MAP = [
    (KIT / "steering", KIRO / "steering"),
    (KIT / "agents", KIRO / "agents"),
]


def plan_copies(workspace):
    items = []
    for src_dir, dst_dir in GLOBAL_MAP:
        for src in sorted(src_dir.glob("*.md")):
            items.append((src, dst_dir / src.name))
    if workspace:
        for name in ("AGENTS.md", "CLAUDE.md"):
            items.append((KIT / "templates" / name, workspace / name))
    return items


SKILL_SRC = KIT / "skills" / "skill-manager"
SKILL_DST = KIRO / "skills" / "skill-manager"

# Skills installed by the kit: name -> extra files (source in the kit, path inside the skill).
# claude-to-kiro ships its own copy of migrate_claude.py so it keeps working if the clone is deleted.
SKILLS = {
    "skill-manager": [],
    "claude-to-kiro": [(KIT / "migrate_claude.py", "scripts/migrate_claude.py")],
}


def skill_files(name="skill-manager"):
    """(relative path, bytes) of a kit skill; in SKILL.md {{SKILL_DIR}} becomes the real installed path."""
    src, dst = KIT / "skills" / name, KIRO / "skills" / name
    out = []
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file() or "__pycache__" in rel.parts or p.suffix == ".pyc":
            continue
        data = p.read_bytes().replace(b"\r\n", b"\n")  # git on Windows may add CRLF
        if rel.as_posix() == "SKILL.md":
            data = data.replace(b"{{SKILL_DIR}}", dst.as_posix().encode("utf-8"))
        out.append((rel, data))
    for extra_src, extra_rel in SKILLS[name]:
        out.append((Path(extra_rel), extra_src.read_bytes().replace(b"\r\n", b"\n")))
    return out


def install_skill(apply):
    for name in SKILLS:
        install_one_skill(name, apply)


def install_one_skill(name, apply):
    dst_dir = KIRO / "skills" / name
    files = skill_files(name)
    states = []
    for rel, data in files:
        dst = dst_dir / rel
        states.append("new" if not dst.exists() else ("same" if dst.read_bytes().replace(b"\r\n", b"\n") == data else "differs"))
    for (rel, _), st in zip(files, states):
        print(f"[{st:7}] skills/{name}/{rel.as_posix()} -> {dst_dir / rel}")
    if not apply or all(s == "same" for s in states):
        return
    if dst_dir.exists() and "differs" in states:
        BACKUP.mkdir(parents=True, exist_ok=True)
        shutil.copytree(dst_dir, BACKUP / (name + "-" + datetime.datetime.now().strftime("%H%M%S")))
        print("          backup of the previous version in", BACKUP)
    for (rel, data), st in zip(files, states):
        if st != "same":
            dst = dst_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)


def uninstall_skill(apply):
    for name in SKILLS:
        dst_dir = KIRO / "skills" / name
        if not dst_dir.exists():
            continue
        print(f"[remove ] {dst_dir}")
        if apply:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst_dir), str(BACKUP / (name + "-" + datetime.datetime.now().strftime("%H%M%S"))))


HOOK_SRC = KIT / "hooks" / "kcc-session-brief.json"
LEGACY_HOOK = "kcc-session-brief.kiro.hook"  # old format: Kiro 1.6.42 no longer reads it


def render_hook(workspace):
    """Hook template with the real paths; validated as JSON before anything is written."""
    text = HOOK_SRC.read_text(encoding="utf-8")
    text = text.replace("{{SCRIPT}}", (SKILL_DST / "scripts" / "kcc_session.py").as_posix())
    text = text.replace("{{WORKSPACE}}", Path(workspace).resolve().as_posix())
    json.loads(text)
    return text


def install_hook(workspace, apply):
    dst = Path(workspace).resolve() / ".kiro" / "hooks" / HOOK_SRC.name
    text = render_hook(workspace)
    st = "new" if not dst.exists() else ("same" if dst.read_text(encoding="utf-8") == text else "differs")
    print(f"[{st:7}] hooks/{HOOK_SRC.name} -> {dst}")
    legacy = dst.parent / LEGACY_HOOK
    if legacy.exists():
        print(f"[remove ] {legacy} (old format)")
        if apply:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(legacy), str(BACKUP / legacy.name))
    if not apply or st == "same":
        return
    if st == "differs":
        BACKUP.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dst, BACKUP / dst.name)
        print(f"          backup in {BACKUP / dst.name}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8", newline="\n")


def uninstall_hook(workspace, apply):
    for name in (HOOK_SRC.name, LEGACY_HOOK):
        dst = Path(workspace).resolve() / ".kiro" / "hooks" / name
        if dst.exists():
            print(f"[remove ] {dst}")
            if apply:
                BACKUP.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(BACKUP / dst.name))


def status(src, dst):
    if not dst.exists():
        return "new"
    same = src.read_bytes().replace(b"\r\n", b"\n") == dst.read_bytes().replace(b"\r\n", b"\n")
    return "same" if same else "differs"  # ignores CRLF/LF: git on Windows changes line endings


def install(items, apply):
    for src, dst in items:
        st = status(src, dst)
        print(f"[{st:7}] {src.relative_to(KIT)} -> {dst}")
        if st == "same" or not apply:
            continue
        if st == "differs":
            if dst.name in ("AGENTS.md", "CLAUDE.md"):
                print("          (exists and differs: NOT overwritten; merge by hand)")
                continue
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, BACKUP / dst.name)
            print(f"          backup in {BACKUP / dst.name}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def uninstall(apply):
    targets = []
    for src_dir, dst_dir in GLOBAL_MAP:
        for src in sorted(src_dir.glob("*.md")):
            dst = dst_dir / src.name
            if dst.exists():
                targets.append(dst)
    if not targets:
        print("Nothing to remove.")
    for dst in targets:
        print(f"[remove ] {dst}")
        if apply:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(BACKUP / dst.name))
    if apply and targets:
        print(f"Moved to {BACKUP} (recoverable).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="really write (without this it only simulates)")
    ap.add_argument("--workspace", type=Path, help="folder to copy AGENTS.md and CLAUDE.md into")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--no-memory", action="store_true", help="with --migrate: do not migrate Claude's memory")
    ap.add_argument("--migrate", type=Path, metavar="PROJECT",
                    help="migrate a Claude Code project to Kiro (see migrate_claude.py); with --uninstall it undoes it")
    args = ap.parse_args()

    if args.migrate:
        import migrate_claude
        sys.argv = ["migrate_claude.py", str(args.migrate)] + (["--apply"] if args.apply else []) + (["--undo"] if args.uninstall else []) + (["--no-memory"] if args.no_memory else [])
        return migrate_claude.main()

    print("MODE:", "APPLY" if args.apply else "DRY RUN (nothing is written)")
    print("Global destination:", KIRO)
    if args.uninstall:
        uninstall(args.apply)
        uninstall_skill(args.apply)
        if args.workspace:
            uninstall_hook(args.workspace, args.apply)
    else:
        install(plan_copies(args.workspace), args.apply)
        install_skill(args.apply)
        if args.workspace:
            install_hook(args.workspace, args.apply)
    if not args.apply:
        print("\nNothing was modified. Repeat with --apply to install.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
