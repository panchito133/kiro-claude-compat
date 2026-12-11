# KCC: Kiro Claude Compatibility

[Español](README.es.md)

Makes Kiro (the VS Code extension) behave like Claude Code: the same working rules, Claude skills that
actually work, skill installation with a security audit, and a short briefing when you open each chat.

Tested with **Kiro 1.6.42** on Windows 11 and Python 3.10+ (standard library only). Evaluation result:
50/50 versus 50/50 for Claude Code across 10 tasks ([eval/RESULTADOS.md](eval/RESULTADOS.md), in Spanish).

## Quick start

Requirements: [Kiro](https://kiro.dev), Python 3.10+ and git. Nothing else to install.

```
git clone https://github.com/panchito133/kiro-claude-compat
cd kiro-claude-compat
python install.py                     # 1. dry run: shows what it would install
python install.py --apply             # 2. installs rules, agents and 2 skills into ~/.kiro (once per PC)
```

Then **migrate a Claude Code project**, either way:
- **From Kiro's chat (easiest):** open a NEW chat in your project and say *"migrate this project from Claude Code"*.
  The `claude-to-kiro` skill simulates first, shows you the result and waits for your yes.
- **From a terminal:** `python install.py --migrate "<your project>"` (dry run), then add `--apply`.

Finally, open a new Kiro chat in the project folder. Undo anything with `--uninstall` (see below).

## What it installs

| Piece | Where it goes | Purpose |
|---|---|---|
| 6 rules (`steering/kcc-*.md`) | `~/.kiro/steering/` | Verify before saying "done", confirm destructive actions, map Claude tools to Kiro's, task lists |
| 2 agents (`explore`, `reviewer`) | `~/.kiro/agents/` | Read-only: explore and review |
| `skill-manager` skill | `~/.kiro/skills/skill-manager/` | Search, audit, install and remove skills from GitHub |
| `claude-to-kiro` skill | `~/.kiro/skills/claude-to-kiro/` | Migrates a Claude Code project to Kiro from the chat |
| `AGENTS.md` and `CLAUDE.md` | your project | Rules shared by Kiro and Claude Code (**edit them to taste**) |
| Startup hook (optional) | `<project>/.kiro/hooks/` | On chat open: date, pending tasks and git status |

Note: rules, agents, templates and the skill-manager are in English. The messages printed by `install.py` and `migrate_claude.py`, and the `claude-to-kiro` skill's report texts, are still in Spanish.

## Install

Everything is a dry run first; nothing is written until you add `--apply`.

```
python install.py                                         # dry run: shows what it would do
python install.py --apply                                 # rules, agents and both skills
python install.py --apply --workspace "C:\My Project"     # plus AGENTS.md, CLAUDE.md and the hook
```

If a destination already exists and differs, a copy goes to `~/.kiro/kcc/backup/<date>/`. `AGENTS.md` and
`CLAUDE.md` are never overwritten if they exist and differ. Afterwards, **open a new chat** in Kiro.

**Permissions (manual, once):** copy the rules from `permissions/permissions.recommended.yaml` to the top of
`~/.kiro/settings/permissions.yaml` (back it up first). It blocks recursive deletes and `git push --force`,
and asks for confirmation on `pip install`, `git push` and skill install/remove. The installer never touches
that file.

## Bonus skill: project-migration

`skills/project-migration/` packages a project (code, git history, SQLite data, Claude memory notes) into a
verified zip and installs it on another PC, merging instead of overwriting. It is not installed by
`install.py`; to use it, copy the folder to `<project>/.kiro/skills/` (or `.claude/skills/`) and ask
*"package this project for another PC"*. Its instructions are in Spanish.

## Migrating an existing Claude Code project

```
python migrate_claude.py "C:\\My Project"            # dry run + report
python migrate_claude.py "C:\\My Project" --apply    # applies it
```

Copies only what is new (never overwrites): `.claude/skills` to `.kiro/skills`, `.claude/agents` to
`.kiro/agents` (tools translated), `.mcp.json` to `.kiro/settings/mcp.json`, and `CLAUDE.md` to `AGENTS.md`
when there is none. Shell permissions from `.claude/settings*.json` become a *proposal* file
(`.kiro/kcc/permissions.from-claude.yaml`) to merge by hand. Hooks, slash commands, output styles and Claude's
memory have no automatic equivalent; they are listed in `.kiro/kcc/migracion.md` with what to do.

**Claude's memory:** if the project has memory notes in `~/.claude/projects/...`, `feedback` and `user` notes are
copied into a marked block of `AGENTS.md` (always loaded); `project` and `reference` notes go to
`.kiro/kcc/memoria/` with an `INDEX.md` that Kiro reads on demand. Works even if the project has no Claude files at all: memory is looked up by project path, and if the exact path has none,
similar folders are listed (moved or copied projects) so you can pick one with `--memory-dir`. Use `--no-memory` to skip it or
`--memory-dir <folder>` for a non-standard location. Review it: notes may hold stale state.

Also available as `python install.py --migrate "<project>" [--apply]`. To undo: add `--undo --apply` (or
`--uninstall` with `--migrate`); only what the migration created is moved to `.kiro/kcc/undo-trash/`. Tests:
`python -m unittest discover -s tests`.

## Uninstall

```
python install.py --uninstall --apply --workspace "C:\My Project"
```

Moves what was installed to `~/.kiro/kcc/backup/<date>/` (recoverable). It does not touch `AGENTS.md`,
`CLAUDE.md` or permissions.

## Using skills (from the Kiro chat)

Ask in plain language: *"find a skill for working with PDFs"*, *"install this skill: github.com/…"*,
*"which skills do I have"*, *"remove skill X"*. Kiro downloads to quarantine, audits (OK / REVIEW / BLOCK),
shows you what the scripts do and **does not install without your yes**; a permissions dialog is a second
barrier. By default it installs into the current project, pinned to a commit. BLOCK means no install.

Direct command: `python "~/.kiro/skills/skill-manager/scripts/kskill.py" <search|inspect|install|list|update|disable|enable|remove>`
(`--json` goes before the command). `update` only compares and shows the diff; it never updates by itself.

## Known limits

- The audit matches patterns, it doesn't understand intent, so read scripts before installing. Prompt-injection
  detection only works in English.
- Without `GITHUB_TOKEN`, GitHub search may return a 403; the curated repositories still work.
- Hooks use Kiro 1.6.x's V2 format (`.kiro/hooks/*.json`); the old `.kiro.hook` format is no longer read.

## Support

If this saved you time and you want to say thanks, you can subscribe to my YouTube channel: [Panchorus](https://www.youtube.com/@Panchorus). Entirely optional.

## License

[MIT](LICENSE)
