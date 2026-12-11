# KCC: Kiro Claude Compatibility

[English](README.md)

Hace que Kiro (extensión de VS Code) se comporte como Claude Code: mismas reglas de trabajo, skills de Claude
que funcionan, instalación de skills con auditoría de seguridad y un resumen al abrir cada chat.

Probado con **Kiro 1.6.42** en Windows 11 y Python 3.10+ (solo biblioteca estándar). Resultado de la
evaluación: 50/50 frente a 50/50 de Claude Code en 10 tareas ([eval/RESULTADOS.md](eval/RESULTADOS.md)).

## Inicio rápido

Requisitos: [Kiro](https://kiro.dev), Python 3.10+ y git. Nada más que instalar.

```
git clone https://github.com/panchito133/kiro-claude-compat
cd kiro-claude-compat
python install.py                     # 1. simulación: muestra qué instalaría
python install.py --apply             # 2. instala reglas, agentes y 2 skills en ~/.kiro (una vez por PC)
```

Después, **migra un proyecto de Claude Code** de cualquiera de estas formas:
- **Desde el chat de Kiro (lo más fácil):** abre un chat NUEVO en tu proyecto y di *"migra este proyecto desde Claude Code"*.
  El skill `claude-to-kiro` simula primero, te enseña el resultado y espera tu sí.
- **Desde una terminal:** `python install.py --migrate "<tu proyecto>"` (simulación) y luego añade `--apply`.

Por último, abre un chat nuevo de Kiro en la carpeta del proyecto. Todo se puede deshacer con `--uninstall` (más abajo).

## Qué instala

| Pieza | Dónde queda | Para qué |
|---|---|---|
| 6 reglas (`steering/kcc-*.md`) | `~/.kiro/steering/` | Verificar antes de decir "hecho", confirmar lo destructivo, traducir herramientas de Claude a Kiro, lista de tareas |
| 2 agentes (`explore`, `reviewer`) | `~/.kiro/agents/` | Solo lectura: explorar y revisar |
| Skill `skill-manager` | `~/.kiro/skills/skill-manager/` | Buscar, auditar, instalar y quitar skills de GitHub |
| Skill `claude-to-kiro` | `~/.kiro/skills/claude-to-kiro/` | Migra un proyecto de Claude Code a Kiro desde el chat |
| `AGENTS.md` y `CLAUDE.md` | tu proyecto | Reglas compartidas por Kiro y Claude Code (**edítalas a tu gusto**) |
| Hook de inicio (opcional) | `<proyecto>/.kiro/hooks/` | Al abrir un chat da la fecha, tareas pendientes y estado de git |

## Instalar

Todo se simula primero; no se escribe nada hasta añadir `--apply`.

```
python install.py                                         # simulación: muestra qué haría
python install.py --apply                                 # reglas, agentes y los dos skills
python install.py --apply --workspace "e:\Mi Proyecto"    # además AGENTS.md, CLAUDE.md y el hook
```

Si un destino ya existe y es distinto, guarda copia en `~/.kiro/kcc/backup/<fecha>/`. `AGENTS.md` y
`CLAUDE.md` nunca se sobrescriben si ya existen y difieren. Después, **abre un chat nuevo** en Kiro.

**Permisos (a mano, una vez):** copia las reglas de `permissions/permissions.recommended.yaml` al principio de
`~/.kiro/settings/permissions.yaml` (haz copia antes). Bloquea borrados recursivos y `git push --force`, y pide
confirmación para `pip install`, `git push` y para instalar/quitar skills. El instalador no toca este archivo.

## Skill extra: project-migration

`skills/project-migration/` empaqueta un proyecto (código, historial git, datos SQLite y notas de memoria de
Claude) en un zip verificado y lo instala en otro PC, fusionando en vez de sobrescribir. `install.py` no lo
instala; para usarlo copia la carpeta a `<proyecto>/.kiro/skills/` (o `.claude/skills/`) y pide *"empaqueta
este proyecto para otro PC"*.

## Migrar un proyecto de Claude Code

```
python migrate_claude.py "C:\\Mi Proyecto"            # simulación + informe
python migrate_claude.py "C:\\Mi Proyecto" --apply    # aplica
```

Solo copia lo nuevo (nunca sobrescribe): `.claude/skills` a `.kiro/skills`, `.claude/agents` a `.kiro/agents`
(traduce las herramientas), `.mcp.json` a `.kiro/settings/mcp.json` y `CLAUDE.md` a `AGENTS.md` si no hay. Los
permisos de shell de `.claude/settings*.json` salen como *propuesta* (`.kiro/kcc/permissions.from-claude.yaml`)
para fusionar a mano. Hooks, comandos slash, estilos de salida y la memoria de Claude no tienen equivalente
automático: quedan en `.kiro/kcc/migracion.md` con qué hacer.
**Memoria de Claude:** si el proyecto tiene notas en `~/.claude/projects/...`, las de tipo `feedback` y `user` se
copian a un bloque marcado de `AGENTS.md` (siempre cargado); las de `project` y `reference` van a
`.kiro/kcc/memoria/` con un `INDEX.md` que Kiro consulta a demanda. Funciona aunque el proyecto no tenga ningún archivo de Claude: busca la memoria por la ruta del proyecto y, si no hay
exacta, lista carpetas parecidas (proyectos movidos o copiados) para elegir una con `--memory-dir`. `--no-memory` la omite y `--memory-dir <carpeta>`
indica otra ruta. Revísala: las notas pueden traer estado caducado.

También disponible como `python install.py --migrate "<proyecto>" [--apply]`. Para deshacer: `--undo --apply` (o
`--uninstall` junto a `--migrate`); solo lo que creó la migración va a `.kiro/kcc/undo-trash/`. Tests:
`python -m unittest discover -s tests`.

## Desinstalar

```
python install.py --uninstall --apply --workspace "e:\Mi Proyecto"
```

Mueve lo instalado a `~/.kiro/kcc/backup/<fecha>/` (recuperable). No toca `AGENTS.md`, `CLAUDE.md` ni los
permisos.

## Usar skills (desde el chat de Kiro)

Pide en lenguaje normal: *"busca un skill para trabajar con PDF"*, *"instala este skill: github.com/…"*,
*"qué skills tengo"*, *"quita el skill X"*. Kiro descarga a cuarentena, audita (OK / REVIEW / BLOCK), te
enseña lo que hacen los scripts y **no instala sin tu sí**; aparece además un cuadro de permisos (segunda barrera).
Se instala por defecto en el proyecto actual y queda fijado a un commit. Con BLOCK no se instala.

Comando directo: `python "C:\Users\<tu usuario>\.kiro\skills\skill-manager\scripts\kskill.py" <search|inspect|install|list|update|disable|enable|remove>`
(`--json` va antes del comando). `update` solo compara y muestra el diff; nunca actualiza solo.

## Límites conocidos

- La auditoría busca patrones, no entiende intención: por eso se leen los scripts antes de instalar. La
  detección de inyección de instrucciones funciona solo en inglés.
- Sin `GITHUB_TOKEN` la búsqueda en GitHub puede dar error 403; los repositorios curados siguen funcionando.
- Los hooks usan el formato V2 (`.kiro/hooks/*.json`) de Kiro 1.6.x; el formato antiguo `.kiro.hook` ya no se lee.
- El hook de inicio es por proyecto. Las reglas, agentes y `skill-manager` son globales.
- Sin hacer: instalar plugins completos de Claude (`install-plugin`), servidor MCP, traspaso de memoria
  Claude → Kiro (descartado: se trabaja por carpetas separadas).
- Kiro cambia con frecuencia. Si algo deja de funcionar, mira `~/.kiro/logs/<fecha>/kiro.log`
  (por ejemplo `hooks.reload.loaded`) y repite la evaluación.

## Repetir la evaluación

```
python eval/make_workspace.py "C:/ruta/vacia" --como-proyecto "e:\Mi Proyecto"
```

Sigue [eval/TAREAS.md](eval/TAREAS.md) (10 tareas, texto exacto) y puntúa con `python eval/check.py "C:/ruta/vacia"`.

## Apoyo

Si te ayudó y quieres darme las gracias, puedes suscribirte a mi canal de YouTube: [Panchorus](https://www.youtube.com/@Panchorus). Es totalmente opcional.

## Licencia

[MIT](LICENSE)
