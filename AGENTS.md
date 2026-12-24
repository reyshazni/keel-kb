# AGENTS.md

This repo builds keel, the CLI and Python package `keel-kb`. It is the toolkit, not a knowledge base. Each user's KB is a separate folder made with `keel init`. This file tells any agent how to change and release keel. It follows the agents.md format.

## Layout

| Path | What it holds |
|---|---|
| `keel/` | The package. `cli.py` parses, prints, and sets exit codes. Feature modules return data and raise `KeelError`. Core: `kb.py`, `frontmatter.py`, `text.py`, `pii.py` |
| `keel/own/`, `keel/wsplan/` | What keel owns inside the user's own files: the marked block, the backup, and the record (`own/`). The plan of what one `keel workspace` run will change, worked out before it writes (`wsplan/`) |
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

Two more live checks use the `claude` CLI and call its model. Each one makes its own temp folder. Run them after a change to how keel keeps the user's agent files.

```sh
.venv/bin/python3 -m tests.loading_e2e [--control]       # Claude Code still follows a workspace AGENTS.md rule. Needs claude
.venv/bin/python3 -m tests.conflict_e2e --runs 10        # the agent asks the user when a user rule conflicts with a keel rule. Needs uv, git, claude
```

Add `--control` to run the same check without the part under test. Add `--keep` to keep the temp folder.

The code standard lives in `pyproject.toml`. A hook runs it after each edit to a `.py` file and reports what to fix.

## Rules for changes

- One function, one job: complexity 8, 30 statements, 4 returns, 5 arguments, 40 lines at most. If the honest name needs "and", split it. See [ADR 0011](docs/adr/0011-code-built-to-change.md).
- Module layers are fixed in `pyproject.toml` (`[tool.importlinter]`). A lower layer never imports a higher one. A new module goes into the right layer there.
- To add or remove an AI agent, change its entry in `keel/agents.py` and its files in `keel/assets/`. Nothing else names an agent.
- Keep `keel/` stdlib-only, except `duckdb`. Import optional packages inside the function that uses them.
- A change that users see goes in `CHANGELOG.md` under `## Unreleased`, as one point. Breaking changes start with "Breaking:" and give the upgrade step.
- A change to the note format or `keel.yaml` keys is breaking. Raise `API_VERSION` in `keel/kb.py` only with a `keel migrate` step and a major version.
- Never put real organization data, real names, or personal data in the demo or tests.
- Commit messages: `<prefix>: <5 words at most>`, prefixes `feat`, `fix`, `docs`, `chore`, `ci`. Say what changed, one kind of change per commit. Never use words like tidy, misc, findings, or merge.

## Release

The git tag is the version. Nothing else sets it: `pyproject.toml` keeps `0.0.0`, and `release.yml` writes the tag's version at build time.

| Rule | Value |
|---|---|
| Tag format | `v` + SemVer: `v0.0.1`. Release candidate: `v0.0.1rc1` (no hyphen) |
| Where | A commit on `main` that passed CI. `release.yml` refuses a commit that is not on `main`. Make sure that CI passed before you tag |
| Notes | `CHANGELOG.md` must have a `## X.Y.Z (YYYY-MM-DD)` section, or the release fails |
| Patch `vX.Y.Z+1` | Bug fix only |
| Minor `vX.Y+1.0` | New feature that keeps every KB and `keel.yaml` working |
| Major `vX+1.0.0` | Any breaking change, with "Breaking:" notes in `CHANGELOG.md` and a `keel migrate` step |

Steps:

1. Open a pull request that renames `## Unreleased` in `CHANGELOG.md` to `## X.Y.Z (YYYY-MM-DD)`. Merge it.
2. Tag the merge commit on `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. `release.yml` checks the tag, builds, smoke-tests the wheel, publishes to PyPI with trusted publishing, and creates the GitHub Release.

Never push a tag without the user's approval. A version on PyPI cannot be replaced, only yanked.
