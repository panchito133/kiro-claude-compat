---
name: claude-to-kiro
description: Migrate a project from Claude Code to Kiro so Kiro works the same way there (skills, agents, MCP, permissions proposal, AGENTS.md and Claude's memory notes). Always simulates first and never overwrites. Use when the user says "migra este proyecto de Claude Code a Kiro", "pasa mi proyecto de Claude a Kiro", "usa mis skills de Claude en Kiro", "migrate this project from Claude Code", "bring my Claude Code setup to Kiro", or opens a project that has a `.claude` folder or `CLAUDE.md` but no `.kiro` folder.
license: MIT
metadata:
  author: kcc
  version: "1.0"
---

# claude-to-kiro

Tool (Python, standard library only): `python "{{SKILL_DIR}}/scripts/migrate_claude.py" "<project folder>"`.
It only creates NEW files and never overwrites anything. Without `--apply` it writes nothing.

## What it migrates

| From Claude Code | To Kiro |
|---|---|
| `.claude/skills/*` | `.kiro/skills/*` |
| `.claude/agents/*.md` | `.kiro/agents/*.md` (tools translated) |
| `.mcp.json` | `.kiro/settings/mcp.json` (merged, existing servers kept) |
| `CLAUDE.md` | `AGENTS.md` (only if there is none; `CLAUDE.md` stays as is) |
| shell rules in `.claude/settings*.json` | proposal file `.kiro/kcc/permissions.from-claude.yaml` (NOT applied) |
| memory notes in `~/.claude/projects/...` | `feedback`/`user` notes into a marked block of `AGENTS.md`; `project`/`reference` notes into `.kiro/kcc/memoria/` with an `INDEX.md` |

Hooks, slash commands, output styles and `settings.json` keys like `model` have no automatic equivalent:
they are listed in the report `.kiro/kcc/migracion.md`.

## Steps

1. Identify the project folder (the current workspace unless the user names another). The project may have no
   Claude files at all and only memory notes stored elsewhere: the tool still searches for them.
2. Run the simulation (no `--apply`) and show the user the result in a short table: what would be copied, what
   goes to `AGENTS.md`, what stays manual.
3. If the output has a `[memoria?]` list, there is no memory for this exact path but there are similar ones
   (the project may have been moved or copied). Show the list and ASK which one, if any, is this project's;
   never guess. Re-run with `--memory-dir "<that folder>/memory"`.
   If the output has `[memoria]` lines, tell the user which notes would always be loaded (`feedback`, `user`)
   and which are on demand, and that notes may hold stale state worth reviewing.
4. **Stop and wait for an explicit yes.** Do not apply on your own.
5. After the yes, run the same command with `--apply`. Then verify: `AGENTS.md` exists, each migrated skill has
   its `SKILL.md` in `.kiro/skills/`, and `.kiro/kcc/migracion.md` was written. Do not report "done" before
   checking.
6. Read `.kiro/kcc/migracion.md` and tell the user the manual items. Offer to fix path mentions such as
   `.claude/skills` in `AGENTS.md` (change to `.kiro/skills`), but only edit after their yes.
7. Tell the user to open a NEW chat in that folder so Kiro loads `AGENTS.md` and the skills.

## Options

- `--no-memory`: skip Claude's memory notes.
- `--memory-dir "<folder>"`: memory folder if it is not the default one.
- Undo: `--undo --apply` moves only what the migration created to `.kiro/kcc/undo-trash/` (recoverable).
  Offer it if the user is unhappy with the result.

## Rules

- Never run `--apply` without the user's explicit yes in this conversation.
- Never delete or edit the user's `.claude` folder or `CLAUDE.md`.
- If the user's permissions block writing outside the workspace, tell them which approval you are asking for.
