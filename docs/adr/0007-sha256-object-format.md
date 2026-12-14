# 7. SHA-256 object format

Date: 2026-12-14. Status: accepted.

## Context
The GitHub repository was created with the SHA-256 object format. Git cannot push between SHA-1 and SHA-256 repositories.

## Decision
The repository uses SHA-256. The local clone was made with `git init --object-format=sha256`.

## Consequences
- Contributors need a git version with SHA-256 support. Use git 2.42 or newer.
- `actions/checkout` does not support SHA-256 repositories. CI fetches the commit with plain `git` commands instead.
- Some git tools and hosting features have partial SHA-256 support. If a tool fails on this repo, check its SHA-256 support first.
