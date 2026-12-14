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
```

`bin/keel` runs the `keel` package (`python3 -P -m keel`) with the repo `.venv` when it exists. Paths in output are relative to `kb_root` in `keel.yaml`. Without `.venv`, every command works except `sql`, `schema` tables, and ingest of PDF, DOCX, PPTX, and Excel.

| Command | Arguments and flags | Default | What it does |
|---|---|---|---|
| `search` | `query...`, `-n N`, `--domain D`, `--all`, `--json` | `-n 5` | Ranked docs with title, summary, and 2 snippets. `--all` includes archived docs |
| `get` | `ref`, `--section HEADING`, `--lines A:B` | whole doc | Prints a doc by id or path, or one section, or a line range |
| `glossary` | `term...` | all rows | Glossary rows that match the term or an alias |
| `source` | `ref`, `--tool NAME` | list all | Lists pointer and connector cards, or prints one. `--tool` prints the connector card for a tool, or exits 1 with a pointer to `kb-connect` |
| `schema` | `table` | all | Data-dictionary cards and DuckDB columns |
| `metric` | `ref...`, `--from YYYY-MM-DD`, `--to YYYY-MM-DD` (exclusive) | | Shows a defined metric, or runs it for the period. If the word matches several metrics, lists them and exits 2 |
| `sql` | `query...`, `--limit N` | `--limit 200` | One read-only `select` or `with` statement over DuckDB tables |
| `graph` | `neighbors\|path\|orphans\|export\|build`, `ref`, `--to`, `--depth`, `--rel`, `--limit`, `--format mermaid\|dot\|json` | `--depth 1`, `--limit 15`, `--format mermaid` | Graph traversal. See [Doc format](doc-format.md#graph-relations) |
| `index` | none | | Writes `kb/index.md`, `kb/docs/*/INDEX.md`, `registry.yaml`, `.index/`, and loads DuckDB tables |
| `lint` | none | | Checks frontmatter, ids, domains, links, relations, raw sha256, PII. Exit 1 on any error |
| `stale` | `--within DAYS` | 30 | Active docs whose `review_by` is within DAYS |
| `ingest` | `file`, `--domain D` (required), `--classification`, `--sheet`, `--table` | `internal` | Copies the original into `raw/`, then makes an `inbox/` draft or a DuckDB table and a data-dictionary card |
| `capture` | `--title T` (required), `--author A`, text on stdin | `$USER` | Saves the user's exact words to `raw/chat/` |
| `new` | `type`, `--domain D`, `--slug S` | | Makes a doc from `templates/<type>.md` with id `<domain>-<slug>` |
| `eval` | `-k K`, `--min R` | `-k 5`, `--min 0.8` | recall@k and MRR on `evals/golden.jsonl`. Exit 1 below `--min` |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Error, lint errors, or eval below `--min` |
| 2 | Wrong arguments (argparse), or `metric` matched more than one metric |

## Search scoring

| Field | Points per match |
|---|---|
| title | 5 |
| aliases | 4 |
| summary | 3 |
| id | 3 |
| body | 1, at most 5 |

Coverage bonus: `4 * covered^2 / groups`. A group is one query term, or one matched glossary row with its aliases. `deprecated` and `superseded` docs score 0.3 times. Ties break on the doc id, so the order is the same on every run.
