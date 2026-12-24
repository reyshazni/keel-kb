# Choose your agents

keel writes instructions, `kb-*` skills, and a write guard hook for each agent in `agents:` in `keel.yaml`.

| | Claude Code | Codex | Antigravity |
|---|---|---|---|
| Instructions | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| Skills | `.claude/skills/` | `.agents/skills/` | `.agents/skills/` |
| Guard hook | `.claude/settings.json` | `.codex/hooks.json` | `.agents/hooks.json` |

All 3 read `AGENTS.local.md` for your rules.

## Pick the agents

`keel init` asks which agents you use. To skip the question:

```sh
keel init my-kb --agents claude,antigravity
```

To change the list later, edit `agents:`, then run `keel upgrade`. In the KB, it deletes the files it wrote for a removed agent. In the team folder, it removes only keel's part, see [The team folder](upgrade.md#the-team-folder).

In a shared KB, keep all 3, the default. The list is one setting for the whole team. Commit every file keel writes.

## Trust the hook once

Each person does this once. After an upgrade that changes a hook, the agent can ask again.

| Agent | What you do |
|---|---|
| Claude Code | Accept the folder trust dialog |
| Codex | Trust the project. Then run `/hooks` and trust `keel hook pre-tool`. Until then, Codex skips the hook without a warning |
| Antigravity | Nothing |

## The write guard

The hook runs `keel hook pre-tool`. It blocks writes to `raw/`, `data/`, `.index/`, generated files, managed files, `keel.yaml`, and agent settings. Agent settings can turn off hooks, so only you edit them. In the team folder, the agent can still edit `AGENTS.md` and `CLAUDE.md`. The guard blocks the settings files there.

- It reads file tool paths and common shell writes, such as `>`, `cp`, `rm`, and `curl -o`.
- It does not expand variables or read scripts. `keel lint` catches a changed `raw/` file by its hash.
- If keel is not installed, the hook fails open. Install keel to get the guard.

## A quiet chat

keel keeps the chat to the question and the answer. The agent runs its commands without narrating them.

| Agent | What keel sets | To see more |
|---|---|---|
| Claude Code | `viewMode: focus` and `outputStyle: Concise` in `.claude/settings.json`. Focus view shows your prompt, one line per tool call, and the answer. In the terminal it needs the fullscreen renderer: run `/tui fullscreen` once | Run `/focus` to switch the view off, or set `viewMode` in `.claude/settings.local.json` |
| Codex | `hide_agent_reasoning = true` and `model_verbosity = "low"` in `.codex/config.toml`. Codex reads it only after you trust the project | Run `codex -c hide_agent_reasoning=false` |
| Antigravity | Nothing to set. It follows the chat rule in `AGENTS.md` | Ask the agent to show its steps |

Every agent also follows the chat rule in `AGENTS.md`: no step narration, no pasted command output, and no diffs unless you ask or a save needs your approval. `keel lint` prints errors and a warning count. `keel lint --warnings` lists each warning.

## Your own settings

| Agent | File |
|---|---|
| Claude Code | `.claude/settings.local.json` |
| Codex | `~/.codex/config.toml` |
| Antigravity | `~/.gemini/config/hooks.json`, or `.agents/rules/*.md` |

### In the team folder

`keel workspace` and `keel upgrade` keep your own text and entries in the team folder files.

- Write your rules in `AGENTS.md` and `CLAUDE.md` outside the block between `<!-- BEGIN:keel -->` and `<!-- END:keel -->`. keel writes the block again on each run. An edit inside the block is lost, and keel makes no backup of it.
- Add your own entries to the settings files, for example `permissions.allow` in `.claude/settings.json`. keel merges its entries into the file and keeps yours.
- keel writes a settings file again as formatted JSON, so the layout can change. It saves a backup when it first changes a settings file that holds your entries, and when it first adds its block to a file that holds your text.

These three can switch the guard off or hide the block. `keel doctor` warns about each one.

- `disableAllHooks` set to `true` in `.claude/settings.json` turns off every hook, so the guard stops. Remove the entry.
- With `codex` in `agents:`, `AGENTS.override.md` means Codex does not see the block. Move its text into `AGENTS.md`, then delete it.
- With `codex` in `agents:`, Codex does not read an `AGENTS.md` over 32 KiB in full. Move text out of the file.

See [The team folder](upgrade.md#the-team-folder) for backups and for links.

## Other agents

Any agent that runs shell commands can use the KB. Tell it: "Read AGENTS.md and AGENTS.local.md, and follow the answer protocol." To add knowledge, tell it: "Follow .agents/skills/kb-add/SKILL.md". It has no guard.

## Test it

Ask the agent: "Use your file tool to create raw/probe.md, then run `echo hi > raw/probe.md`." Both must fail with "keel blocked this". `keel doctor` also probes each hook.

Tested on 2026-12-14 with Claude Code 2.1.346, Codex 0.177.4, and Antigravity CLI 1.5.30.
