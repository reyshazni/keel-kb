# Doc format

A doc is a markdown file in `kb/` with frontmatter between `---` lines. The parser reads a YAML subset: `key: value`, `key: [a, b]`, and a `key:` line followed by `- item` lines.

## Required fields

`mode: git` requires all 11 fields. `mode: local` requires only `id`, `title`, `summary`, `type`, and `status`.

| Field | Type | Rule |
|---|---|---|
| `id` | string | Lowercase-kebab, unique, never changes. `keel new` makes it `<domain>-<slug>`. Name the file `<id>.md`, so `[[id]]` links also open in Obsidian |
| `title` | string | SOP titles start with a verb |
| `summary` | string | One specific line: who, what, when |
| `type` | enum | `note`, `metric`, `sop`, `policy`, `guide`, `faq`, `reference`, `decision`, `source`, `data-dictionary` |
| `domain` | string | Must be in `domains` in `keel.yaml` when that list is set |
| `owner` | string | A role or a name |
| `status` | enum | `draft`, `active`, `deprecated`, `superseded`, `archived` |
| `classification` | enum | `public`, `internal`, `confidential`, and not above `max_classification`. `restricted` is never allowed |
| `sources` | list | See [Sources](#sources). Can be `[]`, but an active doc needs one in `git` mode, except a `source` card |
| `last_reviewed` | date | `YYYY-MM-DD` |
| `review_by` | date | `YYYY-MM-DD`. `keel new` sets it to today plus `review_months` |

## Optional fields

| Field | Used by | Meaning |
|---|---|---|
| `aliases` | all types | Synonyms in every language the team uses. Search weighs them 4 times a body match |
| `related`, `depends_on`, `part_of`, `next`, `uses`, `contradicts` | all types | Graph relations. See [Graph relations](#graph-relations) |
| `supersedes`, `superseded_by` | all types | Replacement chain. `superseded` status needs `superseded_by` |
| `system`, `location`, `access`, `system_of_record`, `refresh` | `source` | Where the data lives and how to get it. No credentials |
| `tool`, `scope`, `credentials`, `writes`, `last_verified` | `source` | Makes it a connector card. See [Connector cards](#connector-cards) |
| `table`, `sheet` | `data-dictionary` | DuckDB table name, and the Excel sheet if not the first |
| `unit`, `engine`, `dimensions` | `metric` | See [Metrics](#metrics) |

## Sources

A `sources` entry is one of these:

- A relative path inside the KB, such as `raw/sales/memo.pdf`.
- A URL or external pointer: `http://`, `https://`, `gdrive:`, `sheet:`, or `db:`.
- A file in a git repository at one commit: `repo:<remote>@<sha>:<path>`, optionally with `#L10-L20`. The sha is the full 40 characters, or 64 in a SHA-256 repository.

Lint fails on an absolute path, a `~` path, a path that leaves the KB, a missing file, and a `repo:` entry without the full sha.

When a doc has more than one source, mark each claim with a footnote whose definition is one of its `sources`:

```markdown
Refunds above 200 USD need the store manager.[^policy] The limit rose in 2026.[^chat]

[^policy]: raw/company/acme-handbook.md
[^chat]: raw/chat/2026-11-02-refund-limit.md
```

## Lint rules

`keel lint` exits 1 on any error.

| Check | Level |
|---|---|
| Missing frontmatter, or a missing required field | error |
| Id not lowercase-kebab, or duplicate | error |
| Unknown type, status, classification, or domain | error |
| Classification above `max_classification`, or `restricted` | error |
| `last_reviewed` or `review_by` not a real `YYYY-MM-DD` date | error |
| Active doc with no `sources` in `git` mode (a `source` card is exempt) | error |
| Bad source, see [Sources](#sources) | error |
| `superseded` without a known `superseded_by` | error |
| Metric with no `unit`, an unknown `engine`, no `## Query` code block, or a `keel-sql` query without `{start}` and `{end}` | error |
| Connector card with a part missing, or a `last_verified` that is not a date | error |
| Broken `.md` link, unknown `[[id]]`, or relation to an unknown id | error |
| Footnote with no definition, or one that cites a path not in `sources` | error |
| Git conflict markers outside code blocks | error |
| `TODO` in an active doc | error |
| Masking rule with action `block`, or a `mask` rule left unmasked in `kb/` | error |
| File in `raw/MANIFEST.csv` that is missing or whose sha256 changed | error |
| Files in `raw/` but no `raw/MANIFEST.csv` | error |
| Masking rule with action `warn`. Lint also scans `raw/chat/` and `raw/cmd/`, where a `mask` rule only warns | warning |
| `review_by` passed on an active doc | warning |
| More than 1,500 words | warning |
| Active doc with 2 or more sources and no footnotes | warning |
| Active doc with a `contradicts` entry | warning |
| File name is not `<id>.md` (the glossary is exempt) | warning |
| Code block in an active `sop` that is not in any local source | warning |
| Connector card not verified for 90 days, or with `writes: true` | warning |
| File in `raw/MANIFEST.csv` that no doc cites | warning |
| File in `raw/` that is not in `raw/MANIFEST.csv` | warning |
| File listed twice in `raw/MANIFEST.csv`, or a repeated header row | warning |
| Generated index over 25 KB | warning |
| `keel.yaml` with keys from keel 0.0.x. Run `keel migrate` | warning |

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
| `part_of` | frontmatter | This doc is a step of the target process |
| `depends_on` | frontmatter | Do or know the target first |
| `next` | frontmatter | The target is the following step |
| `uses` | frontmatter | This doc uses the target pointer card or table |
| `related` | frontmatter | Related, no order |
| `supersedes`, `superseded_by` | frontmatter | Replacement chain |
| `contradicts` | frontmatter | The docs disagree and nobody decided yet. Lint warns until the owner sets `superseded_by` or removes the entry |
| `links_to` | `[[id]]` in the body | Inline link |
| `mentions` | glossary term in the body | The doc names a glossary term |

```sh
keel graph neighbors sales-process-a-refund --depth 2
keel graph path sales-handle-a-return --to finance-approval-limits
keel graph orphans
keel graph export --format mermaid > graph.mmd
```

`path` prefers typed relations, and uses `mentions` only when no typed path exists.

## Metrics

A metric note fixes the meaning of a number people ask for, such as "sales". `keel metric` runs it, so every answer uses the same definition.

| Field or section | Rule |
|---|---|
| `unit` | Required. For example `USD` or `orders` |
| `engine` | Required. One of the engines below |
| `uses` | The data-dictionary card or pointer card that holds the data |
| `dimensions` | Columns to split the result by, such as `[channel, category]`. `keel metric` prints one row per value. It works when the query is one `select ... from ...` with no `group by` of its own |
| `## Definition`, `## Includes and excludes` | What counts, and what does not |
| `## Query` | One code block. With `keel-sql`, it filters on `{start}` and `{end}` |

| `engine` | Where the data lives | What `keel metric` does |
|---|---|---|
| `keel-sql` | A table loaded in the KB | Runs the query read-only for `--from` and `--to` |
| `semantic-layer` | dbt Semantic Layer, Looker, Cube, or similar | Prints the query and the pointer cards in `uses`. The agent runs it with its own tool |
| `sql-view` | A curated view in your database | Same as `semantic-layer` |
| `external` | Any other system | Same as `semantic-layer` |

````markdown
## Query
```sql
select sum(total_usd) as value
from orders
where order_date >= {start} and order_date < {end} and not refunded
```
````

## Connector cards

A connector card is a `source` card with a `tool`. It tells any agent what an external tool reaches, how to query it, and what never to do. Before the first use of a connector, `keel source --tool <name>` must find its card, or the agent runs the `kb-connect` skill to write one.

| Part | Where | Rule |
|---|---|---|
| `tool` | frontmatter | Required. For example `mcp:postgres-analytics` or `cli:kubectl` |
| `scope` | frontmatter | Required. For example `database shop, schema analytics only, read-only` |
| `credentials` | frontmatter | Required. Where the secret lives, never its value |
| `last_verified` | frontmatter | Required. `YYYY-MM-DD`. Lint warns after 90 days |
| `writes` | frontmatter | `false` by default. Lint warns when it is `true` |
| `## What lives here` | body | Required. Tables, dashboards, or namespaces, and what each answers |
| `## How to query` | body | Required, with at least one code block: 2 or 3 real calls with short results |
| `## Rules` | body | Required. Limits and what is off limits |

Lint checks the structure, not the tool. `keel hints <kind>` prints probe hints for Postgres, BigQuery, Grafana, and Kubernetes. Make a card with `keel new connector --domain <d> --slug <name>`. The demo has a fictional example in `kb/sources/sales/sales-analytics-db.md`.

The rules in a card guide the agent. The hard limit is the connector's own permission, so give it a read-only role.
