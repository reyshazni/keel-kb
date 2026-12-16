# Customize

All configuration lives in `keel.yaml`. See [Configuration](../reference/configuration.md) for every key.

## Languages

Search works in any language with no configuration. It uses no stopwords or stemming, and splits Chinese and Japanese into 2-character pieces. For a team with several languages:

1. Add aliases in each language to `kb/glossary.md` and to the most asked notes.
2. Add trigger phrases to `AGENTS.local.md`, not to the `kb-*` skills.
3. Ask the agent 2 or 3 questions in each language to check that it finds the notes.

## Masking

```yaml
masking:
  packs: [secrets, payment]   # also contact, infra, indonesia. [] turns checks off
  errors: block               # block | mask | warn | off
  warnings: warn
  style: label                # label | stars | keep-ends | redact
  keep: 3                     # characters keep-ends shows at each end
  allow: []                   # false positives: path, or path#rule
```

Run `keel lint --mask` to mask docs that already hold such data. Read the diff, because patterns find common formats only.

## Mask more kinds of data

Add a pack file next to `keel.yaml`, for example `masking/uk.json`:

```json
{
  "errors": [["UK National Insurance number", "\\b[A-CEGHJ-PR-TW-Z]{2}\\d{6}[A-D]\\b"]],
  "warnings": []
}
```

Then add `uk` to `masking.packs` and run `keel lint`. A rule is `[label, regex, check, action]`. `check` is `luhn`, `iban`, or `null`. An action, such as `"mask"`, overrides the `errors` or `warnings` value for that rule.

## Search ranking

The `search:` block holds the BM25F ranking values. Change one only when search misses notes you know exist.

## Templates and agent rules

- To change a `keel new` template, copy it from [keel/templates](https://github.com/reyshazni/keel-kb/tree/main/keel/templates) into `templates/` next to `keel.yaml`.
- Write your agent rules in `AGENTS.local.md`.

`keel upgrade` never changes these files.
