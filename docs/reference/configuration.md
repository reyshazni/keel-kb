# Configuration

`keel.yaml` marks a KB folder. keel finds it by walking up from the current folder, the way git finds `.git`, or as the one KB a folder below. `keel -C <folder>` sets the start folder. keel reads the file once, at start. It uses the same YAML subset as frontmatter, plus one level of nesting for the `masking:` and `search:` blocks. keel refuses a value it cannot use and names its key.

## Keys

| Key | Type | Default | Effect |
|---|---|---|---|
| `name` | string | `Knowledge base` | Title of `kb/index.md` |
| `apiVersion` | `keel/v1` | `keel/v1` | Layout of `keel.yaml` and the KB. `keel init` sets it. Do not edit. keel refuses a newer one and tells you to upgrade keel |
| `mode` | `git` or `local` | `git` | `git`: changes are diffs you approve and commit, and 11 frontmatter fields are required. `local`: the agent saves directly, with no git, and 5 fields are required. Change it with `keel mode`, see [Switch between local and git](../guides/start-your-own-kb.md#switch-mode) |
| `publish` | `pr` or `push` | `pr` | Git mode: how `keel propose` sends a change you approved. `pr`: a new branch for a pull or merge request. `push`: commit on the default branch, merge the team's changes, and push. Use `pr` when the default branch is protected |
| `agents` | list of `claude`, `codex`, `antigravity` | all 3 | Agents keel writes instructions, skills, and a write guard for. See [Choose your agents](../guides/agents.md) |
| `repos` | list of git URLs | `[]` | The team's code repositories. `keel workspace` clones each one next to the KB |
| `kb_root` | path | `.` | Folder that holds `kb/`, `raw/`, `evals/`, and `inbox/`, relative to `keel.yaml` |
| `domains` | list | `[]` (any) | Allowed `domain` values. Lint fails on others, and `keel ingest` and `keel import --domain` refuse them |
| `max_classification` | `public`, `internal`, or `confidential` | `confidential` | Highest `classification` a doc can carry. Lint fails on a doc above it |
| `review_months` | whole number, 1 or more | `6` | Months from today for `review_by` in new docs and data cards |

## Masking keys

| Key | Type | Default | Effect |
|---|---|---|---|
| `masking.packs` | list | `[secrets, payment]` | Packs to load. `[]` turns the checks off. See [Masking packs](#masking-packs) |
| `masking.errors` | `block`, `mask`, `warn`, `off` | `block` | What an error rule (secrets, card numbers) does on a match |
| `masking.warnings` | `block`, `mask`, `warn`, `off` | `warn` | What a warning rule (emails, IPs, home paths) does on a match |
| `masking.style` | `label`, `stars`, `keep-ends`, `redact` | `label` | How a masked value looks |
| `masking.keep` | whole number, 0 or more | `3` | Characters `keep-ends` leaves at each end |
| `masking.allow` | list of `path` or `path#rule` | `[]` | Accepts a false positive in one file, for one rule or all rules. Paths are relative to `keel.yaml`. `keel ingest`, `capture`, `import`, and `lint` read it. Never put the matched value here |

## Search keys

Change a search key only when search misses notes you know exist. [How it works](../concepts/how-it-works.md#answer) explains the ranking, and [ADR 0013](../adr/0013-bm25f-ranking-in-fts5.md) gives the reasons for the defaults.

| Key | Type | Default | Effect |
|---|---|---|---|
| `search.results` | whole number, 1 or more | `5` | Hits `keel search` shows when `-n` is not given |
| `search.weak_score` | number, 0 or more | `3` | A hit below this BM25F score shows `[weak]`. The default is the lowest whole number above the best score of every unanswerable demo question |
| `search.rrf_k` | whole number, 1 or more | `60` | Merges `--also` lists: a hit at rank r adds 1 / (`rrf_k` + r). A lower value gives the top hits of each list more weight |
| `search.title_weight` | number, 0 or more | `5` | A title match counts as this many body matches |
| `search.alias_weight` | number, 0 or more | `4` | Same, for `aliases` |
| `search.summary_weight` | number, 0 or more | `3` | Same, for the summary |
| `search.id_weight` | number, 0 or more | `3` | Same, for the id |
| `search.title_b`, `search.alias_b`, `search.summary_b`, `search.id_b`, `search.body_b` | number, 0 or more. Use 0 to 1 | `0.75` | Length normalization of each field, against that field's average length. 0 ignores length. 1 divides by it fully |
| `search.k1` | number, 0 or more | `1.2` | Term saturation: how fast more matches of one word stop adding score |
| `search.candidates` | whole number, 1 or more | `1000` | Docs that FTS5 `bm25()` hands to BM25F per search |
| `search.inactive_factor` | number, 0 or more | `0.3` | Score multiplier for `deprecated` and `superseded` docs |

## Example

```yaml
apiVersion: keel/v1
name: Acme Bikes KB
mode: git
domains: [company, sales, operations, finance, hr, it]
review_months: 6
masking:
  packs: [secrets, payment, contact]
search:
  results: 5
```

## Keys from keel 0.0.x

keel still reads the old `pii_*` keys when the `masking:` block does not set the same value, and `keel lint` warns. Run `keel migrate` once. It rewrites them as the `masking:` block, removes the `languages` key, and moves `pii/` to `masking/`.

| Old key | New key |
|---|---|
| `pii_packs` | `masking.packs` |
| `pii_errors` | `masking.errors` |
| `pii_warnings` | `masking.warnings` |
| `pii_mask` | `masking.style` |
| `pii_mask_keep` | `masking.keep` |
| `pii_allow` | `masking.allow` |
| `languages` | none. The agent writes `--also` queries in other languages |

Old pack names still work: `default` means `secrets` and `payment`, and `id` means `indonesia`.

## Your own templates and masking packs

A `templates/<type>.md` or `masking/<name>.json` next to `keel.yaml` overrides the file in keel with the same name. keel never changes these folders.

## Masking actions

| Action | On capture | On ingest | In lint |
|---|---|---|---|
| `block` | Refuses the text | Refuses the file | Error |
| `mask` | Saves the text masked | Masks the draft. An error rule blocks instead, because `raw/` keeps the original. A table cannot be masked, so it warns | Error until `keel lint --mask` masks the doc |
| `warn` | Saves, with a warning | Stores, with a warning | Warning |
| `off` | Nothing | Nothing | Nothing |

Masking never changes a file in `raw/`. How each `masking.style` shows the card number `4111 1111 1111 1111`:

| Style | Result |
|---|---|
| `label` | `[masked card number]` |
| `stars` | `*******************` |
| `keep-ends` with `keep: 3` | `411*************111` |
| `redact` | `[REDACTED]` |

## Masking packs

```json
{
  "errors":   [["label", "python regex"], ["label", "python regex", "luhn"]],
  "warnings": [["label", "python regex", null, "mask"]],
  "secrets":  ["label"]
}
```

- Each rule is `[label, regex, check, action]`.
- `check` is `"luhn"` for card numbers, `"iban"` for the IBAN mod-97 checksum, or `null`.
- `action` is optional and overrides `masking.errors` or `masking.warnings` for that rule.
- `secrets` lists the labels that are credentials. A match tells the user to store the value in the keychain.

keel refuses a pack with invalid JSON, an invalid regex, an unknown check, or an unknown action, and names the file. Keep each regex linear, because a rule that backtracks slows every scan.

| Pack | Errors | Warnings | On by default |
|---|---|---|---|
| `secrets` | Credential-looking string, cloud access key ID, private key, service account key, access token, meeting passcode, meeting link passcode | | Yes |
| `payment` | Card number (Luhn check), IBAN (mod-97 check) | | Yes |
| `contact` | | Phone number with country code, email address | No |
| `infra` | | Private IP address, home folder path | No |
| `indonesia` | NIK (16 digits with a real province code and birth date), NPWP | Indonesian phone number, passport-like number | No |

Packs for other countries are your own files, see [Customize](../guides/customize.md#mask-more-kinds-of-data). `keel hints secrets` shows the keychain commands for macOS (`security`) and Linux (`secret-tool`).
