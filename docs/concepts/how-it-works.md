# How it works

keel-kb is a small CLI over a folder of markdown in git. It holds no LLM, no embeddings, and no API key. Your agent runs `keel`, reads the output, and picks the next step. You decide what is true.

```mermaid
flowchart LR
  IN[File, chat, old wiki] -->|masking gate| RAW[(raw/<br/>originals + sha256)]
  RAW -->|PDF, Word, text| DR[inbox/ draft]
  RAW -->|CSV, Excel| DB[(DuckDB table<br/>+ data card)]
  DR --> KB[(kb/ notes)]
  DB --> KB
  KB -->|lint, review, keel index| IDX[Search index, graph]
  Q[Question] --> S[keel search --also] --> G[keel get] --> A[Answer with citations]
  IDX --> S
  G --> M[keel graph, metric, sql, source] --> A
```

| Layer | Path | In git | Written by |
|---|---|---|---|
| Originals | `raw/` | Yes | `keel ingest`, `capture`, `import` |
| Notes | `kb/` | Yes | The agent, after your approval |
| Generated | `kb/index.md`, `INDEX.md`, `registry.yaml`, `.index/`, `data/` | Indexes yes, caches no | `keel index` |

## Ingest

1. Masking gate. `keel ingest`, `capture`, and `import` scan the input with the masking packs before they store it. Each rule blocks, masks, warns, or does nothing. By default, a secret or card number blocks the file, because `raw/` keeps the original. A blocked secret goes to the keychain.
2. Originals. keel copies the file into `raw/<domain>/` once and never edits it. `raw/MANIFEST.csv` records its sha256, origin, and time. A new version gets a new dated name. Lint fails when a hash changes.
3. Tables. A `.csv` or `.xlsx` file loads into DuckDB, an SQL engine inside `keel`, and gets a draft data-dictionary card. `data/kb.duckdb` is a cache outside git. `keel index` rebuilds it from `raw/`.
4. Documents. A PDF, Word, PowerPoint, or HTML file becomes a markdown draft in `inbox/`, through markitdown (`keel-kb[ingest]`), docling, or pdftotext.
5. Notes. The agent rewrites the draft as `kb/docs/<domain>/<id>.md`. In `git` mode, a note needs 11 fields, such as `owner`, `review_by`, and `sources`. A note with several sources marks each claim with a footnote to its file in `raw/`.
6. Lint. `keel lint` checks fields, links, relations, footnotes, raw hashes, and masked data, with zero LLM tokens.
7. Review. `mode` in `keel.yaml` decides how a change is saved.
    - `git`: the agent shows the diff and commits after you approve. With a remote, `keel propose` commits on a new branch for a pull request. CI runs `index`, `lint`, `eval`, `upgrade --check`, and `stale`.
    - `local`: the agent saves directly and says what changed. No history, no CI, and 5 required fields.
8. Index. `keel index` writes `kb/index.md`, an `INDEX.md` per domain, `registry.yaml`, the search index and graph in `.index/`, and the DuckDB tables.

A write guard hook stops the agent from editing `raw/`, `data/`, `.index/`, generated files, `keel.yaml`, and its own settings.

## Answer

1. Search. The agent runs `keel search "question" --also "other words" --also "more words"`. Each `--also` names the process, system, or rule in other words or another language ([ADR 0012](../adr/0012-agent-written-queries-over-one-index.md)).
    - SQLite FTS5 selects up to 1,000 candidates (`search.candidates`) in plain `bm25()` order.
    - keel ranks them by BM25F with a length normalization per field, as in Robertson and Zaragoza 2009, eq. 3.19 to 3.21 ([ADR 0013](../adr/0013-bm25f-ranking-in-fts5.md)). Each field divides its weighted term count by `(1 - b) + b * length / average length`. keel adds the fields, saturates with `k1`, and multiplies by the idf.
    - Weights: title 5, aliases 4, summary 3, id 3, body 1. Every `b` is 0.75, `k1` is 1.2. A long body does not weaken a title match.
    - A word matches as a word start, so "refund" finds "refunded". Latin accents do not count. Chinese and Japanese split into 2-character pieces. Glossary aliases join the query. There is no stemmer and no stopword list.
    - Reciprocal rank fusion merges the lists: rank r adds 1 / (60 + r).
    - `deprecated` and `superseded` notes score 0.3 times. Ties break on the path, so every run gives the same order.
    - Without a current `.index/search.sqlite`, search builds the same index in memory.
2. Weak hits. A hit below `search.weak_score` (3) shows `[weak]`. A merged hit is weak only if it is weak in every list. Before "Not in the KB", the agent reads `kb/index.md` and tries `keel schema`.
3. Read. `keel get <id>` prints a note under 800 words whole. For a longer note, `--section` prints the section that the snippet names.
4. Graph. `keel graph neighbors` and `path` follow `part_of`, `depends_on`, `next`, `uses`, `related`, `[[id]]` links, and glossary terms.
5. Numbers. A metric note fixes the definition and the query. In the demo, November sales are 6,370 USD gross or 4,171 USD net. `keel metric sales --from 2026-11-01 --to 2026-12-01` runs the query in DuckDB, then prints one row per value of each column in `dimensions`. With no fitting metric, the agent runs `keel schema`, then one read-only `keel sql` statement. DuckDB has no access to files or URLs.
6. Other systems. `keel source` shows pointer cards for data that lives elsewhere, and connector cards for MCP servers and CLIs. No card, no query. See [Connector cards](../reference/doc-format.md#connector-cards).
7. Cite. Every claim cites a note id linked to its path. A number names its metric and period. The note's `sources` lead to the original in `raw/`.

## How keel steers the agent

keel does not run its own agent. It adds four layers to the agent you already use:

| Layer | What it is | Example |
|---|---|---|
| Instructions | `AGENTS.md` and the `kb-*` skills that `keel upgrade` writes | The answer protocol: search, read, check the readings, cite |
| Enforcement | A hook the agent cannot skip, and an allowlist of keel commands | The write guard blocks edits to `raw/`, `keel.yaml`, and the agent's own settings |
| Tools | The keel commands | `search`, `get`, `graph`, `metric`, `sql`, `source` |
| Steering output | Hints in the tool output, at the moment the agent decides | A weak search says to read `kb/index.md` first. `keel metric` lists each reading of a question and says whether they differ |

Models often skip a rule that lives only in their instructions, so each important rule appears twice: in `AGENTS.md`, and in the output of the tool where it applies. See [ADR 0014](../adr/0014-ambiguous-questions.md).

## Compared with other tools

| Tool | Storage | How it answers | Who writes | License |
|---|---|---|---|---|
| keel-kb | Markdown in git, originals kept | Your agent: BM25F, graph, SQL | Agent proposes, you approve | MIT |
| [OpenKB](https://github.com/VectifyAI/OpenKB) | Originals, LLM-written wiki | The LLM navigates the wiki | The LLM | Apache-2.0 |
| [Karpathy LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) | Originals, LLM-written wiki | The LLM reads an index | The LLM | A pattern |
| [Basic Memory](https://github.com/basicmachines-co/basic-memory) | Markdown, SQLite index | Full text plus vectors | MCP tools | AGPL-3.0 |
| [qmd](https://github.com/tobi/qmd) | Markdown, SQLite index | BM25, embeddings, reranker | You | MIT |
| [GraphRAG](https://github.com/microsoft/graphrag) | LLM-built graph | Community summaries | Batch pipeline | MIT |
| [Obsidian](https://obsidian.md/license), [Logseq](https://github.com/logseq/logseq) | Markdown | App search | You | Proprietary, AGPL-3.0 |

Rows were checked against each project's page on 2026-12-14. Obsidian and Logseq open a keel-kb folder as it is.

## Trade-offs

| Limit | Effect | Pick instead |
|---|---|---|
| No embeddings | Misses some questions worded unlike the note ([benchmark](benchmark.md)) | qmd |
| No web UI | You work through an agent or a terminal | Obsidian, Logseq |
| One KB per audience | Git has no per-file read permission | Onyx, RAGFlow |
| macOS and Linux only | No Windows support yet | |
| Slows past about 10,000 notes | See [Scale](benchmark.md#scale) | Onyx, RAGFlow |
| Regex masking | Finds common formats only. Read every change | |
| An agent per answer | More steps and tokens than one retrieve-then-generate call | An app with its own LLM |

The core is a Python package with one dependency, DuckDB. There is no server and no account. If keel-kb goes away, your notes stay plain markdown in git.
