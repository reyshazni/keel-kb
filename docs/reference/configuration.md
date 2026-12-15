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

`keel.yaml` marks a KB folder. keel finds it by walking up from the current folder, the way git finds `.git`, or as the one KB a folder below, as in a team folder. You can also pass `keel -C <folder>`. keel reads it once, at start. The file uses the same YAML subset as frontmatter.

| Key | Type | Default | Effect |
|---|---|---|---|
| `name` | string | `Knowledge base` | Title of `kb/index.md` |
| `format` | int | `1` | KB format version. `keel init` sets it. Do not edit. keel refuses a newer format and tells you to upgrade keel |
| `mode` | `git` or `local` | `git` | `git`: changes are diffs you approve and commit, and all frontmatter fields are required. `local`: the agent saves directly with no git, and only `id`, `title`, `summary`, `type`, `status` are required. Change it with `keel mode`, see [Switch between local and git](../guides/switch-mode.md) |
| `agents` | list of `claude`, `codex`, `antigravity` | all 3 | Agents keel writes instructions, skills, and a write guard for. `keel upgrade` writes only these. See [Choose your agents](../guides/agents.md) |
| `repos` | list of git URLs | `[]` | The team's code repositories. `keel workspace` clones each one next to the KB, in a folder named after the repository |
| `pii_allow` | list of `path` or `path#rule` | `[]` | Accepts a PII false positive in one file, for one rule or all rules. Paths are relative to `keel.yaml`. `keel ingest`, `keel capture`, `keel import`, and `keel lint` read it. Import and lint print the path to add. The matched value never goes here |
| `kb_root` | path | `.` | Folder that holds `kb/`, `raw/`, `evals/`, `inbox/`, relative to `keel.yaml`. Leave it at `.` unless the KB sits in a subfolder |
| `languages` | list | `[en]` | Stopword lists to load. Built in: `en`, `es`, `id` |
| `domains` | list | any | Allowed `domain` values. Lint fails on others, and `keel ingest` and `keel import --domain` refuse them. Empty means any |
| `pii_packs` | list | `[default]` | Packs from `pii/<name>.json` next to `keel.yaml`, else the packs in keel. `[]` turns PII checks off |
| `pii_errors` | `block`, `mask`, `warn`, `off` | `block` | What an error rule (secrets, card numbers) does on a match |
| `pii_warnings` | `block`, `mask`, `warn`, `off` | `warn` | What a warning rule (IPs, emails, home paths) does on a match |
| `pii_mask` | `label`, `stars`, `keep-ends`, `redact` | `label` | How a masked value looks |
| `pii_mask_keep` | whole number, 0 or more | 3 | Characters `keep-ends` leaves at each end |
| `max_classification` | `public`, `internal`, or `confidential` | `confidential` | Highest `classification` a doc can carry. Lint fails on a doc above it. Set `internal` for a KB that people outside the core team can read |
| `review_months` | whole number, 1 or more | 6 | Months from today for `review_by` in new docs and ingest cards |
| `search.results` | whole number, 1 or more | 5 | Hits `keel search` shows when `-n` is not given |
| `search.weak_score` | number, 0 or more | 6 | A hit below this score is marked `[weak]`, and the agent checks `kb/index.md` before it answers "Not in the KB" |
| `search.rrf_k` | whole number, 1 or more | 60 | Merges the lists of `--also` queries by reciprocal rank fusion: a hit at rank r in one list adds 1 / (k + r). A lower k gives the top hits of each list more weight |
| `search.candidates` | whole number, 1 or more | 200 | Docs the search index hands to the scorer per query |
| `search.title_weight` | number, 0 or more | 5 | Weight of a query word in the title |
| `search.alias_weight` | number, 0 or more | 4 | Weight of a query word in `aliases` |
| `search.summary_weight` | number, 0 or more | 3 | Weight of a query word in the summary |
| `search.id_weight` | number, 0 or more | 3 | Weight of a query word in the id |
| `search.body_hit_cap` | whole number, 1 or more | 5 | Body matches per query word that count, each with weight 1. The cap stops a long doc from winning by size |
| `search.coverage_weight` | number, 0 or more | 4 | Bonus for a doc that matches every part of the question |
| `search.inactive_factor` | number, 0 or more | 0.3 | Score multiplier for `deprecated` and `superseded` docs |

`search.<name>` is a key inside the `search:` block, indented under it:

```yaml
search:
  results: 5
  weak_score: 6
```

Change a `search` value only after `keel eval` shows that it helps your KB.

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

## PII actions and masking

Each rule does one of 4 things on a match:

| Action | On capture | On ingest of a file | In lint |
|---|---|---|---|
| `block` | Refuses the text | Refuses the file | Error |
| `mask` | Saves the text masked | Masks the draft. An error rule blocks instead, because the original in `raw/` keeps the secret | Error until `keel lint --fix-pii` masks the doc |
| `warn` | Saves, with a warning | Imports, with a warning | Warning |
| `off` | Nothing | Nothing | Nothing |

How each `pii_mask` style shows the card number `4111 1111 1111 1111`:

| `pii_mask` | Result |
|---|---|
| `label` | `[masked card number]` |
| `stars` | `*******************` |
| `keep-ends` with `pii_mask_keep: 3` | `411*************111` |
| `redact` | `[REDACTED]` |

Masking never changes a file in `raw/`.

## PII pack format

```json
{
  "errors":   [["label", "python regex"], ["label", "python regex", "luhn"]],
  "warnings": [["label", "python regex", null, "mask"]]
}
```

Each rule is `[label, regex, check, action]`. `check` is `"luhn"` for card numbers, `"iban"` for the IBAN mod-97 checksum, or `null`. `action` is optional and overrides `pii_errors` or `pii_warnings` for that one rule.

| Pack | Errors | Warnings | On by default |
|---|---|---|---|
| `default` | card number (known card prefixes), IBAN. Secrets: credential-looking string, cloud access key ID (AWS, Alibaba Cloud), private key, service account key, GitHub, GitLab, and Slack tokens, meeting passcodes in text and in Teams, Zoom, and Webex links | | Yes |
| `contact` | | phone with country code, email | No |
| `infra` | | private IP address, home folder path (`/Users/<name>`, `/home/<name>`) | No |
| `id` (Indonesia) | NIK (16 digits), NPWP | Indonesian phone number, passport-like number | No |

keel refuses a pack with invalid JSON, an invalid regex, or an unknown check, and names the file. Keep each regex linear: a rule that backtracks on long input slows every scan.

Turn packs on in `keel.yaml`, for example `pii_packs: [default, contact, id]`. When keel finds a secret, it tells you to store it in your keychain. `keel hints secrets` shows the commands for macOS (`security`) and Linux (`secret-tool`). Windows is not supported yet.
