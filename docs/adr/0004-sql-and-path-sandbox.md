# 4. SQL and path sandbox

Date: 2026-12-14. Status: accepted.

## Context
Agents run `bin/keel sql`, `get`, and `source` without a prompt, and ingested files can carry prompt injection. Before this decision, `sql "select * from read_text('/etc/hosts')"` and `get /etc/hosts` printed files from outside the KB.

## Decision
- `sql` accepts exactly one statement, and DuckDB's own parser must classify it as SELECT.
- The query connection is read-only, with `enable_external_access` off and `lock_configuration` on. A query sees only the loaded tables: no files, no URLs, no extensions, and no `SET` to undo it.
- `get` and `source` resolve a path inside `kb_root` only, and refuse anything else.

## Consequences
- An agent cannot be tricked into reading local files or calling URLs through these commands.
- Users cannot query a CSV by path. They ingest it, then query the table.
- Tests in `tests/test_cli.py` cover each guard.
