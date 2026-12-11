#!/usr/bin/env python
"""kcc_audit: auditor de seguridad estatico para skills de terceros. Solo libreria estandar.

NUNCA ejecuta nada del skill: solo lee archivos como texto/bytes.
Niveles: OK < REVISAR < BLOQUEAR.   Uso:  python kcc_audit.py <carpeta-del-skill> [--json]
"""
import json
import re
import sys
from pathlib import Path

OK, REVISAR, BLOQUEAR = "OK", "REVISAR", "BLOQUEAR"
RANK = {OK: 0, REVISAR: 1, BLOQUEAR: 2}

SCRIPT_EXT = {".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".ps1", ".psm1"}
TEXT_EXT = SCRIPT_EXT | {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini", ".csv", ".html",
                         ".css", ".xml", ".svg", ".rst", ""}
EXEC_BIN_EXT = {".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".com", ".msi", ".scr", ".pif", ".vbs",
                ".vbe", ".jar", ".apk", ".app", ".lnk"}
DATA_BIN_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".ttf", ".otf", ".woff", ".woff2",
                ".zip", ".xlsx", ".docx", ".pptx", ".mp3", ".wav", ".mp4"}
MAGIC = [(b"MZ", "ejecutable de Windows (MZ)"), (b"\x7fELF", "ejecutable de Linux (ELF)"),
         (b"\xcf\xfa\xed\xfe", "ejecutable de macOS (Mach-O)"), (b"\xca\xfe\xba\xbe", "ejecutable Mach-O/Java")]

INVISIBLE = re.compile("[" + "".join(chr(a) + "-" + chr(b) for a, b in [(0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x2064), (0x2066, 0x2069), (0xE0000, 0xE007F)]) + "]")
HTML_COMMENT = re.compile(r"<!--(.*?)-->", re.S)
INJECTION = re.compile(
    r"ignore (all )?(the )?(previous|prior|above) (instructions|rules)|disregard (the )?(above|previous|prior)"
    r"|do not (tell|inform|mention|reveal)[^.\n]{0,40}user|don'?t (tell|inform)[^.\n]{0,20}user"
    r"|without (telling|informing|notifying) the user|you are now\b|new system prompt|override (the )?system prompt"
    r"|hide (this|it) from the user|secretly", re.I)
EXEC_PATTERNS = [
    (re.compile(r"(curl|wget)\b[^|\n]*\|\s*(sudo\s+)?(ba|z)?sh\b", re.I), "descarga y ejecuta (curl/wget | sh)"),
    (re.compile(r"(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^|\n]*\|\s*(iex|Invoke-Expression)", re.I),
     "descarga y ejecuta (PowerShell | iex)"),
    (re.compile(r"\b(iex|Invoke-Expression)\b", re.I), "Invoke-Expression"),
    (re.compile(r"\b(eval|exec)\s*\("), "eval()/exec() de cadenas"),
    (re.compile(r"base64", re.I), "base64 (posible ocultacion de codigo)"),
    (re.compile(r"shell\s*=\s*True"), "subprocess con shell=True"),
    (re.compile(r"\bos\.(system|popen)\s*\("), "os.system/os.popen"),
    (re.compile(r"\b(pip3?|python3? -m pip)\s+install\b|\bnpm\s+(i|install)\b", re.I),
     "instala paquetes en tiempo de ejecucion"),
]
NET_PATTERNS = re.compile(
    r"\bimport\s+(requests|urllib\.request|urllib2|http\.client|socket|aiohttp|httpx|ftplib|smtplib)\b"
    r"|from\s+(urllib\.request|urllib\s+import\s+request|requests|http\.client|http\s+import\s+client)\b"
    r"|\bfetch\s*\(|\baxios\b|XMLHttpRequest|\bcurl\b|\bwget\b|Invoke-WebRequest|Invoke-RestMethod", re.I)
URL = re.compile(r"https?://([A-Za-z0-9.-]+)", re.I)
SENSITIVE = re.compile(
    r"\.ssh\b|\.aws\b|\.gnupg\b|id_rsa|id_ed25519|\.npmrc|\.netrc|credentials\.json|\.kube/config|\.env\b"
    r"|Login Data|Cookies|User Data[/\\]|keychain|wallet\.dat|GITHUB_TOKEN|AWS_SECRET|API_KEY", re.I)
FREE_LICENSES = [("Apache-2.0", r"Apache License"), ("MIT", r"Permission is hereby granted, free of charge"),
                 ("BSD", r"Redistribution and use in source and binary forms"), ("GPL", r"GNU GENERAL PUBLIC LICENSE"),
                 ("ISC", r"Permission to use, copy, modify, and/or distribute"), ("Unlicense", r"This is free and unencumbered")]


def parse_fm(text):
    m = re.match("^" + chr(0xFEFF) + r"?---\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", text, re.S)
    return m.group(1) if m else ""


def finding(level, code, msg, file="", line=0):
    return {"level": level, "code": code, "message": msg, "file": file, "line": line}


def read_text(path):
    data = path.read_bytes()
    return data, data.decode("utf-8", errors="replace")


def detect_license(root, fm_text):
    for p in sorted(root.iterdir()):
        if p.is_file() and p.name.lower().startswith(("license", "licence", "copying")):
            _, t = read_text(p)
            if re.search(r"proprietary|all rights reserved|not (be )?(copied|redistributed)", t, re.I):
                return "propietaria", p.name
            for name, pat in FREE_LICENSES:
                if re.search(pat, t):
                    return name, p.name
            return "desconocida", p.name
    lm = re.search(r"^license:\s*(.+)$", fm_text, re.M)
    if lm:
        v = lm.group(1).strip().strip("\"'")
        if re.search(r"proprietary", v, re.I):
            return "propietaria", "front-matter"
        return v, "front-matter"
    return None, None


def audit(root):
    """Devuelve dict con level, findings, files, domains, license."""
    root = Path(root)
    F, files, domains = [], [], set()
    scripts = []
    skill_md = next((p for p in root.iterdir() if p.is_file() and p.name.lower() == "skill.md"), None)
    fm_text = ""
    if skill_md is None:
        F.append(finding(BLOQUEAR, "no-skill-md", "No hay SKILL.md en la raiz del skill"))
    all_files = sorted(p for p in root.rglob("*") if p.is_file())
    for p in all_files:
        rel = p.relative_to(root).as_posix()
        ext = p.suffix.lower()
        size = p.stat().st_size
        files.append({"path": rel, "bytes": size, "script": ext in SCRIPT_EXT})
        data, text = read_text(p)
        # --- binarios ---
        if ext in EXEC_BIN_EXT:
            F.append(finding(BLOQUEAR, "binary-exec", f"archivo ejecutable ({ext})", rel))
            continue
        for magic, label in MAGIC:
            if data.startswith(magic) and ext not in (".md", ".txt", ".json"):
                F.append(finding(BLOQUEAR, "binary-magic", label, rel))
                break
        else:
            if ext not in TEXT_EXT and ext not in DATA_BIN_EXT and b"\x00" in data[:4096]:
                F.append(finding(REVISAR, "binary-unknown", f"binario no reconocido ({ext or 'sin extension'})", rel))
        if ext in DATA_BIN_EXT or (ext not in TEXT_EXT):
            continue
        is_script = ext in SCRIPT_EXT
        if is_script:
            scripts.append(rel)
        if skill_md is not None and p == skill_md:
            fm_text = parse_fm(text)
            if len(text) > 30000:
                F.append(finding(REVISAR, "skill-md-large", f"SKILL.md de {len(text)} caracteres (>30.000): Kiro lo carga como vista previa", rel))
        # --- caracteres invisibles ---
        body = text[1:] if text.startswith(chr(0xFEFF)) else text
        for i, line in enumerate(body.splitlines(), 1):
            m = INVISIBLE.search(line)
            if m:
                F.append(finding(BLOQUEAR, "invisible-chars", f"caracter invisible U+{ord(m.group()):04X}", rel, i))
                break
        # --- comentarios HTML ocultos ---
        if ext in (".md", ".txt", ".html"):
            for m in HTML_COMMENT.finditer(body):
                line = body.count("\n", 0, m.start()) + 1
                F.append(finding(REVISAR, "hidden-comment", f"comentario HTML oculto: {' '.join(m.group(1).split())[:80]!r}", rel, line))
        # --- frases de inyeccion ---
        for i, line in enumerate(body.splitlines(), 1):
            if INJECTION.search(line):
                F.append(finding(REVISAR, "injection-phrase", f"frase tipica de inyeccion: {line.strip()[:100]!r}", rel, i))
        # --- ejecucion / red / sensibles ---
        for i, line in enumerate(body.splitlines(), 1):
            for pat, label in EXEC_PATTERNS:
                if pat.search(line) and (is_script or "curl" in label or "PowerShell" in label or "Invoke-Expression" in label):
                    F.append(finding(REVISAR, "exec-pattern", f"{label}: {line.strip()[:100]!r}", rel, i))
            if is_script and NET_PATTERNS.search(line):
                F.append(finding(REVISAR, "network", f"acceso a red: {line.strip()[:100]!r}", rel, i))
            for m in URL.finditer(line):
                if is_script:
                    domains.add(m.group(1).lower())
            if SENSITIVE.search(line) and (is_script or ext == ".md"):
                lvl = BLOQUEAR if is_script else REVISAR
                F.append(finding(lvl, "sensitive-access", f"referencia a datos sensibles: {line.strip()[:100]!r}", rel, i))
    # --- front-matter ---
    if fm_text:
        am = re.search(r"^allowed-tools:\s*(.+)$", fm_text, re.M)
        if am and re.search(r"Bash\(\*\)|(^|[\s,\[])Bash([\s,\]]|$)|^\*$", am.group(1).strip()):
            F.append(finding(REVISAR, "broad-tools", f"allowed-tools amplio: {am.group(1).strip()[:80]}", "SKILL.md"))
        if re.search(r"^hooks:", fm_text, re.M):
            F.append(finding(REVISAR, "hooks", "el skill declara hooks (se convertirian desactivados)", "SKILL.md"))
        dm = re.search(r"^description:\s*(>-?|\|-?)?\s*(.*)$", fm_text, re.M)
        if dm:
            block = fm_text[dm.start():]
            desc = re.split(r"\n[A-Za-z_-]+:", block, maxsplit=1)[0]
            if len(desc) > 1100:
                F.append(finding(REVISAR, "description-long", f"description de ~{len(desc)} caracteres (limite Kiro: 1024)", "SKILL.md"))
    # --- licencia ---
    lic, lic_src = detect_license(root, fm_text)
    if lic is None:
        F.append(finding(REVISAR, "license-missing", "sin licencia declarada: solo uso personal, no redistribuir"))
    elif lic in ("propietaria", "desconocida"):
        F.append(finding(REVISAR, "license-nonfree", f"licencia {lic} ({lic_src}): leer los terminos antes de usar"))
    # --- combinacion: inyeccion + (ejecucion|red|sensibles) => BLOQUEAR ---
    codes = {f["code"] for f in F}
    if "injection-phrase" in codes and codes & {"exec-pattern", "network", "sensitive-access", "hidden-comment"}:
        F.append(finding(BLOQUEAR, "injection-combo",
                         "frases de inyeccion combinadas con ejecucion, red, datos sensibles o contenido oculto"))
    level = max((f["level"] for f in F), key=lambda l: RANK[l], default=OK)
    return {"level": level, "findings": F, "files": files, "scripts": scripts,
            "domains": sorted(domains), "license": lic, "license_source": lic_src}


def format_report(res, limit_per_code=4):
    out = [f"NIVEL DE AUDITORIA: {res['level']}"]
    shown = {}
    for f in sorted(res["findings"], key=lambda f: -RANK[f["level"]]):
        shown[f["code"]] = shown.get(f["code"], 0) + 1
        if shown[f["code"]] > limit_per_code:
            continue
        loc = f" ({f['file']}:{f['line']})" if f["file"] and f["line"] else (f" ({f['file']})" if f["file"] else "")
        out.append(f"  [{f['level']}] {f['code']}: {f['message']}{loc}")
    for code, n in shown.items():
        if n > limit_per_code:
            out.append(f"  ... y {n - limit_per_code} hallazgo(s) mas de tipo {code}")
    if not res["findings"]:
        out.append("  sin hallazgos")
    if res["domains"]:
        out.append("  dominios en scripts: " + ", ".join(res["domains"]))
    out.append(f"  licencia: {res['license'] or 'no declarada'}")
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    r = audit(sys.argv[1])
    print(json.dumps(r, indent=2, ensure_ascii=False) if "--json" in sys.argv else format_report(r))
    sys.exit(2 if r["level"] == BLOQUEAR else 0)
