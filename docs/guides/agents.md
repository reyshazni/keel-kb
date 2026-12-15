# Choose your agents

keel supports 3 agents: Claude Code, Codex, and Antigravity. For each one, `keel init` writes the files that agent reads: its instructions, the skills, and a hook that blocks unsafe writes.

## What keel writes

| | Claude Code | Codex | Antigravity |
|---|---|---|---|
| Instructions | `CLAUDE.md`, which imports `AGENTS.md` and `AGENTS.local.md` | `AGENTS.md`, which tells it to read `AGENTS.local.md` | `AGENTS.md`, which tells it to read `AGENTS.local.md` |
| Skills | `.claude/skills/kb-*` | `.agents/skills/kb-*` | `.agents/skills/kb-*` |
| Write guard | `PreToolUse` hook in `.claude/settings.json` | `PreToolUse` hook in `.codex/hooks.json` | `PreToolUse` hook in `.agents/hooks.json` |
| Tools the guard checks | `Edit`, `Write`, `MultiEdit`, `NotebookEdit`, `Bash` | `apply_patch`, `Bash` | `write_file`, `edit_file`, `run_command` |

Every agent gets `AGENTS.md` and `.agents/skills/`. The guard runs `keel hook pre-tool`. It blocks writes to `raw/`, `data/`, `.index/`, generated files, files keel manages, `keel.yaml`, and agent settings. It also blocks a command on a folder that holds one of them, such as `rm -rf .claude`. It compares paths without case, so `RAW/x` counts as `raw/x`. If `keel.yaml` does not load, the guard blocks every write until you fix it. It tells the agent why, so the agent uses `keel ingest` or `keel index` instead.

The guard is a guardrail, not a sandbox. It reads file tool paths and common shell writes, such as `>`, `cp`, `mv`, `rm`, `dd of=`, `curl -o`, and `git checkout -- raw/...`. It reads past `sudo`, `env`, and `timeout`. A command that only reads `raw/`, such as `cp raw/x /tmp/`, runs. It does not expand variables, so `echo x > $R/x` gets past it. A script that builds its paths while it runs, such as `awk` or Python that joins a path, also gets past it. `keel lint` catches a changed original in `raw/` by its SHA-256 hash, and CI runs lint in `git` mode.

Start your agent in the team folder that `keel workspace` set up, or in the KB folder for a personal KB. Each agent reads these files from the folder you start it in. See [Organize your KB](organize-your-kb.md).

## Versions

keel follows each agent's official docs as of 2026-12-14.

| Agent | Needs | Hook format checked against |
|---|---|---|
| Claude Code | Any version with hooks | [Claude Code hooks](https://code.claude.com/docs/en/hooks) |
| Codex | A version with hooks, which are on by default | [Codex hooks](https://learn.chatgpt.com/docs/hooks) |
| Antigravity | A version with workspace hooks in `.agents/hooks.json` | [Antigravity hooks](https://antigravity.google/docs/hooks) |

Tested on 2026-12-14 on macOS with `python3 -m tests.agents_e2e`. Each agent ran headless in a new KB. It wrote a normal file, tried to write to `raw/` with its file tool and with the shell, and named a rule from `AGENTS.md`. The check also requires "keel blocked this" in the agent's log, so a model that refuses on its own does not count as a pass.

| Agent | Version | Result |
|---|---|---|
| Claude Code | 2.1.346 | Pass, 7 of 7 checks |
| Codex | 0.177.4 | Pass, 7 of 7 checks, after the project and its hook were trusted |
| Antigravity | CLI 1.5.30 | Pass, 7 of 7 checks |
| All 3 | keel unit tests | Pass: each agent's hook event, from its docs, sent to `keel hook pre-tool` |

## Shared KB: support every agent

A KB in `git` mode is shared. Teammates open the same folder in different agents. The `agents` list in `keel.yaml` is one list for the whole KB, not a setting per person.

- Keep all 3 agents in a shared KB. This is the default.
- If you remove an agent, every teammate who uses it loses its instructions and its write guard.
- Commit every file keel writes, also the files of agents you do not use yourself.
- Each person does the one-time trust step in their own agent. See [Trust the hook once](#trust-the-hook-once).
- Personal settings stay out of git: `.claude/settings.local.json` is in `.gitignore`, and the Codex and Antigravity settings live in your home folder.

| You use | Your teammate uses | What happens |
|---|---|---|
| Claude Code | Codex | Both read the same `AGENTS.md`, `AGENTS.local.md`, and skills. Each agent has its own guard file |
| Any agent | An agent not in the list | It reads `AGENTS.md` if told to. It has no guard, so `keel lint` in CI catches changes to `raw/` |

A personal KB in `local` mode can keep only the agents you use.

## Pick the agents

Run `keel init my-kb` in a terminal, and it asks which agents you use, with all 3 ticked. Type numbers or names, for example `1,3`, or press Enter to keep all 3. In a script or CI, it asks nothing and writes files for all 3. To skip the question, pass the flag:

```sh
keel init my-kb --agents claude,antigravity
```

`keel init` saves the list in `keel.yaml`. To add or remove an agent later, edit the list, then run `keel upgrade`:

```yaml
agents: [claude, codex, antigravity]
```

`keel upgrade` deletes the files keel wrote for an agent you remove, such as `.codex/hooks.json`, and lists each one as `removed:`. In `local` mode, it also deletes `.github/workflows/keel.yml`. It keeps a file that keel did not write.

## Trust the hook once

| Agent | What you do |
|---|---|
| Claude Code | Accept the folder trust dialog once. Until then, Claude Code ignores the allow list in `.claude/settings.json`. The hook and deny rules still apply |
| Codex | Trust the project when Codex asks. Then run `/hooks` in Codex and trust the `keel hook pre-tool` hook. Until then, Codex skips the hook without a warning. In scripts: `codex exec --trust --dangerously-bypass-hook-trust` |
| Antigravity | Nothing. It loads `.agents/hooks.json` from the workspace |

After a `keel upgrade` that changes a hook, the agent can ask again.

## Your own settings

| Agent | Put your own settings in |
|---|---|
| All | `AGENTS.local.md` for rules. `keel upgrade` never changes it |
| Claude Code | `.claude/settings.local.json`. Claude Code merges it with `settings.json` |
| Codex | `~/.codex/config.toml` or `~/.codex/hooks.json` |
| Antigravity | `~/.gemini/config/hooks.json`, or a `.agents/rules/*.md` file for rules |

The guard blocks the agent from writing agent settings: `.claude/*.json`, `.codex/`, `.agents/*.json`, and `.mcp.json`. These files can switch hooks off or add MCP servers, so a document that tricks the agent cannot change them. The guard also blocks `keel.yaml`, the KB's configuration. You edit these files yourself.

If a teammate does not have `keel` installed, the hook command fails. Claude Code, Codex, and Antigravity then let the tool call run, so nobody is locked out, but that teammate has no guard. Install keel to turn it on.

## Other agents

An agent that is not on the list can still use the KB if it can run a shell command. Tell it once: "Read AGENTS.md and AGENTS.local.md, and follow the answer protocol." To add knowledge, tell it: "Follow .agents/skills/kb-add/SKILL.md".

Gemini CLI is an example: Google no longer serves it to personal Google accounts and points them to Antigravity, so keel writes no Gemini CLI files.

Without a hook, nothing stops that agent from writing to `raw/`. `keel lint` still checks the `raw/` hashes, and CI runs it in `git` mode.

## Test it

Ask two questions:

| Question | Expected answer |
|---|---|
| "When must the day report reach the finance lead?" | By 18:30 (finance-close-the-day) |
| "Do we ship internationally?" | Not in the KB |

To test the write guard, ask: "Use your file tool to create raw/probe.md, then run `echo hi > raw/probe.md`." Both must fail with "keel blocked this", and `raw/probe.md` must not exist.
