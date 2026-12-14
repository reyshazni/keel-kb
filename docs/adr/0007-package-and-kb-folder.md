# 7. Package and KB folder

Date: 2026-12-14. Status: accepted.

## Context
- Up to 0.1, a KB lived inside a copy or fork of this repository, next to the toolkit code.
- To update, users merged toolkit changes into a repository full of their notes. That caused conflicts.
- A fork of a public repository is public, and a pull request from a fork targets this repository by default. Notes could leak upstream.
- `uv tool install git+...` fails on this repository: uv makes its own SHA-1 git copy, and this repository is SHA-256 (ADR 0005).

## Decision
- keel ships as the package `keel-kb` on PyPI, with the `keel` command. Users install it with `uv tool install keel-kb`.
- A KB is any folder with a `keel.yaml`. keel finds it by walking up from the current folder, or from `keel -C <folder>`. `keel init` makes one. It is not a fork, so it has no link to this repository.
- keel manages a short list of files in each KB: `AGENTS.md`, `CLAUDE.md`, `.claude/skills/kb-*`, and in git mode `.github/workflows/keel.yml`. `keel upgrade` replaces them and shows the diff. Everything else belongs to the user.
- Rules for one KB go in `AGENTS.local.md`, which keel never changes. `CLAUDE.md` imports it.
- `keel.yaml` carries `format`. keel refuses a newer format, so an old keel never misreads a new KB.
- Templates and PII packs ship in the package. A `templates/` or `pii/` folder in the KB overrides them.
- The version comes from the git tag `vX.Y.Z`. `release.yml` builds, smoke-tests, and publishes with PyPI trusted publishing, so no token is stored.

## Consequences
- Updating keel never merges into a user's notes.
- A user who edits a managed file loses the edit on the next `keel upgrade`. The diff shows it first.
- The demo KB ships inside the wheel for `keel init --demo`.
- `bin/keel` and `bin/setup` remain for contributors who work on a clone.
- KBs made from a copy of the repository before 0.2 move by hand. The Upgrade guide lists the steps.
