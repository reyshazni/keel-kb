# Customize

All settings live in `keel.yaml`. See [Configuration](../reference/configuration.md) for every key.

## Add a language

Notes and questions can be in any language. Search handles languages with spaces between words (English, Indonesian, Spanish) and languages without (Japanese, Chinese). Chinese and Japanese text is split into 2-character pieces automatically.

A question in one language can find a note in another in two ways:
- The agent searches with the note's language too. `AGENTS.md` tells it to add search terms in every language listed in `keel.yaml`.
- Glossary aliases map words across languages, for example `reembolso` to `refund`.

To add a language:

1. Add the code to `keel.yaml`: `languages: [en, es, fr]`.
2. Built-in stopword lists: `en`, `es`, `id`. For another language, search still works. To add its list, open a pull request that adds one line to `STOPWORDS_BY_LANG` in `keel/text.py`.
3. Add words in the new language to the `Aliases` column of `kb/glossary.md`, and to the `aliases` of the notes people ask about most.
4. Add example phrases in the new language to `AGENTS.local.md`, for example: "Treat 'note ça' as a kb-add request." Do not edit the `kb-*` skills, because `keel upgrade` replaces them.
5. Add 2 or 3 questions in the new language to `evals/golden.jsonl`, then run `keel eval`.

The agent answers in the language of the question. Notes do not need translations.

## Mask more kinds of data

A masking pack is a list of patterns in `masking/<name>.json`, in a `masking/` folder next to `keel.yaml`. It can cover any kind of data: national IDs of another country, employee numbers, internal hostnames. A match in `errors` blocks import and fails lint. A match in `warnings` prints a warning.

1. Make `masking/uk.json`:
   ```json
   {
     "errors": [["UK National Insurance number", "\\b[A-CEGHJ-PR-TW-Z]{2}\\d{6}[A-D]\\b"]],
     "warnings": []
   }
   ```
2. Add it to the `masking:` block of `keel.yaml`: `packs: [secrets, payment, uk]`.
3. Run `keel lint`.

To mask one kind of data instead of blocking it, give that rule an action, for example `["employee ID", "EMP-\\d{6}", null, "mask"]`.

## Turn masking off, or mask instead of block

All of it is in the `masking:` block of `keel.yaml`:

```yaml
masking:
  packs: [secrets, payment]   # [] turns the checks off
  errors: block               # block | mask | warn | off   (secrets, card numbers)
  warnings: warn              # block | mask | warn | off   (IPs, emails, home paths)
  style: keep-ends            # label | stars | keep-ends | redact
  keep: 3                     # keep-ends: 4111 1111 1111 1111 becomes 411*************111
```

To mask docs that already hold such data, run `keel lint --mask`, then review the diff. See [Configuration](../reference/configuration.md#masking-actions) for what each action does.

Patterns find common formats only. Read every change before you approve it.

## Change doc templates

`keel new <type>` uses `templates/<type>.md`. To change one, copy it into a `templates/` folder next to `keel.yaml` and edit it there. keel uses your copy, and `keel upgrade` never changes it. The built-in templates are in [keel/templates](https://github.com/reyshazni/keel-kb/tree/main/keel/templates).

## Add rules for your agent

Write them in `AGENTS.local.md`. Claude Code reads it through `CLAUDE.md`, and `AGENTS.md` tells Codex, Antigravity, and other agents to read it. `keel upgrade` never changes it.
