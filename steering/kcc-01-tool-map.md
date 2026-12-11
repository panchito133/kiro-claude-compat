---
inclusion: always
---

# Traducción de herramientas de Claude Code a Kiro

Los skills escritos para Claude Code nombran herramientas de Claude. Tradúcelas así:

| Si el skill dice…                         | En Kiro usa…                                           |
|-------------------------------------------|--------------------------------------------------------|
| Read                                      | read_file                                              |
| Write / Edit / MultiEdit                  | fs_write / str_replace                                 |
| Glob / Grep                               | file_search / grep_search (si no estan disponibles: `Get-ChildItem` / `Select-String` con execute_pwsh) |
| Bash, PowerShell                          | execute_pwsh en Windows (execute_bash en Linux/Mac)    |
| WebSearch / WebFetch                      | web_search / web_fetch                                 |
| Agent, Task, "sub-agent", subagent_type   | invoke_sub_agent con name `explore` (buscar/leer) o `reviewer` (revisar). Solo existen los agentes de `~/.kiro/agents`; si el trabajo escribe o ejecuta, hazlo tú |
| TodoWrite / TaskCreate                    | editar `.kiro/kcc/todo.md`                             |
| AskUserQuestion                           | pregunta en el chat con opciones numeradas y PARA      |
| Skill tool, "/nombre-skill"               | activar el skill de Kiro con ese nombre                |
| ExitPlanMode / plan mode                  | presenta el plan y espera aprobación                   |
| `${CLAUDE_SKILL_DIR}`                     | la carpeta donde está el SKILL.md que estás siguiendo  |
| `${CLAUDE_PROJECT_DIR}`                   | la raíz del workspace                                  |
| `$ARGUMENTS`                              | el texto que el usuario escribió tras `/nombre`, o su petición |
| `python3`                                 | el comando Python que funcione aquí (`python`)         |

Nombres como `general-purpose`, `general-task-execution` o `spec-task-execution` NO existen en Kiro
(error "not found in registry"): no los uses.

Si un skill pide más de 10 subagentes, avisa del coste en créditos y ofrece hacerlo
secuencialmente tú mismo.
