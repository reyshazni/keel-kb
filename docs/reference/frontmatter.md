# Frontmatter reference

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
| `type` | enum | `sop`, `policy`, `guide`, `faq`, `reference`, `decision`, `source`, `data-dictionary` |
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
| `related`, `depends_on`, `part_of`, `next`, `uses` | all types | Graph relations. See [Graph relations reference](graph-relations.md) |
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
