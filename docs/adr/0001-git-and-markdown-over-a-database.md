# 1. Git and markdown over a database

Date: 2026-12-14. Status: accepted.

## Context
Rules, decisions, and how-tos change slowly and need review before they apply. Agents need to read them without API keys or servers.

## Decision
Docs are markdown files with YAML frontmatter in git. Generated indexes, a graph, and DuckDB tables are rebuilt from the files.

## Consequences
- Every change has a diff, an author, and a review.
- Agents need only a shell and `bin/keel`.
- No per-file read permission. Confidential content needs a separate repo.
- No web editor. People use an agent or a terminal.
