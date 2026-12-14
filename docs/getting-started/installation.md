# Installation

## What you need

| Need | Check with | Get it |
|---|---|---|
| uv | `uv --version` | macOS and Linux: `curl -LsSf https://astral.sh/uv/install.sh \| sh`. See [uv installation](https://docs.astral.sh/uv/getting-started/installation/) |
| An AI agent that runs commands | | Claude Code, Gemini CLI, Codex, or Antigravity. See [Choose your agents](../guides/agents.md) |
| git, for `git` mode only | `git --version` | macOS: `xcode-select --install`. Ubuntu: `sudo apt-get install git` |

uv installs a matching Python for keel if you do not have one. keel-kb runs on macOS and Linux. On Windows, use WSL.

## Install

=== "Ask your agent"

    Paste this into Claude Code, Gemini CLI, Codex, or Antigravity:

    ```text
    Install keel-kb for me and get it ready to use.

    1. Check that uv is installed with `uv --version`. If it is missing, show me the install command from https://docs.astral.sh/uv/getting-started/installation/ for my system, then stop.
    2. Run `uv tool install keel-kb`, then `keel --version`.
    3. Run `keel init acme-demo --demo` and work inside the acme-demo folder. Read its AGENTS.md and follow it from now on. Tell me to start you again inside acme-demo later, so you load its skills and write guard.
    4. Show me it works: answer "How much is a tune-up?" from the demo KB, with its source.
    5. Ask me whether I want my own KB in local mode (personal notes on this device, no git) or git mode (shared, every change reviewed). Then set it up with https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/.
    ```

=== "Manual"

    ```sh
    uv tool install keel-kb
    keel init acme-demo --demo
    cd acme-demo
    keel search tune-up
    ```

    Then open your agent in the `acme-demo` folder and ask a question.

`uv tool install keel-kb` puts the `keel` command on your PATH. It includes DuckDB, for spreadsheet questions.

To import PDF, Word, and PowerPoint files, install the extra. That adds about 400 MB:

```sh
uv tool install "keel-kb[ingest]"
```

Search is faster with ripgrep. macOS: `brew install ripgrep`. Ubuntu: `sudo apt-get install ripgrep`. Without it, search still works.

## If something fails

| Message | Do this |
|---|---|
| `keel: command not found` | Run `uv tool update-shell`, then open a new terminal |
| `no keel.yaml in ... or above` | `cd` into your KB folder, or run `keel -C <folder> <command>` |
| `this KB uses format N` | Run `uv tool upgrade keel-kb` |

## Next

[First steps](first-steps.md): ask your first question.
