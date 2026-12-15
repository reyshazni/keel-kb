# Installation

This page takes about 15 minutes. You need a Mac or a Linux computer. Windows is not supported yet.

You type each command below into a terminal, then press Enter.

- macOS: press Cmd+Space, type `Terminal`, press Enter.
- Linux: press Ctrl+Alt+T.

## 1. Install uv

uv installs keel and the Python it needs.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Close the terminal, open a new one, and check:

```sh
uv --version
```

It prints a version, such as `uv 0.9.0`. If it prints `command not found`, see [uv installation](https://docs.astral.sh/uv/getting-started/installation/).

## 2. Install keel

```sh
uv tool install keel-kb
keel --version
```

It prints a version, such as `keel 0.0.4`. If it prints `command not found`, run `uv tool update-shell`, then open a new terminal.

## 3. Install an AI agent

keel works with these 3 agents. Install one. Each needs an account with that company.

| Agent | Install command | Account |
|---|---|---|
| Claude Code | `curl -fsSL https://claude.ai/install.sh \| bash` | A Claude Pro, Max, Team, or Enterprise plan. [Claude Code setup](https://code.claude.com/docs/en/setup) |
| Codex | `brew install --cask codex`, or `npm i -g @openai/codex` | A ChatGPT plan. [Codex](https://github.com/openai/codex) |
| Antigravity | `curl -fsSL https://antigravity.google/cli/install.sh \| bash` for the `agy` command, or the app from [antigravity.google/download](https://antigravity.google/download) | A Google account. [Antigravity CLI](https://antigravity.google/docs/cli) |

Start the agent once and sign in: type `claude`, `codex`, or `agy`, and follow the steps it shows. Then quit it.

## 4. Try the demo

The demo is a knowledge base for Acme Bikes, a fictional bike shop.

```sh
keel init acme-demo --demo
cd acme-demo
keel search tune-up
```

The last command prints `operations-do-a-tune-up` and a summary. keel works.

## 5. Start your agent in the demo

In the same terminal, inside `acme-demo`, type one of:

```sh
claude
codex
agy
```

The first time, your agent asks you to trust this folder. This turns on keel's rules and its write guard:

| Agent | What you do the first time |
|---|---|
| Claude Code | Confirm that you trust the folder |
| Codex | Choose to trust the project. Then type `/hooks`, and trust the `keel hook pre-tool` hook |
| Antigravity | Nothing |

Now ask: `How much is a tune-up?` The answer is "79 USD, parts extra", with the note it came from.

In the Antigravity app, use File, then Open Folder, and pick `acme-demo`.

## Optional extras

| You want | Run |
|---|---|
| Import PDF, Word, and PowerPoint files. Adds about 400 MB | `uv tool install "keel-kb[ingest]"` |
| Faster search | macOS: `brew install ripgrep`. Ubuntu: `sudo apt-get install ripgrep` |
| A KB shared through git | git. macOS: `xcode-select --install`. Ubuntu: `sudo apt-get install git` |

## Or ask your agent to do it

If your agent is already installed, paste this into it:

```text
Install keel-kb for me and get it ready to use.

1. Check that uv is installed with `uv --version`. If it is missing, show me the install command from https://docs.astral.sh/uv/getting-started/installation/ for my system, then stop.
2. Run `uv tool install keel-kb`, then `keel --version`.
3. Run `keel init acme-demo --demo`.
4. Answer "How much is a tune-up?" with `keel -C acme-demo search tune-up` and `keel -C acme-demo get <id>`, and show the source.
5. Tell me to quit you, run `cd acme-demo`, and start you again there, so your rules and write guard load.
```

## If something fails

| Message | Do this |
|---|---|
| `uv: command not found` or `keel: command not found` | Open a new terminal. If it still fails, run `uv tool update-shell`, then open a new terminal |
| `no keel.yaml in ... or above` | Run `cd acme-demo` first, or add `-C acme-demo` after `keel` |
| `already has AGENTS.md ... not written by keel` | The folder already has agent files. Use a new folder name |
| `this KB uses format N` | Run `uv tool upgrade keel-kb` |
| The agent writes to `raw/` without being stopped | Start the agent inside the KB folder, and do the trust step in section 5 |

## Get help

Run this in your KB folder, then paste the result in your message or in a [GitHub issue](https://github.com/reyshazni/keel-kb/issues/new?template=bug.md):

```sh
keel doctor --copy
```

`keel doctor` checks your install, your KB, your agents' write guard, the search index, and git, all offline. It shows a fix for each problem. The report leaves out your name, your computer's name, your folder paths, your KB's name, and note content, so you can send it as it is.

## Next

[First steps](first-steps.md): 5 questions that show what keel does, in 10 minutes.
