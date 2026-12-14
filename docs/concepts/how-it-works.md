# How it works

```mermaid
flowchart LR
  IN[Files and chat] -->|ingest, capture| RAW[(raw/<br/>originals, never edited)]
  RAW -->|agent writes, you approve| KB[(kb/<br/>notes in markdown)]
  RAW -->|CSV, Excel| DB[(data/kb.duckdb<br/>cache, not in git)]
  KB -->|bin/keel index| IDX[Indexes and graph]
  AG[Your agent] -->|search, get, graph| KB
  AG -->|sql| DB
```

## Three layers

| Layer | Path | In git | Who writes it |
|---|---|---|---|
| Originals | `raw/` | Yes | `bin/keel ingest` and `capture` only. A sha256 in `raw/MANIFEST.csv` proves nothing changed |
| Notes | `kb/` | Yes | Your agent proposes, you approve |
| Generated | `kb/index.md`, `INDEX.md` per folder, `registry.yaml`, `.index/`, `data/` | Indexes yes, caches no | `bin/keel index`. Never edited by hand |

## Agent-native

keel-kb holds no LLM. Your agent runs `bin/keel` in a loop: search, read one section, follow a link, query a table, then answer. Other tools, such as OpenKB, Onyx, or RAGFlow, hold the LLM inside the app and answer in one retrieve-then-generate step.

| | Agent-native (keel-kb) | App with its own LLM |
|---|---|---|
| API key in the KB | None | One per app |
| Steps per answer | Several, chosen by the agent | Usually one |
| Source of an answer | The note itself, cited by id | Retrieved chunks |
| Cost and speed per question | Higher, slower | Lower, faster |
| Users | Anyone with an agent | Anyone with a browser |

## Search

`bin/keel search` scores notes on matches in the title, aliases, summary, id, and body. The glossary adds synonyms in every configured language. Ripgrep narrows the files first. Ties break on the note id, so the ranking is the same on every run. There are no embeddings. See [the benchmark](benchmark.md) for what this costs on paraphrased questions.

## Tables and git

DuckDB is an SQL engine that runs inside `bin/keel`, with no server. It reads CSV and Excel directly.

- The CSV or Excel file is the source of truth. It lives in `raw/` and in git.
- A data-dictionary card in `kb/data-dictionary/` names the table and explains its columns. Search finds tables through it.
- `data/kb.duckdb` is a cache. It stays out of git because it is binary, changes on every rebuild, and repeats the CSV. `bin/keel index` rebuilds it.

## Graph

Notes link to each other in their frontmatter: `part_of`, `depends_on`, `next`, `uses`, `related`. Inline `[[id]]` links and glossary terms add more edges. `bin/keel graph` answers "what comes next" and "what does this depend on". See [Doc format](../reference/doc-format.md).

## Checks

| Check | Command | Runs in CI |
|---|---|---|
| Frontmatter, links, relations, raw hashes, personal data | `bin/keel lint` | Yes |
| Search finds the right notes for known questions | `bin/keel eval` | Yes |
| Notes due for review | `bin/keel stale` | Weekly |

All checks use zero LLM tokens.
