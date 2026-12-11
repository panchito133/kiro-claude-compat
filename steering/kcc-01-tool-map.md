---
inclusion: always
---

# Mapping Claude Code tools to Kiro

Skills written for Claude Code name Claude's tools. Translate them like this:

| If the skill says…                        | In Kiro use…                                           |
|-------------------------------------------|--------------------------------------------------------|
| Read                                      | read_file                                              |
| Write / Edit / MultiEdit                  | fs_write / str_replace                                 |
| Glob / Grep                               | file_search / grep_search (if unavailable: `Get-ChildItem` / `Select-String` with execute_pwsh) |
| Bash, PowerShell                          | execute_pwsh on Windows (execute_bash on Linux/Mac)    |
| WebSearch / WebFetch                      | web_search / web_fetch                                 |
| Agent, Task, "sub-agent", subagent_type   | invoke_sub_agent with name `explore` (search/read) or `reviewer` (review). Only the agents in `~/.kiro/agents` exist; if the work writes or executes, do it yourself |
| TodoWrite / TaskCreate                    | edit `.kiro/kcc/todo.md`                             |
| AskUserQuestion                           | ask in the chat with numbered options and STOP      |
| Skill tool, "/nombre-skill"               | activate the Kiro skill with that name                |
| ExitPlanMode / plan mode                  | present the plan and wait for approval                   |
| `${CLAUDE_SKILL_DIR}`                     | the folder containing the SKILL.md you are following  |
| `${CLAUDE_PROJECT_DIR}`                   | the workspace root                                  |
| `$ARGUMENTS`                              | the text the user typed after `/name`, or their request |
| `python3`                                 | whichever Python command works here (`python`)         |

Names like `general-purpose`, `general-task-execution` or `spec-task-execution` do NOT exist in Kiro
(error "not found in registry"): do not use them.

If a skill asks for more than 10 subagents, warn about the credit cost and offer to do it
sequentially yourself.
