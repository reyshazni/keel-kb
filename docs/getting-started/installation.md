# Installation

Install keel and an AI agent, then ask the demo KB a question. You need macOS or Linux.

Type each command into a terminal. On macOS, press Cmd+Space and type `Terminal`. On Linux, press Ctrl+Alt+T.

## 1. Install uv

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new terminal. If `uv --version` fails, see [uv installation](https://docs.astral.sh/uv/getting-started/installation/).

## 2. Install keel

```sh
uv tool install keel-kb
keel --version
```

To import PDF, Word, and PowerPoint files, run `uv tool install "keel-kb[ingest]"` instead (about 400 MB).

## 3. Install an AI agent

Install one agent, then type its command once and sign in.

| Agent | Install | Command | Account |
|---|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/setup) | `curl -fsSL https://claude.ai/install.sh \| bash` | `claude` | Claude Pro, Max, Team, or Enterprise |
| [Codex](https://github.com/openai/codex) | `npm i -g @openai/codex` | `codex` | ChatGPT plan |
| [Antigravity](https://antigravity.google/docs/cli) | `curl -fsSL https://antigravity.google/cli/install.sh \| bash` | `agy` | Google account |

## 4. Try the demo

The demo is a KB for Acme Bikes, a fictional bike shop.

```sh
keel init acme-demo --demo
cd acme-demo
keel search tune-up
```

If the output starts with `operations-do-a-tune-up`, keel works.

## 5. Start your agent in the demo

Inside `acme-demo`, type `claude`, `codex`, or `agy`. The first time, trust the folder. This turns on the keel rules and the write guard, a hook that stops the agent from editing protected files. In Codex, also type `/hooks` and trust the `keel hook pre-tool` hook.

Ask `How much is a tune-up?`. The agent answers "79 USD, parts extra" and names its source note.

## If something fails

| Message | Do this |
|---|---|
| `command not found` | Open a new terminal. If it still fails, run `uv tool update-shell` |
| `no keel.yaml in ... or above` | Run the command inside the KB folder, or add `-C <folder>` after `keel` |
| `already has AGENTS.md ... not written by keel` | Use a new folder name |
| `this KB uses apiVersion keel/vN` | Run `uv tool upgrade keel-kb` |
| `uses keys of keel 0.0.x` | Run `keel migrate` in the KB folder |
| The agent edits `raw/` and nothing stops it | Start the agent inside the KB folder and trust it |

For any other problem, run `keel doctor` in your KB folder. It shows a fix for each problem it finds. To ask for help, run `keel doctor --copy` and paste the report into a [GitHub issue](https://github.com/reyshazni/keel-kb/issues/new?template=bug.md). The report leaves out names, paths, and note content.

Next: [First steps](first-steps.md).
