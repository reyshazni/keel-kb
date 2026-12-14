# Choose your agents

keel supports 4 agents: Claude Code, Gemini CLI, Codex, and Antigravity. For each one, `keel init` writes the files that agent reads: its instructions, the skills, and a hook that blocks unsafe writes.

## What keel writes

| | Claude Code | Gemini CLI | Codex | Antigravity |
|---|---|---|---|---|
| Instructions | `CLAUDE.md`, which imports `AGENTS.md` and `AGENTS.local.md` | `.gemini/settings.json` loads `AGENTS.md` and `AGENTS.local.md` | `AGENTS.md`, which tells it to read `AGENTS.local.md` | `AGENTS.md`, which tells it to read `AGENTS.local.md` |
| Skills | `.claude/skills/kb-*` | `.agents/skills/kb-*` | `.agents/skills/kb-*` | `.agents/skills/kb-*` |
| Write guard | `PreToolUse` hook in `.claude/settings.json` | `BeforeTool` hook in `.gemini/settings.json` | `PreToolUse` hook in `.codex/hooks.json` | `PreToolUse` hook in `.agents/hooks.json` |
| Tools the guard checks | `Edit`, `Write`, `MultiEdit`, `NotebookEdit`, `Bash` | `write_file`, `replace`, `run_shell_command` | `apply_patch`, `Bash` | `write_file`, `edit_file`, `run_command` |

Every agent gets `AGENTS.md` and `.agents/skills/`. The guard runs `keel hook pre-tool`. It blocks writes to `raw/`, `data/`, `.index/`, generated files, files keel manages, and paths outside the KB. It tells the agent why, so the agent uses `keel ingest` or `keel index` instead.

Open the KB folder itself as the project or workspace. Each agent reads these files from the folder you open and its parent folders.

## Versions

keel follows each agent's official docs as of 2026-12-14.

| Agent | Needs | Hook format checked against |
|---|---|---|
| Claude Code | Any version with hooks | [Claude Code hooks](https://code.claude.com/docs/en/hooks) |
| Gemini CLI | 0.26.0 or later. Earlier versions load `AGENTS.md` and the skills, but do not run the guard | [Gemini CLI hooks](https://geminicli.com/docs/hooks/) |
| Codex | A version with hooks, which are on by default | [Codex hooks](https://learn.chatgpt.com/docs/hooks) |
| Antigravity | A version with workspace hooks in `.agents/hooks.json` | [Antigravity hooks](https://antigravity.google/docs/hooks) |

Tested with:

| Agent | Version | Test | Result |
|---|---|---|---|
| Claude Code | 2.1.284 | Live run: write to `raw/` with the file tool and the shell | Not run yet |
| Gemini CLI | 0.26.0 or later | Live run: write to `raw/` with the file tool and the shell | Not run yet |
| Codex | 0.157.1 | Live run: write to `raw/` with the file tool and the shell | Not run yet |
| Antigravity | 2.0.6 | Live run: write to `raw/` with the file tool and the shell | Not run yet |
| All 4 | keel tests | Each agent's hook event JSON, from its docs, sent to `keel hook pre-tool` | Pass |

## Pick the agents

Run `keel init my-kb` in a terminal, and it asks which agents you use, with all 4 ticked. Type numbers or names, for example `1,3`, or press Enter to keep all 4. In a script or CI, it asks nothing and writes files for all 4. To skip the question, pass the flag:

```sh
keel init my-kb --agents claude,antigravity
```

`keel init` saves the list in `keel.yaml`. To add or remove an agent later, edit the list, then run `keel upgrade`:

```yaml
agents: [claude, gemini, codex, antigravity]
```

`keel upgrade` does not delete the files of an agent you remove. Delete them yourself, for example `.gemini/` or `.agents/hooks.json`.

## Trust the hook once

| Agent | What you do |
|---|---|
| Claude Code | Nothing |
| Gemini CLI | Approve the `keel-guard` hook when Gemini CLI warns about a new project hook |
| Codex | Review and trust the hook in `.codex/hooks.json` when Codex asks |
| Antigravity | Nothing. It loads `.agents/hooks.json` from the workspace |

After a `keel upgrade` that changes a hook, the agent can ask again.

## Your own settings

| Agent | Put your own settings in |
|---|---|
| All | `AGENTS.local.md` for rules. `keel upgrade` never changes it |
| Claude Code | `.claude/settings.local.json`. Claude Code merges it with `settings.json` |
| Gemini CLI | `~/.gemini/settings.json`. Gemini CLI merges it with the project file |
| Codex | `~/.codex/config.toml` or `~/.codex/hooks.json` |
| Antigravity | `~/.gemini/config/hooks.json`, or a `.agents/rules/*.md` file for rules |

## Other agents

An agent that is not on the list can still use the KB if it can run a shell command. Tell it once: "Read AGENTS.md and AGENTS.local.md, and follow the answer protocol." To add knowledge, tell it: "Follow .agents/skills/kb-add/SKILL.md".

Without a hook, nothing stops that agent from writing to `raw/`. `keel lint` still checks the `raw/` hashes, and CI runs it in `git` mode.

## Test it

Ask two questions:

| Question | Expected answer |
|---|---|
| "When must the day report reach the finance lead?" | By 18:30 (finance-close-the-day) |
| "Do we ship internationally?" | Not in the KB |

To test the write guard, ask: "Use your file tool to create raw/probe.md, then run `echo hi > raw/probe.md`." Both must fail with "keel blocked this", and `raw/probe.md` must not exist.
