#!/usr/bin/env python
"""Instalador del kit KCC (Kiro Claude Compatibility). Solo libreria estandar.

Por defecto SIMULA (no escribe nada). Usa --apply para copiar de verdad.

  python install.py                         # simulacion
  python install.py --apply                 # instala steering, agentes y skill-manager en ~/.kiro
  python install.py --apply --workspace "C:\\Mi Proyecto"   # ademas AGENTS.md/CLAUDE.md
  python install.py --uninstall --apply     # quita lo que instalo este kit
  python install.py --migrate "C:\\Mi Proyecto" [--apply]   # migra un proyecto de Claude Code (--uninstall lo deshace)

Nunca toca permissions.yaml: permissions/permissions.recommended.yaml se fusiona a mano.
Si un destino ya existe y es distinto, se guarda copia en ~/.kiro/kcc/backup/<fecha>/.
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

# (carpeta del kit, destino)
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

# Skills que instala el kit: nombre -> archivos extra (origen en el kit, ruta dentro del skill).
# claude-to-kiro lleva su propia copia de migrate_claude.py para seguir funcionando si se borra el clon.
SKILLS = {
    "skill-manager": [],
    "claude-to-kiro": [(KIT / "migrate_claude.py", "scripts/migrate_claude.py")],
}


def skill_files(name="skill-manager"):
    """(ruta relativa, bytes) de un skill del kit; en SKILL.md {{SKILL_DIR}} pasa a la ruta real instalada."""
    src, dst = KIT / "skills" / name, KIRO / "skills" / name
    out = []
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file() or "__pycache__" in rel.parts or p.suffix == ".pyc":
            continue
        data = p.read_bytes().replace(b"\r\n", b"\n")  # git en Windows puede poner CRLF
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
        states.append("nuevo" if not dst.exists() else ("igual" if dst.read_bytes().replace(b"\r\n", b"\n") == data else "difiere"))
    for (rel, _), st in zip(files, states):
        print(f"[{st:7}] skills/{name}/{rel.as_posix()} -> {dst_dir / rel}")
    if not apply or all(s == "igual" for s in states):
        return
    if dst_dir.exists() and "difiere" in states:
        BACKUP.mkdir(parents=True, exist_ok=True)
        shutil.copytree(dst_dir, BACKUP / (name + "-" + datetime.datetime.now().strftime("%H%M%S")))
        print("          copia de seguridad de la version anterior en", BACKUP)
    for (rel, data), st in zip(files, states):
        if st != "igual":
            dst = dst_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)


def uninstall_skill(apply):
    for name in SKILLS:
        dst_dir = KIRO / "skills" / name
        if not dst_dir.exists():
            continue
        print(f"[quitar ] {dst_dir}")
        if apply:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst_dir), str(BACKUP / (name + "-" + datetime.datetime.now().strftime("%H%M%S"))))


HOOK_SRC = KIT / "hooks" / "kcc-session-brief.json"
LEGACY_HOOK = "kcc-session-brief.kiro.hook"  # formato antiguo: Kiro 1.6.42 ya no lo lee


def render_hook(workspace):
    """Plantilla del hook con las rutas reales; se valida como JSON antes de escribir nada."""
    text = HOOK_SRC.read_text(encoding="utf-8")
    text = text.replace("{{SCRIPT}}", (SKILL_DST / "scripts" / "kcc_session.py").as_posix())
    text = text.replace("{{WORKSPACE}}", Path(workspace).resolve().as_posix())
    json.loads(text)
    return text


def install_hook(workspace, apply):
    dst = Path(workspace).resolve() / ".kiro" / "hooks" / HOOK_SRC.name
    text = render_hook(workspace)
    st = "nuevo" if not dst.exists() else ("igual" if dst.read_text(encoding="utf-8") == text else "difiere")
    print(f"[{st:7}] hooks/{HOOK_SRC.name} -> {dst}")
    legacy = dst.parent / LEGACY_HOOK
    if legacy.exists():
        print(f"[quitar ] {legacy} (formato antiguo)")
        if apply:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(legacy), str(BACKUP / legacy.name))
    if not apply or st == "igual":
        return
    if st == "difiere":
        BACKUP.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dst, BACKUP / dst.name)
        print(f"          copia de seguridad en {BACKUP / dst.name}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8", newline="\n")


def uninstall_hook(workspace, apply):
    for name in (HOOK_SRC.name, LEGACY_HOOK):
        dst = Path(workspace).resolve() / ".kiro" / "hooks" / name
        if dst.exists():
            print(f"[quitar ] {dst}")
            if apply:
                BACKUP.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(BACKUP / dst.name))


def status(src, dst):
    if not dst.exists():
        return "nuevo"
    same = src.read_bytes().replace(b"\r\n", b"\n") == dst.read_bytes().replace(b"\r\n", b"\n")
    return "igual" if same else "difiere"  # ignora CRLF/LF: git en Windows cambia los saltos de linea


def install(items, apply):
    for src, dst in items:
        st = status(src, dst)
        print(f"[{st:7}] {src.relative_to(KIT)} -> {dst}")
        if st == "igual" or not apply:
            continue
        if st == "difiere":
            if dst.name in ("AGENTS.md", "CLAUDE.md"):
                print("          (existe y es distinto: NO se sobrescribe; fusionar a mano)")
                continue
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, BACKUP / dst.name)
            print(f"          copia de seguridad en {BACKUP / dst.name}")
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
        print("Nada que quitar.")
    for dst in targets:
        print(f"[quitar ] {dst}")
        if apply:
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(BACKUP / dst.name))
    if apply and targets:
        print(f"Movidos a {BACKUP} (recuperables).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="escribir de verdad (sin esto solo simula)")
    ap.add_argument("--workspace", type=Path, help="carpeta donde copiar AGENTS.md y CLAUDE.md")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--no-memory", action="store_true", help="con --migrate: no migrar la memoria de Claude")
    ap.add_argument("--migrate", type=Path, metavar="PROYECTO",
                    help="migra un proyecto de Claude Code a Kiro (ver migrate_claude.py); con --uninstall lo deshace")
    args = ap.parse_args()

    if args.migrate:
        import migrate_claude
        sys.argv = ["migrate_claude.py", str(args.migrate)] + (["--apply"] if args.apply else []) + (["--undo"] if args.uninstall else []) + (["--no-memory"] if args.no_memory else [])
        return migrate_claude.main()

    print("MODO:", "APLICAR" if args.apply else "SIMULACION (no se escribe nada)")
    print("Destino global:", KIRO)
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
        print("\nNada se ha modificado. Repite con --apply para instalar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
