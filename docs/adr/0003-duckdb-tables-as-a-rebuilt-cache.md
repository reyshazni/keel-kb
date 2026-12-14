# 3. DuckDB tables as a rebuilt cache

Date: 2026-12-14. Status: accepted.

## Context
Questions about numbers need exact answers. LLMs misread long tables pasted into text. The original CSV and Excel files must stay the source of truth, and git cannot diff a binary database file.

## Decision
- The original file stays in `raw/`, in git, with its sha256 in `raw/MANIFEST.csv`.
- A data-dictionary card in `kb/data-dictionary/` names the table, its source file, and its columns.
- `bin/keel index` loads every carded file into `data/kb.duckdb`. That file is a cache, listed in `.gitignore`.
- `bin/keel sql` answers number questions with SQL on that cache.

## Consequences
- A fresh clone gets the same tables after `bin/setup` or `bin/keel index`.
- No binary file and no merge conflicts in git.
- DuckDB is an optional dependency. Without it, every command except `sql` and `schema` still works.
- A changed spreadsheet is a new file in `raw/`, never an edit.
