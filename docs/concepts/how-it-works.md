# How it works

```mermaid
flowchart LR
  IN[Files and chat] -->|ingest, capture| RAW[(raw/<br/>originals, never edited)]
  RAW -->|agent writes, you approve| KB[(kb/<br/>notes in markdown)]
  RAW -->|CSV, Excel| DB[(data/kb.duckdb<br/>cache, not in git)]
  KB -->|keel index| IDX[Indexes and graph]
  AG[Your agent] -->|search, get, graph| KB
  AG -->|sql| DB
```

## Three layers

| Layer | Path | In git | Who writes it |
|---|---|---|---|
| Originals | `raw/` | Yes | `keel ingest`, `capture`, and `import` only. A sha256 in `raw/MANIFEST.csv` proves nothing changed |
| Notes | `kb/` | Yes | Your agent proposes, you approve |
| Generated | `kb/index.md`, `INDEX.md` per folder, `registry.yaml`, `.index/`, `data/` | Indexes yes, caches no | `keel index`. Never edited by hand |

## Two modes

| | `local` | `git` |
|---|---|---|
| Saving | The agent writes the file and reports the change | The agent shows a diff, you approve, it commits |
| History and undo | None built in. Use your own backups | Full history, review, and revert |
| Required note fields | 5 | 11, for ownership and review dates |
| Checks in CI | No | Yes |

Set it with `mode` in `keel.yaml`. Everything else works the same. To change it later, run `keel mode git` or `keel mode local`, see [Switch between local and git](../guides/switch-mode.md).

## Agent-native

keel-kb holds no LLM. Your agent runs `keel` in a loop: search, read one section, follow a link, query a table, then answer. Other tools, such as OpenKB, Onyx, or RAGFlow, hold the LLM inside the app and answer in one retrieve-then-generate step.

| | Agent-native (keel-kb) | App with its own LLM |
|---|---|---|
| API key in the KB | None | One per app |
| Steps per answer | Several, chosen by the agent | Usually one |
| Source of an answer | The note itself, cited by id | Retrieved chunks |
| Cost and speed per question | Higher, slower | Lower, faster |
| Users | Anyone with an agent | Anyone with a browser |

## Search

`keel search` ranks notes by BM25F over the title, aliases, summary, id, and body: a match in the title counts as 5 matches in the body, then BM25 saturates the count. Each field is corrected for its own length, so a long body does not weaken a match in the title. Each query word matches as a word start, so "refund" also finds "refunded". The glossary adds synonyms. Each term counts by how rare it is in the KB, so "refund" outweighs "the", and there are no stopword lists. `keel index` builds the index in `.index/search.sqlite` (SQLite FTS5). When a note is newer than the index, or a note was added, removed, or renamed after it, search builds the same index in memory instead, so the ranking does not change. Accents on Latin letters do not count, so `garantia` finds `garantía`. Ties break on the note path, so the ranking is the same on every run. Chinese and Japanese text, which has no spaces, is split into overlapping 2-character pieces, the usual approach for these scripts. There are no embeddings. See [the benchmark](benchmark.md) for what this costs on paraphrased questions.

## Tables and git

DuckDB is an SQL engine that runs inside `keel`, with no server. It reads CSV and Excel directly.

- The CSV or Excel file is the source of truth. It lives in `raw/` and in git.
- A data-dictionary card in `kb/data-dictionary/` names the table and explains its columns. Search finds tables through it.
- `data/kb.duckdb` is a cache. It stays out of git because it is binary, changes on every rebuild, and repeats the CSV. `keel index` rebuilds it.

## Metrics

The hard part of "how much were sales in November?" is the definition: gross or net, which date, which channels. In the demo the answer is 6,370 USD gross or 4,171 USD net. A metric note states the definition and the query once. `keel metric` runs it, or points to the system that holds the data, such as a dbt semantic layer or a database view.

Research points the same way: when the meaning of a metric is defined up front, LLM answers to business questions get much more accurate. See the [dbt Labs 2026 benchmark](https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026) (vendor-run, 11 questions) and [Rumiantsau and Fokeev 2026](https://arxiv.org/abs/2604.25149) (+17 to +23 points on 100 questions).

## External tools

keel-kb does not connect to other systems. Your agent does, with its own connectors: MCP servers or CLIs for databases, warehouses, dashboards, or clusters. keel-kb holds a connector card for each one: what it reaches, how to query it, and its rules. The agent reads the card before it uses the tool, and writes the card first if none exists. See [Connector cards](../reference/doc-format.md#connector-cards).

## Graph

Notes link to each other in their frontmatter: `part_of`, `depends_on`, `next`, `uses`, `related`. Inline `[[id]]` links and glossary terms add more edges. `keel graph` answers "what comes next" and "what does this depend on". See [Doc format](../reference/doc-format.md).

## Checks

| Check | Command | Runs in CI |
|---|---|---|
| Frontmatter, links, relations, raw hashes, personal data | `keel lint` | Yes |
| Search finds the right notes for known questions | `keel eval` | Yes |
| Notes due for review | `keel stale` | Weekly |

All checks use zero LLM tokens.
