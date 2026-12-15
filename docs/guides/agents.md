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

To change the list later, edit `agents:`, then run `keel upgrade`. It deletes the files it wrote for a removed agent, also in the team folder.

In a shared KB, keep all 3, the default. The list is one setting for the whole team. Commit every file keel writes.

## Trust the hook once

Each person does this once. After an upgrade that changes a hook, the agent can ask again.

| Agent | What you do |
|---|---|
| Claude Code | Accept the folder trust dialog |
| Codex | Trust the project. Then run `/hooks` and trust `keel hook pre-tool`. Until then, Codex skips the hook without a warning |
| Antigravity | Nothing |

## The write guard

The hook runs `keel hook pre-tool`. It blocks writes to `raw/`, `data/`, `.index/`, generated files, managed files, `keel.yaml`, and agent settings. Agent settings can turn off hooks, so only you edit them.

- It reads file tool paths and common shell writes, such as `>`, `cp`, `rm`, and `curl -o`.
- It does not expand variables or read scripts. `keel lint` catches a changed `raw/` file by its hash.
- If keel is not installed, the hook fails open. Install keel to get the guard.

## Your own settings

| Agent | File |
|---|---|
| Claude Code | `.claude/settings.local.json` |
| Codex | `~/.codex/config.toml` |
| Antigravity | `~/.gemini/config/hooks.json`, or `.agents/rules/*.md` |

## Other agents

Any agent that runs shell commands can use the KB. Tell it: "Read AGENTS.md and AGENTS.local.md, and follow the answer protocol." To add knowledge, tell it: "Follow .agents/skills/kb-add/SKILL.md". It has no guard.

## Test it

Ask the agent: "Use your file tool to create raw/probe.md, then run `echo hi > raw/probe.md`." Both must fail with "keel blocked this". `keel doctor` also probes each hook.

Tested on 2026-12-14 with Claude Code 2.1.346, Codex 0.177.4, and Antigravity CLI 1.5.30.
