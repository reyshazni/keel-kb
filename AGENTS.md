# AGENTS.md

This repo builds keel, the CLI and Python package `keel-kb`. It is the toolkit, not a knowledge base. Each user's KB is a separate folder made with `keel init`. This file tells any agent how to change and release keel. It follows the agents.md format.

## Layout

| Path | What it holds |
|---|---|
| `keel/` | The package. `cli.py` parses, prints, and sets exit codes. Feature modules return data and raise `KeelError`. Core: `kb.py`, `frontmatter.py`, `text.py`, `pii.py` |
| `keel/assets/` | Files `keel init` writes into a KB. All are managed, so `keel upgrade` replaces them in every KB, except `README.md`, `AGENTS.local.md`, `keel.yaml`, and `glossary.md` (written once), and `gitignore` and `gitattributes` (lines merged in) |
| `keel/templates/`, `keel/pii/`, `keel/hints/` | Doc templates, masking packs, connector probe hints |
| `examples/acme-kb/` | The demo KB, a real KB folder. The wheel ships it for `keel init --demo` |
| `bench/` | Retrieval benchmark. Run as modules: `python -m bench.beir` |
| `docs/` | The docs site. `docs/adr/` holds the decisions |

## Setup and checks

```sh
bin/setup --dev                              # .venv with keel installed editable, ruff, mypy, lint-imports, vulture
bin/keel -C examples/acme-kb search refund   # bin/keel runs this checkout's keel
.venv/bin/ruff format . && .venv/bin/ruff check . && .venv/bin/mypy
.venv/bin/lint-imports && .venv/bin/vulture         # module layers, dead code
.venv/bin/python3 -m unittest
bin/keel -C examples/acme-kb index           # after you change the demo or the index format
bin/keel -C examples/acme-kb upgrade         # after you change anything in keel/assets/
```

After a change to agent files, hooks, or `keel init`, run the local agent check. It builds the wheel, installs it in a temp venv, makes a KB, and runs each installed agent headless against the write guard. Each agent needs its latest version and a signed-in CLI. Live runs call the agents' models.

```sh
.venv/bin/python3 -m tests.agents_e2e                    # all agents found on PATH
.venv/bin/python3 -m tests.agents_e2e --no-live          # install, init, lint, and hook checks only
.venv/bin/python3 -m tests.agents_e2e --agents codex --keep
```

The code standard lives in `pyproject.toml`. A hook runs it after each edit to a `.py` file and reports what to fix.

## Rules for changes

- One function, one job: complexity 8, 30 statements, 4 returns, 5 arguments, 40 lines at most. If the honest name needs "and", split it. See [ADR 0011](docs/adr/0011-code-built-to-change.md).
- Module layers are fixed in `pyproject.toml` (`[tool.importlinter]`). A lower layer never imports a higher one. A new module goes into the right layer there.
- To add or remove an AI agent, change its entry in `keel/agents.py` and its files in `keel/assets/`. Nothing else names an agent.
- Keep `keel/` stdlib-only, except `duckdb`. Import optional packages inside the function that uses them.
- A change that users see goes in `CHANGELOG.md` under `## Unreleased`, as one point. Breaking changes start with "Breaking:" and give the upgrade step.
- A change to the note format or `keel.yaml` keys is breaking. Raise `FORMAT` in `keel/kb.py` only with a `keel migrate` step.
- Never put real organization data, real names, or personal data in the demo or tests.
- Commit messages: `<prefix>: <5 words at most>`, prefixes `feat`, `fix`, `docs`, `chore`, `ci`. Say what changed, one kind of change per commit. Never use words like tidy, misc, findings, or merge.

## Release

The git tag is the version. Nothing else sets it: `pyproject.toml` keeps `0.0.0`, and `release.yml` writes the tag's version at build time.

| Rule | Value |
|---|---|
| Tag format | `v` + SemVer: `v0.0.1`. Release candidate: `v0.0.1rc1` (no hyphen) |
| Where | A commit on `main` that passed CI. `release.yml` refuses a commit that is not on `main`. Make sure that CI passed before you tag |
| Notes | `CHANGELOG.md` must have a `## X.Y.Z (YYYY-MM-DD)` section, or the release fails |
| While at `0.0.x` | Any change, also a breaking one, ships as a patch: the design is still settling. Mark breaking changes with "Breaking:" in `CHANGELOG.md` |
| Patch `vX.Y.Z+1` | Bug fix only, from `0.1.0` on |
| Minor `vX.Y+1.0` | New feature. Before 1.0, also a breaking change, with "Breaking:" notes and `keel migrate` |
| Major | After 1.0, any breaking change |

Steps:

1. Open a pull request that renames `## Unreleased` in `CHANGELOG.md` to `## X.Y.Z (YYYY-MM-DD)`. Merge it.
2. Tag the merge commit on `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. `release.yml` checks the tag, builds, smoke-tests the wheel, publishes to PyPI with trusted publishing, and creates the GitHub Release.

Never push a tag without the user's approval. A version on PyPI cannot be replaced, only yanked.
