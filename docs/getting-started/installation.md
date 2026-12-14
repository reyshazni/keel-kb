# Installation

## What you need

| Need | Check with | Get it |
|---|---|---|
| git 2.42 or newer | `git --version` | macOS: `brew install git`. Ubuntu: `sudo apt-get install git` |
| Python 3.11 or newer | `python3 --version` | macOS: `xcode-select --install`. Ubuntu: `sudo apt-get install python3` |
| An AI agent that runs commands | | Claude Code, Codex CLI, Cursor, Gemini CLI, or Aider |

keel-kb runs on macOS and Linux. On Windows, use WSL.

## Install

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
bin/setup
```

The last line is `SETUP OK`. Without git, download the ZIP from GitHub instead of cloning, and use `mode: local`. If you prefer, open your agent in the folder and type "setup". It runs `bin/setup` for you.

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
