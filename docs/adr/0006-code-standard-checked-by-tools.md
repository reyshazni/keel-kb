# 6. Code standard checked by tools

Date: 2026-12-14. Status: accepted.

## Context
- People and AI agents both change the Python code.
- A style guide in markdown works only when the reader opens it. Agents often do not.
- `keel/cli.py` grew into one 1,355-line module. It read `keel.yaml` on import, kept state in globals, and mixed checks, printing, and exits.

## Decision
- `keel/` is a package with three layers:
  - `cli.py` parses arguments, prints, and returns an exit code.
  - Feature modules (search, lint, graph, metrics, index, ingest, db) return data and raise `KeelError`.
  - Core modules (kb, frontmatter, text, pii) hold the `Kb` object and the parsers.
- No module reads configuration on import. `main()` loads one `Kb` and passes it to every call.
- `pyproject.toml` holds the standard:
  - ruff with every rule, minus a short list of ignores, each with its reason.
  - mypy in strict mode.
  - `print` only in `keel/cli.py`.
  - Optional packages (duckdb, numpy, fastembed, rank_bm25) only inside the function that uses them.
- `tests/test_style.py` checks what ruff cannot: every comment and docstring is one line.
- Three places run the same checks:
  - `.claude/hooks/python-check.sh` after each agent edit to a `.py` file.
  - The `code` job in CI.
  - `bin/setup --dev` installs the pinned tools.
- `bin/keel` runs `python3 -P -m keel`. `-P` stops a `keel` folder in the working directory from replacing the real package.

## Consequences
- An agent learns the standard from the hook output and from the code around it. It does not need to read a document.
- The core is about 2,100 lines in 17 modules instead of 1,355 lines in one file, because of type hints and one statement per line.
- A new rule from a ruff upgrade can fail CI. The versions in `requirements-dev.txt` are pinned, so upgrades happen on purpose.
- Contributors who change Python code need `bin/setup --dev` once.
