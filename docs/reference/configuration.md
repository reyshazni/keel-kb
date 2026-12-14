# Configuration

```mermaid
flowchart LR
  Y[keel.yaml] --> C[load_config in keel/cli.py]
  C --> P[Paths under kb_root]
  C --> S[Stopwords per language]
  C --> L[Lint: allowed domains]
  C --> I[PII packs from pii/]
  C --> N[review_by for new docs]
```

`bin/keel` reads `keel.yaml` at the repo root once, at start. The file uses the same YAML subset as frontmatter.

| Key | Type | Default | Effect |
|---|---|---|---|
| `name` | string | `Knowledge base` | Title of `kb/index.md` and the CLI help |
| `mode` | `git` or `local` | `git` | `git`: changes are diffs you approve and commit, and all frontmatter fields are required. `local`: the agent saves directly with no git, and only `id`, `title`, `summary`, `type`, `status` are required |
| `kb_root` | path | `.` | Folder that holds `kb/`, `raw/`, `evals/`, `inbox/`. Relative to the repo root |
| `languages` | list | `[en]` | Stopword lists to load. Built in: `en`, `es`, `id` |
| `domains` | list | any | Allowed `domain` values. Lint fails on others. Empty means any |
| `pii_packs` | list | `[default]` | Packs loaded from `pii/<name>.json` |
| `review_months` | int | 6 | Months from today for `review_by` in new docs and ingest cards |

## Example

```yaml
name: Acme Bikes KB
kb_root: examples/acme-kb
mode: git
languages: [en, es]
domains: [company, sales, operations, finance, hr, it]
pii_packs: [default]
review_months: 6
```

## PII pack format

```json
{
  "errors":   [["label", "python regex"]],
  "warnings": [["label", "python regex"]]
}
```

| Pack | Errors | Warnings |
|---|---|---|
| `default` | card number, IBAN, credential-looking string | phone with country code, email |
| `id` (Indonesia) | NIK (16 digits), NPWP | Indonesian phone number, passport-like number |
