# CLI

```mermaid
flowchart LR
  subgraph Read
    r1[search] --> r2[get]
    r3[glossary]
    r4[graph]
    r5[source]
    r6[schema] --> r7[sql]
  end
  subgraph Write
    w1[capture] --> w3[new]
    w2[ingest] --> w3
  end
  subgraph Check
    c1[index] --> c2[lint] --> c3[eval]
    c4[stale]
  end
  subgraph Folder
    f1[init] --> f2[upgrade]
    f3[workspace]
  end
  subgraph Team
    t1[sync] --> t2[propose]
  end
```

Install with `uv tool install keel-kb`. Every command except `init`, `hints`, `hook`, and `doctor` works on the KB around the current folder: keel walks up to the nearest `keel.yaml`, or finds the one KB a folder below, as in a team folder. `keel -C <folder> <command>` runs it as if you started in that folder. Paths in output are relative to the folder of `keel.yaml`. `keel --version` prints the version.

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `init` | `folder`, `--mode git\|local`, `--name N`, `--agents A,B`, `--demo` | `.`, `--mode git`, `--agents claude,codex,antigravity` | Makes a KB folder. In a terminal, it asks for the mode and agents you did not pass. Without a terminal, it takes the defaults. `--agents` picks the agents keel writes files for. `--demo` copies the Acme Bikes demo. Refuses a folder that has `keel.yaml`, a folder inside another KB, and an empty `--agents` list. Checks the folder before it writes a file, so a failed init leaves nothing behind |
| `workspace` | `--check`, `--diff` | | Sets up the KB's parent folder as the place to start your agent. Clones the repositories in `repos:` that are missing, then writes `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`, and `.agents/` there, pointing at the KB. Never changes a file keel did not write. Refuses a parent folder set up for another KB, and a KB folder name with characters other than letters, digits, `.`, `_`, and `-`. Prints a warning for each repository it skips. `--check` lists each file that differs as `new:` or `change:`, and exits 1 if any differ. With no difference, it prints one line. Add `--diff` to see each change. See [Organize your KB](../guides/organize-your-kb.md) |
| `upgrade` | `--check` | | Rewrites the files keel manages and prints the diff. Deletes the files keel wrote for an agent no longer in `agents:`, and the CI workflow in `local` mode, and prints each as `removed:`. `--check` changes nothing and exits 1 if any differ. If `keel workspace` set up the parent folder, its files are refreshed too, and its files for a removed agent are deleted. See [Upgrade](../guides/upgrade.md) |
| `migrate` | none | | Rewrites a `keel.yaml` from keel 0.0.x: the `pii_*` keys become the `masking:` block, old pack names get their new names, and the `languages` key goes. Moves `pii/` to `masking/`. Prints each change, and changes nothing on a current KB |
| `hook` | `pre-tool` | | The write guard for Claude Code, Codex, and Antigravity. It reads the tool call on stdin and exits 2 with a reason when the call writes to `raw/`, `data/`, `.index/`, generated files, files keel manages, `keel.yaml`, or agent settings (`.claude/*.json`, `.codex/`, `.agents/*.json`, `.mcp.json`), or to a folder that holds one. If `keel.yaml` does not load, it blocks every write. It finds `-C <folder>` from the agent's folder or a parent of it. On input it cannot read, it prints `keel hook: unexpected input` and exits 1. Writes outside the KB, such as code in an added repository, are left to the agent's own permissions, except the team folder's own agent files: `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`, and `.agents/`. `keel init` registers it in `.claude/settings.json`, `.codex/hooks.json`, and `.agents/hooks.json`. Antigravity gets a `{"decision": "deny"}` JSON on stdout instead of exit 2 |
| `doctor` | `--copy` | | Offline health report: install, KB, `domains:` against the folders in `kb/docs/`, uncommitted changes in git mode, managed files, each agent's write guard run on a test write to `raw/`, the team folder, index, lint, eval, and git. Each check shows a fix. Names, paths, and note content are left out, so you can send the report as it is. `--copy` also copies it to the clipboard. Exit 1 if a check fails |
| `hints` | `kind` | list | Probe hints for connector cards: `postgres`, `bigquery`, `grafana`, `kubernetes`. `secrets` shows how to keep a secret in the keychain |
| `search` | `query...`, `--also Q` (repeatable), `-n N`, `--domain D`, `--all`, `--json` | `-n 5` | Ranked docs with title, summary, and 2 snippets. Each snippet names its section, ready for `get --section`. Each `--also` is another query in other words. keel searches each query and merges the lists by reciprocal rank fusion. `--all` includes archived docs |
| `get` | `ref`, `--section HEADING`, `--lines A:B`, `--toc` | whole doc | Prints a doc by id or path, or one section, or a line range. The header shows the token estimate (characters / 4). `--toc` lists headings with line numbers and word counts. Headings in code blocks do not count. If several headings match `--section`, it prints the first and lists the others. A `--lines` range outside the doc is an error |
| `glossary` | `term...` | all rows | Glossary rows that match the term or an alias |
| `source` | `ref`, `--tool NAME` | list all | Lists pointer and connector cards, or prints one. `--tool` prints the connector card for a tool, or exits 1 with a pointer to `kb-connect` |
| `schema` | `table` | all | Data-dictionary cards and DuckDB columns |
| `metric` | `ref...`, `--from YYYY-MM-DD`, `--to YYYY-MM-DD` (exclusive) | | Shows a defined metric, or runs it for the period, with one row per value of each column in the note's `dimensions`. If the word matches several metrics, it runs each of them for the period. Without a period, it lists them and exits 2. Give both dates or neither, and `--from` must be before `--to`. For a metric answered outside the KB, the printed query gets the dates |
| `sql` | `query...`, `--limit N` | `--limit 200` | One read-only `select` or `with` statement over DuckDB tables |
| `graph` | `neighbors\|path\|orphans\|export\|build`, `ref`, `--to`, `--depth`, `--rel`, `--limit`, `--format mermaid\|dot\|json` | `--depth 1`, `--limit 15`, `--format mermaid` | Graph traversal. See [Doc format](doc-format.md#graph-relations) |
| `index` | none | | Writes `kb/index.md`, `kb/docs/*/INDEX.md`, `registry.yaml`, `.index/`, and loads DuckDB tables. A domain with more than 200 docs gets `INDEX-1.md`, `INDEX-2.md`, and so on, listed in its `INDEX.md`. Lint warns when an index passes 25 KB, because an agent searches it and does not read it whole |
| `lint` | `--mask` | | Checks frontmatter, ids, domains, links, relations, raw sha256, and data that masking packs match. Exit 1 on any error. `--mask` first masks matches of `mask` rules in `kb/` docs, never in `raw/` |
| `stale` | `--within DAYS` | 30 | Active docs whose `review_by` is within DAYS |
| `ingest` | `file`, `--domain D` (required), `--classification`, `--sheet`, `--table`, `--mask-warnings`, `--images link\|describe\|drop`, `--origin URL`, `--source-modified TIME` | `internal`, `--images link` | Copies the original into `raw/`, then makes an `inbox/` draft or a DuckDB table and a data-dictionary card. A new version of a table file reloads the table and points its card at the new file. Errors (secrets, cards) block. `--mask-warnings` replaces warnings (IPs, home paths, emails) in the draft with `[masked ...]`. `raw/` always keeps the original. `--images link` saves images from PDF, Word, and PowerPoint next to the original in `raw/`, and the draft links to them (needs docling). `describe` also adds model-written descriptions, marked as unverified. `--origin` and `--source-modified` record where the file came from in `raw/MANIFEST.csv` |
| `capture` | `--title T` (required), `--author A`, `--via V`, text on stdin | `--author`: your git `user.name`, else your login name. `--via "agent chat"` | Saves the user's exact words to `raw/chat/`. With `--via "cmd: <command>"`, saves a command's output to `raw/cmd/` with the command and the time, so a live fact has a dated, hashed source |
| `import` | `wiki`, `--apply`, `--skip-blocked`, `--domain D`, `--owner`, `--classification` | dry run. `--owner`: your git `user.name`, else your login name | Moves a Karpathy-style LLM wiki into this KB. Pass the folder that holds the pages and `raw/`. `--domain` puts every page in one domain. See [Move an earlier wiki in](../guides/organize-your-kb.md#move-an-earlier-wiki-in) |
| `mode` | `git\|local`, `--force` | prints the mode | Switches the mode in `keel.yaml` and runs `keel upgrade`. To git: checks that git knows your name, makes the repository and a first commit if needed, lists what local mode left uncommitted, and reports lint errors from fields git mode needs. To local: stops if commits are not pushed or a proposal branch is not pushed, unless `--force`, then switches back to `main`. See [Switch between local and git](../guides/switch-mode.md) |
| `sync` | `--continue`, `--abort` | | Git mode only. Fetches `origin` and merges the team branch (`origin/HEAD`, else `origin/main` or `origin/master`) into your branch. If your pushed branch is merged, or its remote copy is deleted and you made no commits after the push, it switches to the team branch first. Rebuilds generated files in a conflict, and stops on a conflict in any other file. Exit 1 on a conflict. `--continue` refuses while a file still has conflict markers outside code blocks, or while a binary or deleted file has no side picked. Stops when git cannot tell who you are, when tracked files in the KB folder have changes that are not committed, when a git rebase, cherry-pick, or revert is open, or when no remote is named `origin` |
| `propose` | `--branch B` (required), `--message M`, `--summary S` (repeatable) | `docs: update knowledge base` | Git mode only. Runs `index` and `lint`, then commits only `kb/`, `raw/`, `evals/`, and `registry.yaml` on a new branch, and prints the commit. Each `--summary` is one plain line in the commit body, such as "refund limit changed from 200 to 300 USD, source: memo X". `gh pr create --fill` uses it as the pull request text. Stops before it makes the branch when git cannot tell who you are (no `user.name` or `user.email`) or when nothing changed. If the commit fails, it goes back to your branch and deletes the new one, and your changes stay |
| `new` | `type`, `--domain D`, `--slug S` (required) | | Makes `<id>.md` from `templates/<type>.md` (yours, else keel's), with id `<domain>-<slug>`. Without `--domain`, it exits 1 and names the domains: `domains` in `keel.yaml`, else the folders in `kb/docs/` |
| `eval` | `-k K`, `--min R` | `-k 5`, `--min 0.8` | recall@k and MRR on `evals/golden.jsonl`. Exit 1 below `--min`. A bad line stops the run with its line number. A miss names each id in `expect_ids` that no doc has |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Error, lint errors, eval below `--min`, `upgrade --check` or `workspace --check` found changes, a `sync` conflict, or `source --tool` with no card |
| 2 | Wrong arguments (argparse), or `metric` matched more than one metric |

## Search scoring

| Field | Points per match |
|---|---|
| title | 5 |
| aliases | 4 |
| summary | 3 |
| id | 3 |
| body | 1, at most 5 |

Each term's points are multiplied by its IDF, scaled so a term in 1 doc counts 1 and a term in every doc counts almost 0. Coverage bonus: `4 * groups * (covered IDF / total IDF)^2`. With a fresh `.index/search.sqlite`, only the top 200 docs by FTS5 BM25 are scored. A group is one query term, or one matched glossary row with its aliases. `deprecated` and `superseded` docs score 0.3 times. Ties break on the doc id, so the order is the same on every run.
