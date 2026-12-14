# Configuration

```mermaid
flowchart LR
  Y[keel.yaml] --> C[Config.load in keel/kb.py]
  C --> P[Paths under the KB folder]
  C --> S[Stopwords per language]
  C --> L[Lint: allowed domains]
  C --> I[PII packs]
  C --> N[review_by for new docs]
```

`keel.yaml` marks a KB folder. keel finds it by walking up from the current folder, the way git finds `.git`, or you pass `keel -C <folder>`. keel reads it once, at start. The file uses the same YAML subset as frontmatter.

| Key | Type | Default | Effect |
|---|---|---|---|
| `name` | string | `Knowledge base` | Title of `kb/index.md` |
| `format` | int | `1` | KB format version. `keel init` sets it. Do not edit. keel refuses a newer format and tells you to upgrade keel |
| `mode` | `git` or `local` | `git` | `git`: changes are diffs you approve and commit, and all frontmatter fields are required. `local`: the agent saves directly with no git, and only `id`, `title`, `summary`, `type`, `status` are required |
| `kb_root` | path | `.` | Folder that holds `kb/`, `raw/`, `evals/`, `inbox/`, relative to `keel.yaml`. Leave it at `.` unless the KB sits in a subfolder |
| `languages` | list | `[en]` | Stopword lists to load. Built in: `en`, `es`, `id` |
| `domains` | list | any | Allowed `domain` values. Lint fails on others. Empty means any |
| `pii_packs` | list | `[default]` | Packs from `pii/<name>.json` next to `keel.yaml`, else the packs in keel |
| `max_classification` | `public`, `internal`, or `confidential` | `confidential` | Highest `classification` a doc may carry. Lint fails on a doc above it. Set `internal` for a KB that people outside the core team can read |
| `review_months` | int | 6 | Months from today for `review_by` in new docs and ingest cards |

## Example

```yaml
name: Acme Bikes KB
format: 1
mode: git
languages: [en, es]
domains: [company, sales, operations, finance, hr, it]
pii_packs: [default]
review_months: 6
```

## Your own templates and PII packs

A `templates/<type>.md` or `pii/<name>.json` next to `keel.yaml` overrides the one in keel with the same name. keel never changes these folders.

## PII pack format

```json
{
  "errors":   [["label", "python regex"]],
  "warnings": [["label", "python regex"]]
}
```

| Pack | Errors | Warnings |
|---|---|---|
| `default` | card number, IBAN, credential-looking string, cloud access key ID (AWS, Alibaba Cloud), private key, service account key, GitHub, GitLab, and Slack tokens | phone with country code, email, private IP address, home folder path (`/Users/<name>`, `/home/<name>`, `C:\Users\<name>`) |
| `id` (Indonesia) | NIK (16 digits), NPWP | Indonesian phone number, passport-like number |
