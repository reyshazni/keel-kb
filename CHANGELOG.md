# Changelog

## Unreleased

- Claude Code, Gemini CLI, Codex, and Antigravity are supported. `keel init` writes each agent's files: `CLAUDE.md` and `.claude/`, `.gemini/settings.json`, `.codex/hooks.json`, and `.agents/hooks.json` for Antigravity. Skills go to `.agents/skills/` for all agents, and to `.claude/skills/` for Claude Code. The `keel hook pre-tool` write guard runs in all 4 and checks Gemini's `write_file`, `replace`, and `run_shell_command`, Codex's `apply_patch`, and Antigravity's `write_file`, `edit_file`, and `run_command`. `keel init --agents claude,codex` and `agents:` in `keel.yaml` pick the agents. Without the key, keel writes files for all 4. The guard in Gemini CLI needs version 0.26.0 or later.
- `keel init` in a terminal asks for the mode and the agents you did not pass as flags. In scripts and CI it asks nothing and uses the defaults. Messages and prompts share one look: `✓`, `✗`, `!`, `•`, and `?`, with no color when `NO_COLOR` is set or output is not a terminal.
- PII is configurable in `keel.yaml`: `pii_packs: []` turns checks off. `pii_errors` and `pii_warnings` set the action (block, mask, warn, off). `pii_mask` sets the style (label, stars, keep-ends, redact), with `pii_mask_keep` characters kept at each end. A pack rule can override its own action. `keel lint --fix-pii` masks existing docs. Masking never changes `raw/`, so a secret in an ingested file still blocks.
- Ingest provenance: `keel ingest --origin <url> --source-modified <time>` records where a file came from in two new `raw/MANIFEST.csv` columns. Older manifests upgrade in place. `--images link` (default) keeps images from PDF, Word, and PowerPoint as files in `raw/` next to the original, instead of base64 in the draft. `describe` adds model-written descriptions marked unverified. `drop` leaves them out.
- File names equal ids: `keel new` and `keel import` write `<id>.md`, so `[[id]]` links open in Obsidian. Lint warns when a file name differs from its id. The demo files are renamed to match.
- `keel get --toc` lists headings with line numbers and word counts. `get` shows a token estimate. Search snippets name their section, so the agent reads only that section.
- `keel import <wiki>` moves a Karpathy-style LLM wiki into a KB. Dry run by default, with a report of every link, source, and page it cannot move. It keeps `raw/` with hashes, `index.md` and `log.md` as history, rewrites `[[wikilinks]]` to ids, pins git-clone sources to a commit, turns `(conf, src, date)` tags into footnotes, keeps unknown frontmatter as `x_*`, blocks pages with secrets, and never overwrites an edited doc.
- `keel propose --branch <name>` (git mode) runs index and lint, then commits only KB files on a new branch, ready for a pull request.
- Search: `keel index` builds a BM25 index in `.index/search.sqlite` (stdlib SQLite FTS5). Search takes the top 200 candidates from it instead of reading every file, and weights each term by how rare it is (IDF). Without a fresh index, search scans files as before. See ADR 0008.
- `max_classification` in `keel.yaml` caps the classification of docs in a KB, so a team or client KB cannot hold confidential notes by mistake. The docs add "One KB per audience".
- Provenance checks in lint: footnotes `[^n]` must be defined and point to a path in `sources`, and an active doc with several sources and no footnotes gets a warning. New `contradicts` relation keeps a conflict visible until the owner resolves it. A raw file that no doc cites gets a warning. A code block in an active `sop` that is not copied from a raw source gets a warning.
- Index: `kb/index.md` now tells agents to run `keel search` first, matching `AGENTS.md`. A domain index above 200 rows splits into `INDEX-N.md` parts. Lint warns when a generated index passes 25 KB.
- Live sources: `repo:<remote>@<40-char sha>:<path>` cites a file in a git repository at one commit. Lint rejects a `repo:` source without the full commit. `keel capture --via "cmd: <command>"` saves command output to `raw/cmd/` with the command, time, and hash. The kb-add skill uses both.
- Write guard: `.claude/settings.json` is now managed, and it registers `keel hook pre-tool`. The hook blocks agent writes (Edit, Write, and common shell writes such as `cp`, `>`, `sed -i`) to `raw/`, `data/`, `.index/`, generated files, files keel manages, and paths outside the KB. Put your own settings in `.claude/settings.local.json`.
- PII: the `default` pack now blocks cloud access key IDs (AWS, Alibaba Cloud), private keys, service account keys, and GitHub, GitLab, and Slack tokens. It warns on private IP addresses and home folder paths. `keel ingest --mask-warnings` masks warnings in the draft and keeps `raw/` unchanged.
- Fix: `sources` must be relative paths inside the KB. Before, an absolute path such as `/etc/hosts` passed lint, and `keel index` loaded it into DuckDB, where `keel sql` could read it.
- keel is a package: `uv tool install keel-kb` installs the `keel` command. Each KB is its own folder with a `keel.yaml`. keel finds it by walking up from the current folder, or `keel -C <folder>`.
- `keel init <folder> [--mode git|local] [--demo]` makes a KB: config, starter glossary, `AGENTS.md`, `CLAUDE.md`, skills, and in git mode a CI workflow. `--demo` copies the Acme Bikes demo.
- `keel upgrade` refreshes the files keel manages (`AGENTS.md`, `CLAUDE.md`, `.claude/skills/kb-*`, `.github/workflows/keel.yml`) and shows the diff. `--check` changes nothing and exits 1 if any differ. Notes, `raw/`, `keel.yaml`, and `AGENTS.local.md` never change.
- `AGENTS.local.md` holds rules for one KB. `CLAUDE.md` imports it.
- `keel.yaml` has `format: 1`. keel refuses a KB with a newer format and says how to upgrade.
- A `pii/` or `templates/` folder in the KB overrides the packs and templates in keel.
- `keel hints [kind]` prints connector probe hints. The kb-connect skill uses it.
- Breaking: `bin/keel` runs only in a clone of this repo, for contributors. The demo KB has its own `keel.yaml` in `examples/acme-kb/`. `kb_root` still works for a KB folder inside a repo.
- Releases: a tag `vX.Y.Z` on `main` builds, smoke-tests, and publishes to PyPI. The tag is the version.

- Benchmark: independent results on Kubernetes + Stack Overflow, BEIR SciFact and NFCorpus, MIRACL en, es, id, ja, zh, and a FiQA scale test, with 95% intervals and significance tests.
- Code: `keel/` is a typed package of small modules instead of one `cli.py` file. Output, exit codes, and generated files are unchanged. `bin/keel` runs `python3 -P -m keel`, so a `keel` folder in the working directory cannot replace the real package.
- Code standard: ruff (every rule), mypy strict, and one-line comments and docstrings, set in `pyproject.toml`. CI runs it in a `code` job. An agent hook runs it after each edit to a `.py` file. `bin/setup --dev` installs the tools.
- Data-dictionary `table:` names must be letters, digits, and underscores before they reach SQL.
- `MANIFEST.csv` and chat captures record the time with the UTC offset.
- Benchmark scripts run as modules: `python -m bench.beir`, `python -m bench.run`, `python -m bench.scale`, `python -m bench.datasets.fetch`.
- The pull request template asks for What, Why, How, and Risk and Mitigation, as points.
- CLI `bin/keel`: search, get, glossary, graph, source, schema, sql, ingest, capture, new, index, lint, stale, eval. `bin/keel --version`.
- Two modes in `keel.yaml`: `mode: git` (changes are diffs you approve and commit, full frontmatter) and `mode: local` (personal notes, no git, the agent saves directly, 5 required fields). `bin/keel eval` no longer fails when a new KB has no eval cases.
- `keel.yaml` configuration: `kb_root`, languages, domains, PII packs, review period.
- Search: glossary aliases in every configured language, deterministic ranking, `[weak]` marks on low scores, repo-relative paths. The glossary is no longer a search result.
- `get` prints the sources a note came from.
- Search works in Japanese and Chinese: runs of these characters are split into 2-character pieces. Before, a whole Japanese or Chinese question was one token and matched nothing.
- Connector cards: a `source` card with a `tool` (MCP server or CLI), `scope`, `credentials`, `last_verified`, and the sections What lives here, How to query, Rules. Lint checks the structure for any tool. `bin/keel source --tool <name>` finds the card or exits 1. The `kb-connect` skill probes a tool and writes its card. `AGENTS.md` adds "no card, no query". Probe hints for Postgres, BigQuery, Grafana, Kubernetes.
- Metrics: a `metric` note type fixes the meaning of a number, and `bin/keel metric <word> --from --to` runs it read-only. A word that matches several metrics lists them, so the agent asks instead of picking one. Engines: `keel-sql`, `semantic-layer`, `sql-view`, `external`.
- Safety: `sql` runs one read-only SELECT with no file, URL, or extension access. `get` and `source` refuse paths outside the KB.
- PII packs `default` and `id`. Card numbers pass a Luhn check, so ISBNs and order numbers do not block.
- `bin/setup` never uses sudo. PDF, Word, and PowerPoint import is opt-in: `bin/setup --with-ingest`.
- Demo KB `examples/acme-kb`. Skills `kb-add`, `kb-capture`, `kb-review`. A generic `note` template.
- Docs site: Getting started, Guides, Concepts, Reference. Retrieval benchmark.
