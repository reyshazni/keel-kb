# Doc format

```mermaid
flowchart LR
  D[Doc file] --> F[Frontmatter between --- lines]
  F --> R[Required fields]
  F --> G[Graph relations]
  F --> X[Type-specific fields]
  D --> B[Markdown body with optional id links]
```

The parser reads a YAML subset: `key: value`, `key: [a, b]`, and a `key:` line followed by `- item` lines.

## Required fields

In `mode: local`, only `id`, `title`, `summary`, `type`, and `status` are required, and `sources` can be empty. The table lists what `mode: git` requires.

| Field | Type | Rule |
|---|---|---|
| `id` | string | lowercase-kebab, unique, never changes. `keel new` makes it `<domain>-<slug>`. The file is named `<id>.md`, so `[[id]]` links also open in Obsidian |
| `title` | string | SOP titles start with a verb |
| `summary` | string | One specific line: who, what, when |
| `type` | enum | `note`, `metric`, `sop`, `policy`, `guide`, `faq`, `reference`, `decision`, `source`, `data-dictionary` |
| `domain` | string | Must be in `domains` in `keel.yaml` when that list is set |
| `owner` | string | A role or a name |
| `status` | enum | `draft`, `active`, `deprecated`, `superseded`, `archived` |
| `classification` | enum | `public`, `internal`, `confidential`. `restricted` is never allowed in the repo |
| `sources` | list | Relative paths inside the KB, such as `raw/...`, URLs (`http://`, `https://`, `gdrive:`, `sheet:`, `db:`), or a file in a git repository pinned to one commit: `repo:<remote>@<full commit sha>:<path>`, where the sha has 40 characters, or 64 in a SHA-256 repository, optionally with `#L10-L20`. A `repo:` source without the full commit fails lint. Absolute paths, `~`, and `../` paths fail lint and are never loaded. An active doc needs at least one, except a `source` card |
| `last_reviewed` | date | `YYYY-MM-DD` |
| `review_by` | date | `YYYY-MM-DD`. `keel new` sets it to today plus `review_months` |
| `aliases` | list | Synonyms in every configured language |

## Optional fields

| Field | Used by | Meaning |
|---|---|---|
| `related`, `depends_on`, `part_of`, `next`, `uses` | all types | Graph relations. See [Graph relations](#graph-relations) |
| `supersedes`, `superseded_by` | policy, decision | Replacement chain. `superseded` status needs `superseded_by` |
| `system`, `location`, `access`, `system_of_record`, `refresh` | `source` | Where the data lives and how to get it. No credentials |
| `table`, `sheet` | `data-dictionary` | DuckDB table name, and the Excel sheet if not the first |
| `unit`, `engine` | `metric` | See [Metrics](#metrics) |

## Lint rules

| Check | Level |
|---|---|
| Missing required field | error |
| Bad id format, duplicate id | error |
| Unknown type, status, classification, or domain | error |
| Classification above `max_classification` in `keel.yaml`, or `restricted` | error |
| `last_reviewed` or `review_by` not in `YYYY-MM-DD` form | error |
| Active doc with no `sources` (a `source` card is exempt) | error |
| `superseded` without a known `superseded_by` | error |
| Metric with no `unit`, an unknown `engine`, no `## Query` code block, or a `keel-sql` query without `{start}` and `{end}` | error |
| Connector card with a part missing, see [Connector cards](#connector-cards) | error |
| File in `raw/MANIFEST.csv` that is missing, or whose sha256 changed | error |
| Source path does not exist, is absolute, or leaves the KB. `repo:` source without a full commit | error |
| Footnote with no definition, or one that cites a path not in `sources` | error |
| Broken `.md` link, unknown `[[id]]`, unknown relation id | error |
| `TODO` in an active doc | error |
| PII rule with action `block`, or a `mask` rule left unmasked | error |
| `review_by` passed on an active doc | warning |
| More than 1,500 words | warning |
| PII rule with action `warn` | warning |
| Active doc with 2 or more sources and no footnotes | warning |
| Active doc with an open `contradicts` | warning |
| File name is not `<id>.md` (the glossary is exempt) | warning |
| Code block in an active `sop` that is not copied from a raw source | warning |
| File in `raw/MANIFEST.csv` that no doc cites | warning |
| File in `raw/` that is not in `raw/MANIFEST.csv` | warning |
| File listed twice in `raw/MANIFEST.csv`, or a repeated header row | warning |
| Generated index over 25 KB | warning |

## Footnotes: which source backs which claim

When a doc has more than one source, mark each claim with a footnote whose definition is one of its `sources`:

```markdown
Refunds above 200 USD need the store manager.[^policy] The limit rose in 2026.[^chat]

[^policy]: raw/company/acme-handbook.md
[^chat]: raw/chat/2026-11-02-refund-limit.md
```

Lint checks that every footnote has a definition and that every definition is in `sources`.

## Graph relations

```mermaid
flowchart LR
  R[sales-handle-a-return] -->|next| P[sales-process-a-refund]
  P -->|part_of| R
  P -->|depends_on| L[finance-approval-limits]
  P -->|uses| O[data-orders]
  P -->|mentions| T((term: Refund))
```

| Relation | Set in | Meaning |
|---|---|---|
| `part_of` | frontmatter | This note is a step of the target process |
| `depends_on` | frontmatter | Do or know the target first |
| `next` | frontmatter | The target is the following step |
| `uses` | frontmatter | This note uses the target pointer card or table |
| `related` | frontmatter | Related, no order |
| `supersedes`, `superseded_by` | frontmatter | Replacement chain |
| `contradicts` | frontmatter | Two docs disagree and nobody decided yet. Lint warns until the owner resolves it with `superseded_by` or removes the edge |
| `links_to` | `[[id]]` in the body | Inline link |
| `mentions` | glossary match in the body | The note mentions a glossary term |

```sh
keel graph neighbors sales-process-a-refund --depth 2
keel graph path sales-handle-a-return --to finance-approval-limits
keel graph orphans
keel graph export --format mermaid > graph.mmd
```

`path` prefers typed relations, and uses `mentions` only when no typed path exists. Lint fails on a relation to an unknown id.

## Metrics

A metric note fixes the meaning of a number people ask for, such as "sales". The agent runs it with `keel metric`, so every answer uses the same definition.

| Field or section | Rule |
|---|---|
| `unit` | Required. For example `USD` or `orders` |
| `engine` | Required. One of the values below |
| `uses` | The data-dictionary card or pointer card that holds the data |
| `dimensions` | Columns to split the result by, such as `[channel, category]`. `keel metric` prints one row per value. It works when the query is one `select ... from ...` without its own `group by` |
| `## Definition`, `## Includes and excludes` | What counts, and what does not |
| `## Query` | One code block. With `keel-sql`, it must filter on `{start}` and `{end}` |

| `engine` | Where the data lives | What `keel metric` does |
|---|---|---|
| `keel-sql` | A table loaded in the KB | Runs the query read-only for `--from` and `--to` |
| `semantic-layer` | dbt Semantic Layer, Looker, Cube, or similar | Prints the metric name and the pointer card. The agent runs it with its own tool |
| `sql-view` | A curated view in your database | Prints the SQL and the pointer card |
| `external` | Any other system | Prints the instructions and the pointer card |

````markdown
## Query
```sql
select sum(total_usd) as value
from orders
where order_date >= {start} and order_date < {end} and not refunded
```
````

Lint fails if `unit` or `engine` is missing, if the `## Query` block is missing, or if a `keel-sql` query does not use `{start}` and `{end}`.

## Connector cards

A connector card is a `source` card with a `tool`. It tells any agent what an external tool reaches, how to query it, and what never to do. Agents follow "no card, no query": before the first use of a connector, `keel source --tool <name>` must find its card, or the agent runs the `kb-connect` skill to write one.

| Part | Where | Example |
|---|---|---|
| `tool` | frontmatter | `mcp:postgres-analytics`, `cli:kubectl` |
| `scope` | frontmatter | `database shop, schema analytics only, read-only` |
| `credentials` | frontmatter | Where the secret lives, never its value |
| `writes` | frontmatter | `false` by default. Lint warns when it is `true` |
| `last_verified` | frontmatter | Lint warns after 90 days |
| `## What lives here` | body | Tables, dashboards, namespaces, and what each answers |
| `## How to query` | body | 2 or 3 real calls with short results, in code blocks |
| `## Rules` | body | Limits and what is off limits |

Lint fails if any part is missing, if `last_verified` is not a date, or if `## How to query` has no code block. The structure is the same for every tool, so keel-kb checks it without knowing the tool. `keel hints` prints probe hints for common tools (Postgres, BigQuery, Grafana, Kubernetes). Make a card with `keel new connector --domain <d> --slug <name>`. The demo has a fictional example: `kb/sources/sales/sales-analytics-db.md` in a folder made with `keel init --demo`.

The rules in a card guide the agent. The hard limit is the permission of the connector itself, so give it a read-only role.
