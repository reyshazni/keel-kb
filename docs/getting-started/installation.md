# Installation

## What you need

| Need | Check with | Get it |
|---|---|---|
| git 2.42 or newer | `git --version` | macOS: `brew install git`. Ubuntu: `sudo apt-get install git` |
| Python 3.11 or newer | `python3 --version` | macOS: `xcode-select --install`. Ubuntu: `sudo apt-get install python3` |
| An AI agent that runs commands | | Claude Code, Codex CLI, Cursor, Gemini CLI, or Aider |

keel-kb runs on macOS and Linux. On Windows, use WSL.

## Install

=== "Ask your agent"

    Paste this into Claude Code, Codex, Cursor, Gemini CLI, or any agent that can run commands:

    ```text
    Install keel-kb for me and get it ready to use.

    1. Check that git is 2.42 or newer and Python is 3.11 or newer. If one is missing or too old, tell me the exact command to install it on my system, then stop.
    2. Clone https://github.com/reyshazni/keel-kb.git into a folder named keel-kb and work inside it.
    3. Run bin/setup. The last line must be SETUP OK. If a line starts with SETUP FAILED, show it to me and do what it says.
    4. Read AGENTS.md and follow it from now on.
    5. Show me it works: answer "How much is a tune-up?" from the demo KB, with its source.
    6. Ask me whether I want my own KB in local mode (personal notes on this device, no git) or git mode (shared, every change reviewed). Then set it up with https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/.
    ```

=== "Manual"

    ```sh
    git clone https://github.com/reyshazni/keel-kb.git
    cd keel-kb
    bin/setup
    ```

    The last line is `SETUP OK`. Then open your agent in the `keel-kb` folder and ask a question.

Without git, download the ZIP from GitHub instead of cloning, and use `mode: local`.

`bin/setup` is safe to run again. It does these steps:

1. It checks Python.
2. It makes a local `.venv` with DuckDB, for spreadsheet questions.
3. It tells you if ripgrep is missing. Search works without it, only slower.
4. It builds the index and runs the checks.

It never uses `sudo`. To import PDF, Word, and PowerPoint files, run `bin/setup --with-ingest`. That adds about 400 MB.

Without `.venv`, search and reading still work. Spreadsheet questions do not.

## If something fails

Read the line that starts with `SETUP FAILED`. It names the missing piece and the command that installs it.

## Next

[First steps](first-steps.md): ask your first question.
