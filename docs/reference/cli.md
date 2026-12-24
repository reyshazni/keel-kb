# CLI

```mermaid
flowchart LR
  subgraph Read
    r1[search] --> r2[get]
    r3[glossary]
    r4[graph]
    r5[source]
    r6[schema] --> r7[sql]
    r8[metric]
  end
  subgraph Write
    w1[capture] --> w3[new]
    w2[ingest] --> w3
    w4[import]
  end
  subgraph Check
    c1[index] --> c2[lint] --> c3[eval]
    c4[stale]
  end
  subgraph Folder
    f1[init] --> f2[upgrade]
    f3[workspace]
    f4[mode]
    f5[migrate]
  end
  subgraph Team
    t1[sync] --> t2[propose]
  end
```

Install with `uv tool install keel-kb`. `init`, `hook`, `doctor`, and `hints` run anywhere. Every other command works on the KB around the current folder: keel walks up to the nearest `keel.yaml`, or finds the one KB a folder below, as in a team folder.

| Global flag | Effect |
|---|---|
| `-C <folder>` | Runs as if keel started in this folder |
| `--version` | Prints the version |

Paths in output are relative to the folder of `keel.yaml`.

## Read

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `search` | `query...`, `--also Q` (repeatable), `-n N`, `--domain D`, `--all`, `--json` | `-n` from `search.results` (5) | Ranked docs with score, title, summary, and 2 snippets. Each snippet names its section, for `get --section`. Each `--also` is another query. keel merges the lists by reciprocal rank fusion. A hit below `search.weak_score` shows `[weak]`. `--all` includes docs with status `archived`. `--json` prints the hits as JSON. See [How it works](../concepts/how-it-works.md#answer) |
| `get` | `ref`, `--section HEADING`, `--lines A:B`, `--toc` | whole doc | Prints a doc by id or path, one section, or a line range, then its `sources`. The header shows a token estimate (characters / 4). `--toc` lists headings with line numbers and word counts. Headings in code blocks do not count. If several headings match `--section`, it prints the first and lists the others. A `--lines` range outside the doc is an error |
| `glossary` | `term...` | all rows | Glossary rows whose term or alias holds the term |
| `graph` | `neighbors\|path\|orphans\|export\|build\|view`, `ref`, `--to`, `--depth`, `--rel`, `--limit`, `--format mermaid\|dot\|json`, `--port N`, `--save` | `--depth 1`, `--limit 15`, `--format mermaid`, `--port 17072` | Graph traversal. `ref` is a doc id or a glossary term. `path` needs `--to`. `--limit` caps the nodes expanded per depth level. `view` serves a live page that draws the graph on `127.0.0.1`, on `--port` or the next free port, until Ctrl-C. `view --save` writes `.index/graph.html`, one offline file. See [Graph relations](doc-format.md#graph-relations) |
| `source` | `ref`, `--tool NAME` | list all | Lists pointer and connector cards, or prints one. `--tool` prints the connector card for a tool, or exits 1 and points to `kb-connect` |
| `schema` | `table` | all | Data-dictionary cards and DuckDB columns |
| `sql` | `query...`, `--limit N` | `--limit 200` | One read-only `select` or `with` statement over DuckDB tables. DuckDB has no access to files or URLs |
| `metric` | `ref...`, `--from YYYY-MM-DD`, `--to YYYY-MM-DD` | | `ref` is a metric id, or words that every match names in its id, title, or aliases. Other words, such as `store` in `store sales`, are read as values of a dimension. When the words fit more than one reading, keel lists each reading with its number and says whether they differ. Without a period, it prints the query. With a period, it runs it, then prints one row per value of each column in `dimensions`. `--to` is exclusive. Give both dates or neither, and `--from` must be before `--to`. If several metrics match, it needs a period, else it lists them and exits 2. A metric with an engine other than `keel-sql` only prints its query, with the dates filled in, to run in the system that holds the data. See [Metrics](doc-format.md#metrics) |

## Write

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `ingest` | `file`, `--domain D` (required), `--classification`, `--sheet`, `--table`, `--mask-warnings`, `--images link\|describe\|drop`, `--origin URL`, `--source-modified TIME` | `--classification internal`, `--images link` | Copies the original into `raw/` and adds a row to `raw/MANIFEST.csv`. A `.csv` or `.xlsx` file becomes a DuckDB table and a draft data-dictionary card. A new version of a table file reloads the table and points its card at the new file. Other files become an `inbox/` draft. `.md` and `.txt` copy as they are. Other formats need a converter: markitdown (`keel-kb[ingest]`), docling, or pdftotext for PDF. Error rules block. `--mask-warnings` masks warning matches (IPs, home paths, emails) in the draft. `--images link` saves images from PDF, Word, and PowerPoint next to the original, and the draft links to them (needs docling). `describe` also adds model-written descriptions, marked as unverified. `--origin` and `--source-modified` go into the manifest |
| `capture` | `--title T` (required), `--author A`, `--via V`, text on stdin | `--author`: git `user.name`, else the login name. `--via "agent chat"` | Saves the exact words to `raw/chat/`. With `--via "cmd: <command>"`, saves a command's output to `raw/cmd/` with the command and the time |
| `import` | `wiki`, `--apply`, `--skip-blocked`, `--domain D`, `--owner O`, `--classification` | dry run. `--owner`: git `user.name`, else the login name. `--classification internal` | Moves a Karpathy-style LLM wiki into this KB. Pass the folder that holds the pages and `raw/`. Without `--apply`, it only reports. `--skip-blocked` leaves out pages with secrets or personal data. `--domain` puts every page in one domain. See [Move an earlier wiki in](../guides/organize-your-kb.md#move-an-earlier-wiki-in) |
| `move` | `ref...`, `--domain D` (required) | | Moves docs or source cards to `kb/docs/<D>/` or `kb/sources/<D>/` and sets `domain:`. Ids stay, so `[[id]]` links still work. A relative Markdown link to or from a moved doc can break, and `keel lint` lists it. Rebuilds the indexes |
| `new` | `type`, `--domain D`, `--slug S` (required) | | Makes `<id>.md` from `templates/<type>.md` (yours, else keel's), with id `<domain>-<slug>`. Types: `note`, `metric`, `sop`, `policy`, `guide`, `faq`, `reference`, `decision`, `source`, `connector`. Without `--domain`, it exits 1 and lists the domains |

## Check

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `index` | none | | Writes `kb/index.md`, `kb/docs/*/INDEX.md`, `registry.yaml`, and `.index/` (search index, ids, graph), and loads the DuckDB tables. A domain with more than 200 docs gets `INDEX-1.md`, `INDEX-2.md`, and so on |
| `lint` | `--mask` (alias `--fix-pii`), `--warnings` | | Runs the checks in [Lint rules](doc-format.md#lint-rules). Prints each error and a warning count. `--warnings` lists each warning. Exit 1 on any error. `--mask` first masks matches of `mask` rules in `kb/` docs, never in `raw/` |
| `eval` | `-k K`, `--min R` | `-k 5`, `--min 0.8` | For keel developers, not needed to use a KB. Recall@k and MRR on `evals/golden.jsonl`, with zero LLM tokens. Exit 1 below `--min`. A bad line stops the run with its line number. A miss names each id in `expect_ids` that no doc has |
| `stale` | `--within DAYS` | `30` | Active docs whose `review_by` is within DAYS, or passed |

## Folder and team

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `init` | `folder`, `--mode git\|local`, `--publish pr\|push`, `--name N`, `--agents A,B`, `--demo` | `.`, `git`, all 3 agents | Makes a KB folder. In a terminal, it asks for the mode and agents you did not pass. `--agents` picks from `claude`, `codex`, `antigravity`. `--demo` copies the Acme Bikes demo. Keeps an existing `README.md`, `AGENTS.local.md`, or `kb/glossary.md` and prints each one it kept. In a terminal, it asks whether to keep your `README.md` and `AGENTS.local.md` or use keel's. Refuses a folder with `keel.yaml`, a folder inside another KB, and an empty `--agents`. A failed init writes nothing |
| `upgrade` | `--check` | | Rewrites the files keel manages and prints the diff. Deletes files for an agent no longer in `agents:`, and the CI workflow in `local` mode. Also runs `keel workspace` for a team folder that it set up. `--check` changes nothing, prints the backup line before the diff, and exits 1 if any file differs. See [Upgrade](../guides/upgrade.md) |
| `migrate` | none | | Rewrites a `keel.yaml` from keel 0.0.x: the `pii_*` keys become the `masking:` block, and the `languages` key goes. Moves `pii/` to `masking/`. Prints each change. Changes nothing on a current KB |
| `mode` | `git\|local`, `--force` | prints the mode | Switches `mode` in `keel.yaml` and runs `keel upgrade`. To git: checks that git knows your name, makes the repository and a first commit if needed, and reports lint errors for the fields git mode needs. To local: stops on commits or a proposal branch that are not pushed, unless `--force`, then switches back to `main`. See [Switch between local and git](../guides/start-your-own-kb.md#switch-mode) |
| `workspace` | `--check`, `--diff` | | Sets up the KB's parent folder as the place to start your agent. Clones the missing repositories in `repos:`, then writes `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`, and `.agents/` there. keel owns one block between `<!-- BEGIN:keel -->` and `<!-- END:keel -->` in `AGENTS.md` and `CLAUDE.md`. All other text stays as you wrote it. It saves `<name>.keel-backup-YYYYMMDD` when it first adds its block to a file that holds your text, and when it first changes a settings file that holds your entries. When it writes its block again it makes no backup, and an edit inside the block is lost. It merges `.claude/settings.json`, `.codex/hooks.json`, and `.agents/hooks.json` by entry, for each agent in `agents:`, and writes them again as formatted JSON. `.keel/workspace.json` records what keel added. A 1.4.0 team folder converts on the next run. A marker counts only alone on its line, in 0 to 3 columns, outside a code fence. If a code fence never closes, keel stops and changes nothing when it must add a block. Invalid JSON, or bytes that are not UTF-8, in the settings file of an agent in `agents:` stops the run before it writes any file. For a removed agent, keel prints a note, leaves the file, and goes on. If you remove an agent from `agents:`, keel takes out only its part. If `AGENTS.md` or `CLAUDE.md` is a link to a file outside the folder, keel writes its part through the link and prints a note. Two team folders that link to one outside file replace each other's block. When you remove an agent, keel leaves a linked outside file unchanged and prints a note. Refuses a parent folder set up for another KB, and a KB folder name with characters other than letters, digits, `.`, `_`, and `-`. `--check` lists each file as `new:`, `change:`, `change (backup would be made):`, or `removed:`, and exits 1 if any differ. `--diff` adds each diff, without the backup mark. See [Organize your KB](../guides/organize-your-kb.md) |
| `sync` | `--continue`, `--abort` | | Git mode only. Fetches `origin` and merges the team branch (`origin/HEAD`, else `origin/main` or `origin/master`). If your pushed branch is merged or deleted on the remote, and you made no commits after the push, it switches to the team branch first. Rebuilds generated files in a conflict. Stops with exit 1 on a conflict in any other file. `--continue` refuses while a file has conflict markers outside code blocks, or a binary or deleted file has no side picked. `--abort` undoes a sync that stopped. Refuses when git cannot tell who you are, when KB files have uncommitted changes, when a rebase, cherry-pick, or revert is open, or when no remote is named `origin` |
| `propose` | `--branch B` (with `publish: pr`), `--message M`, `--summary S` (repeatable) | `--message "docs: update knowledge base"` | Git mode only. Runs `index` and `lint`, then commits only `kb/`, `raw/`, `evals/`, and `registry.yaml`. With `publish: pr`, it commits on a new branch and prints the commit. Each `--summary` is one line in the commit body, which `gh pr create --fill` uses as the pull request text. With `publish: push`, it commits on the default branch, merges the team's changes as `sync` does, and pushes. A conflict stops it: resolve, `keel sync --continue`, then `propose` again. Stops when lint fails, when git has no `user.name` or `user.email`, or when nothing changed |

## Agent support

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `hook` | `pre-tool` | | The write guard for Claude Code, Codex, and Antigravity. It reads the tool call on stdin. It blocks writes to `raw/`, `data/`, `.index/`, generated files, files keel manages, `keel.yaml`, agent settings (`.claude/*.json`, `.codex/`, `.agents/*.json`, `.mcp.json`), and in the team folder the same agent settings, `.agents/*`, `.claude/skills/kb-*`, and `.keel/workspace.json`. An agent can edit the team folder's `AGENTS.md` and `CLAUDE.md`. If `keel.yaml` does not load, it blocks every write. Blocks with exit 2 and a reason, or for Antigravity with `{"decision": "deny"}` on stdout. Exit 1 on input it cannot read. `keel init` registers it |
| `doctor` | `--copy` | | Offline health report: install, KB, domains, uncommitted changes in git mode, managed files, each agent's write guard, the team folder, index, lint, eval, and git. Each check shows a fix. It also checks the workspace hook that names its own KB. It warns when keel's block in `AGENTS.md` or `CLAUDE.md` is missing or changed, and when `.claude/settings.json` sets `disableAllHooks`. With `codex` in `agents:`, it also warns about `AGENTS.override.md` and about an `AGENTS.md` over 32 KiB. Names, paths, and note content are left out. `--copy` also copies it to the clipboard. Exit 1 if a check fails |
| `hints` | `kind` | list kinds | Probe hints for connector cards: `postgres`, `bigquery`, `grafana`, `kubernetes`. `secrets` shows how to keep a secret in the keychain |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Error, lint errors, eval below `--min`, a `--check` that found changes, a `sync` conflict, `source --tool` with no card, a failed `doctor` check |
| 2 | Wrong arguments, `metric` matched several metrics without a period, or `hook` blocked a write |
