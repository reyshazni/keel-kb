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

| Field | Type | Rule |
|---|---|---|
| `id` | string | lowercase-kebab, unique, never changes. `bin/keel new` makes it `<domain>-<slug>` |
| `title` | string | SOP titles start with a verb |
| `summary` | string | One specific line: who, what, when |
| `type` | enum | `note`, `sop`, `policy`, `guide`, `faq`, `reference`, `decision`, `source`, `data-dictionary` |
| `domain` | string | Must be in `domains` in `keel.yaml` when that list is set |
| `owner` | string | A role or a name |
| `status` | enum | `draft`, `active`, `deprecated`, `superseded`, `archived` |
| `classification` | enum | `public`, `internal`, `confidential`. `restricted` is never allowed in the repo |
| `sources` | list | Paths in `raw/` or URLs (`https://`, `gdrive:`, `sheet:`, `db:`). An active doc needs at least one, except a `source` card |
| `last_reviewed` | date | `YYYY-MM-DD` |
| `review_by` | date | `YYYY-MM-DD`. `bin/keel new` sets it to today plus `review_months` |
| `aliases` | list | Synonyms in every configured language |

## Optional fields

| Field | Used by | Meaning |
|---|---|---|
| `related`, `depends_on`, `part_of`, `next`, `uses` | all types | Graph relations. See [Graph relations](#graph-relations) |
| `supersedes`, `superseded_by` | policy, decision | Replacement chain. `superseded` status needs `superseded_by` |
| `system`, `location`, `access`, `system_of_record`, `refresh` | `source` | Where the data lives and how to get it. No credentials |
| `table`, `sheet` | `data-dictionary` | DuckDB table name, and the Excel sheet if not the first |

## Lint rules

| Check | Level |
|---|---|
| Missing required field | error |
| Bad id format, duplicate id | error |
| Unknown type, status, classification, or domain | error |
| Source path does not exist | error |
| Broken `.md` link, unknown `[[id]]`, unknown relation id | error |
| `TODO` in an active doc | error |
| PII pack error pattern | error |
| `review_by` passed on an active doc | warning |
| More than 1,500 words | warning |
| PII pack warning pattern | warning |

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
| `links_to` | `[[id]]` in the body | Inline link |
| `mentions` | glossary match in the body | The note mentions a glossary term |

```sh
bin/keel graph neighbors sales-process-a-refund --depth 2
bin/keel graph path sales-handle-a-return --to finance-approval-limits
bin/keel graph orphans
bin/keel graph export --format mermaid > graph.mmd
```

`path` prefers typed relations, and uses `mentions` only when no typed path exists. Lint fails on a relation to an unknown id.
