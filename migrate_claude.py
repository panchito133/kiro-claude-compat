#!/usr/bin/env python
"""Migra un proyecto de Claude Code a Kiro (solo biblioteca estandar).

Por defecto SIMULA. Con --apply copia lo que es seguro y deja el resto como informe.

  python migrate_claude.py "C:\\Mi Proyecto"            # simulacion + informe en pantalla
  python migrate_claude.py "C:\\Mi Proyecto" --apply    # aplica

Que hace (solo archivos NUEVOS; nunca sobrescribe nada):
  .claude/skills/*          -> .kiro/skills/*            (mismo formato SKILL.md)
  .claude/agents/*.md       -> .kiro/agents/*.md         (traduce el campo tools)
  .mcp.json                 -> .kiro/settings/mcp.json   (fusiona servidores nuevos)
  CLAUDE.md con contenido   -> AGENTS.md                 (solo si no existe AGENTS.md)
  --undo [--apply]          deshace lo creado (manifiesto .kiro/kcc/migracion.json; mueve a undo-trash)
  permissions de settings   -> .kiro/kcc/permissions.from-claude.yaml  (PROPUESTA, para fusionar a mano)
Lo que no se puede traducir (hooks, comandos, estilos, rutas de memoria) va al informe
.kiro/kcc/migracion.md con el motivo y que hacer.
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
        self.created = []      # rutas (relativas al proyecto) creadas por la migracion
        self.mcp_added = []    # servidores anadidos a .kiro/settings/mcp.json
        self.memory_section = False  # se anadio el bloque KCC:memoria a AGENTS.md

    def ok(self, kind, msg):
        self.done.append((kind, msg))
        print(f"[{kind:8}] {msg}")

    def todo(self, msg):
        self.manual.append(msg)
        print(f"[a mano  ] {msg}")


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
            rep.todo(f"skill '{d.name}': no tiene SKILL.md, no se copia")
            continue
        target = dst / d.name
        if not target.exists():
            rep.ok("copiar", f"skill {d.name}")
            if apply:
                shutil.copytree(d, target)
                rep.created.append(target.relative_to(proj).as_posix())
        elif dirs_equal(d, target):
            rep.ok("igual", f"skill {d.name}")
        else:
            rep.todo(f"skill '{d.name}' ya existe en .kiro/skills y es distinto: revisa cual conservar")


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
        return None, "sin frontmatter"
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
            notes.append("herramientas sin equivalente: " + ", ".join(unknown))
        tools = kiro
    else:
        tools = ["read", "write", "shell"]  # Claude: sin campo tools = hereda todo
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
            rep.todo(f"agente '{f.name}' ya existe en .kiro/agents: no se toca")
            continue
        out, note = convert_agent(f.read_text(encoding="utf-8"), f.stem)
        if out is None:
            rep.todo(f"agente '{f.name}': {note}")
            continue
        rep.ok("traducir", f"agente {f.name}" + (f"  ({note})" if note else ""))
        if note:
            rep.todo(f"agente '{f.name}': {note}")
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
        rep.todo(f".mcp.json no es JSON valido ({e})")
        return
    dst = proj / ".kiro" / "settings" / "mcp.json"
    cur = {}
    if dst.exists():
        try:
            cur = json.loads(dst.read_text(encoding="utf-8"))
        except ValueError:
            rep.todo(".kiro/settings/mcp.json existe pero no es JSON valido: no se toca")
            return
    have = cur.setdefault("mcpServers", {})
    added = False
    for name, cfg in servers.items():
        if name in have:
            rep.ok("igual", f"mcp {name} (ya estaba)")
            continue
        rep.ok("copiar", f"mcp {name}")
        have[name] = cfg
        added = True
        rep.mcp_added.append(name)
        if re.search(r"\$\{|\bapi[_-]?key|token|secret", json.dumps(cfg), re.I):
            rep.todo(f"mcp '{name}': usa variables o claves; comprueba que Kiro las recibe (no se copian secretos de otro sitio)")
    if apply and added:
        existed = dst.exists()
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if not existed:
            rep.created.append(dst.relative_to(proj).as_posix())


def rule_to_pattern(entry):
    """'Bash(git push:*)' -> ('shell', 'git push *'); otras herramientas -> (None, entry)."""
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
            rep.todo(f".claude/{name} no es JSON valido")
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
                rep.todo(f".claude/{name}: '{key}' no tiene equivalente automatico en Kiro; revisalo a mano")
    if any(rules.values()):
        lines = ["# Propuesta generada desde .claude/settings*.json. NO esta aplicada.",
                 "# Copia lo que quieras al principio de ~/.kiro/settings/permissions.yaml (haz copia antes).",
                 "rules:"]
        for eff in ("deny", "ask", "allow"):
            if rules[eff]:
                lines += ["  - capability: shell", f"    effect: {eff}", "    match:"]
                lines += [f"      - {json.dumps(p)}" for p in rules[eff]]
        out = proj / ".kiro" / "kcc" / "permissions.from-claude.yaml"
        n = sum(len(v) for v in rules.values())
        rep.ok("proponer", f"{n} reglas de shell -> {out.relative_to(proj)} (para fusionar a mano)")
        if apply:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rep.created.append(out.relative_to(proj).as_posix())
    if other:
        rep.todo("permisos que no son de shell (Read/Edit/WebFetch/MCP...), sin traduccion: " + "; ".join(other[:8])
                 + (" ..." if len(other) > 8 else ""))
    if hooks_found:
        rep.todo("hooks en .claude/settings*.json: los eventos de Kiro (formato V2, .kiro/hooks/*.json) son distintos; "
                 "recrealos a mano. Ejemplo de hook valido: hooks/kcc-session-brief.json")


def migrate_instructions(proj, apply, rep):
    claude, agents = proj / "CLAUDE.md", proj / "AGENTS.md"
    if claude.exists():
        text = claude.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"@AGENTS\.md", text):
            rep.ok("igual", "CLAUDE.md ya apunta a AGENTS.md")
        elif agents.exists() and agents.read_text(encoding="utf-8").strip() == text:
            rep.ok("igual", "AGENTS.md ya contiene lo mismo que CLAUDE.md")
        elif agents.exists():
            rep.todo("existen CLAUDE.md y AGENTS.md con contenido propio: Kiro solo lee AGENTS.md; fusiona lo que falte")
        else:
            rep.ok("copiar", "CLAUDE.md -> AGENTS.md (CLAUDE.md queda igual)")
            if apply:
                agents.write_text(text + "\n", encoding="utf-8")
                rep.created.append("AGENTS.md")
            if "@" in text and re.search(r"^@\S+", text, re.M):
                rep.todo("CLAUDE.md usa imports '@archivo': Kiro no los expande en AGENTS.md; pega o enlaza ese contenido")
            if ".claude/" in text.replace("\\", "/"):
                rep.todo("CLAUDE.md menciona rutas '.claude/...': cambialas a '.kiro/...' en AGENTS.md si Kiro debe usarlas")
    elif not agents.exists():
        rep.todo("no hay CLAUDE.md ni AGENTS.md: se creara AGENTS.md solo con la memoria (si hay); anade tus reglas "
                 "(ver templates/AGENTS.md)")
    nested = [p for p in proj.rglob("CLAUDE.md")
              if p != claude and not {"node_modules", ".git", ".claude", ".kiro"} & set(p.parts)]
    for p in nested[:10]:
        rep.todo(f"{p.relative_to(proj)}: CLAUDE.md de subcarpeta; Kiro no lo carga solo (usa steering con fileMatch)")


MEM_BEGIN, MEM_END = "<!-- KCC:memoria:inicio -->", "<!-- KCC:memoria:fin -->"


def find_memory_dir(proj, override=None):
    """Memoria de Claude Code del proyecto: ~/.claude/projects/<ruta con - en vez de simbolos>/memory."""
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
    """Carpetas de memoria de Claude que PODRIAN ser de este proyecto (se movio/copio, otra ruta...).
    Puntua por cuantos tramos finales de la ruta coinciden (UNAB-Claude coincide con ...-ESC-UNAB-Claude)."""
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
    lines = [MEM_BEGIN, "## Memoria migrada de Claude Code",
             "<!-- Generado por KCC. Edita fuera de estas marcas; lo de dentro se regenera al migrar de nuevo. -->", ""]
    for n in always:
        lines += [f"### {n['name']}", f"_{n['description']}_" if n["description"] else "", "", n["body"], ""]
    if on_demand:
        lines += ["### Notas de proyecto y referencias",
                  "Hay notas de la memoria de Claude en `.kiro/kcc/memoria/` (indice: `.kiro/kcc/memoria/INDEX.md`). "
                  "Consultalas cuando la tarea lo requiera; pueden estar desactualizadas, verifica antes de fiarte.", ""]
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
            print("[memoria?] no hay memoria de Claude para esta ruta exacta, pero hay carpetas parecidas:")
            for i, c in enumerate(cands, 1):
                when = datetime.datetime.fromtimestamp(c["mtime"]).strftime("%Y-%m-%d")
                print(f"           {i}. {c['name']}  ({c['notes']} notas, ultima {when}, {c['score']} tramos de ruta en comun)")
            rep.todo("memoria posible en otra ruta: si alguna es de este proyecto, repite con --memory-dir \"<carpeta memory>\" "
                     "(rutas en ~/.claude/projects/<nombre>/memory). Pregunta al usuario cual es; no adivines")
        return
    notes = [read_note(p) for p in sorted(mdir.glob("*.md")) if p.name != "MEMORY.md"]
    always = [n for n in notes if n["type"] in ("feedback", "user")]
    on_demand = [n for n in notes if n["type"] not in ("feedback", "user")]
    if not notes:
        return
    for n in always:
        rep.ok("memoria", f"{n['name']} ({n['type']}) -> AGENTS.md (siempre cargada)")
    for n in on_demand:
        rep.ok("memoria", f"{n['name']} ({n['type'] or 'sin tipo'}) -> .kiro/kcc/memoria/ (a demanda)")
    rep.todo("revisa la memoria migrada: las notas pueden contener estado ya caducado; borra lo que sobre de AGENTS.md")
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
        out = proj / ".kiro" / "kcc" / "memoria"
        out.mkdir(parents=True, exist_ok=True)
        idx = ["# Indice de notas de proyecto (memoria de Claude Code)", "",
               "Pueden estar desactualizadas: verifica antes de fiarte.", ""]
        for n in on_demand:
            (out / n["file"]).write_text(n["body"] + "\n", encoding="utf-8")
            idx.append(f"- [{n['name']}]({n['file']}) - {n['description']} (modificada {n['modified'] or '?'})")
        (out / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
        rep.created.append(".kiro/kcc/memoria")


def report_unsupported(proj, rep):
    cmds = proj / ".claude" / "commands"
    if cmds.is_dir():
        names = [p.stem for p in cmds.glob("*.md")]
        if names:
            rep.todo(f"comandos slash ({len(names)}: {', '.join(names[:6])}): Kiro no los tiene; conviertelos en skills "
                     "o en steering con inclusion manual")
    if (proj / ".claude" / "output-styles").is_dir():
        rep.todo("output-styles: sin equivalente; pasa lo importante a AGENTS.md")
    if not find_memory_dir(proj) and not memory_candidates(proj):
        rep.todo("no encontre memoria de Claude para este proyecto; si la tienes en otra ruta, usa --memory-dir")


MANIFEST = Path(".kiro") / "kcc" / "migracion.json"


def undo(proj, apply):
    """Deshace lo que creo la migracion (segun el manifiesto). Mueve a .kiro/kcc/undo-trash, no borra."""
    mf = proj / MANIFEST
    if not mf.exists():
        sys.exit("No hay manifiesto de migracion en este proyecto: nada que deshacer.")
    data = json.loads(mf.read_text(encoding="utf-8"))
    trash = proj / ".kiro" / "kcc" / "undo-trash"
    for rel in data.get("created", []):
        if rel == MANIFEST.as_posix():
            continue
        p = proj / rel
        print(f"[{'quitar' if p.exists() else 'ausente':8}] {rel}")
        if apply and p.exists():
            dest = trash / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                shutil.rmtree(dest) if dest.is_dir() else dest.unlink()
            shutil.move(str(p), str(dest))
    ag = proj / "AGENTS.md"
    if data.get("memory_section") and ag.exists() and MEM_BEGIN in ag.read_text(encoding="utf-8"):
        print("[quitar  ] bloque de memoria en AGENTS.md")
        if apply:
            t = ag.read_text(encoding="utf-8")
            pre, rest = t.split(MEM_BEGIN, 1)
            post = rest.split(MEM_END, 1)[1]
            ag.write_text(pre.rstrip("\n") + ("\n" + post.lstrip("\n") if post.strip() else "\n"), encoding="utf-8")
    mcp = proj / ".kiro" / "settings" / "mcp.json"
    if data.get("mcp_added") and mcp.exists():
        cur = json.loads(mcp.read_text(encoding="utf-8"))
        for name in data["mcp_added"]:
            print(f"[quitar  ] mcp {name}")
            if apply:
                cur.get("mcpServers", {}).pop(name, None)
        if apply:
            mcp.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if apply:
        mf.unlink()
        print("Deshecho. Lo quitado esta en", trash, "(recuperable).")
    else:
        print("Nada tocado. Repite con --apply para deshacer.")


def main():
    ap = argparse.ArgumentParser(description="Migra un proyecto de Claude Code a Kiro")
    ap.add_argument("project")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-memory", action="store_true", help="no migrar la memoria de Claude")
    ap.add_argument("--memory-dir", help="carpeta de memoria de Claude (si no es la habitual)")
    ap.add_argument("--undo", action="store_true", help="deshace una migracion anterior (usa --apply para ejecutar)")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not proj.is_dir():
        sys.exit(f"No existe la carpeta: {proj}")
    if a.undo:
        return undo(proj, a.apply)
    has_files = any((proj / n).exists() for n in (".claude", "CLAUDE.md", ".mcp.json"))
    if not has_files and not (a.memory_dir or find_memory_dir(proj) or memory_candidates(proj)):
        sys.exit("No parece un proyecto de Claude Code: sin .claude, CLAUDE.md ni .mcp.json, y no encuentro memoria de Claude "
                 "para esta ruta. Si la memoria esta en otro sitio, usa --memory-dir.")
    print("MODO:", "APLICAR" if a.apply else "SIMULACION (no se escribe nada)", "| proyecto:", proj)
    rep = Report()
    for step in (migrate_instructions, migrate_skills, migrate_agents, migrate_mcp, migrate_permissions):
        step(proj, a.apply, rep)
    migrate_memory(proj, a.apply, rep, a.memory_dir, not a.no_memory)
    report_unsupported(proj, rep)
    if a.apply:
        out = proj / ".kiro" / "kcc" / "migracion.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Migracion Claude Code -> Kiro", "", "## Hecho"]
        lines += [f"- {k}: {m}" for k, m in rep.done] or ["- nada"]
        lines += ["", "## Para hacer a mano"] + [f"- [ ] {m}" for m in rep.manual]
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        mf = proj / MANIFEST
        old = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {"created": [], "mcp_added": []}
        created = old["created"] + [c for c in rep.created + [".kiro/kcc/migracion.md", MANIFEST.as_posix()] if c not in old["created"]]
        mf.write_text(json.dumps({"created": created, "mcp_added": old["mcp_added"] + rep.mcp_added,
                                         "memory_section": bool(old.get("memory_section") or rep.memory_section)}, indent=2) + "\n", encoding="utf-8")
        print("\nInforme guardado en", out)
    else:
        print("\nNada escrito. Repite con --apply para aplicar.")
    print("Despues: abre un chat NUEVO en Kiro en esa carpeta.")


if __name__ == "__main__":
    main()
