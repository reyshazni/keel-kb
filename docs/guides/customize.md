# Customize

All settings live in `keel.yaml`. See [Configuration](../reference/configuration.md) for every key.

## Add a language

Notes and questions can be in any language. Search handles languages with spaces between words (English, Indonesian, Spanish) and languages without (Japanese, Chinese). Chinese and Japanese text is split into 2-character pieces automatically.

A question in one language can find a note in another in two ways:
- The agent searches with the note's language too. `AGENTS.md` tells it to add search terms in every language listed in `keel.yaml`.
- Glossary aliases map words across languages, for example `reembolso` to `refund`.

To add a language:

1. Add the code to `keel.yaml`: `languages: [en, es, fr]`.
2. If the language has no stopword list in `STOPWORDS_BY_LANG` in `keel/cli.py`, add one line of common question words.
3. Add words in the new language to the `Aliases` column of `kb/glossary.md`, and to the `aliases` of the notes people ask about most.
4. Add example trigger phrases to the `description` of each skill in `.claude/skills/`.
5. Add 2 or 3 questions in the new language to `evals/golden.jsonl`, then run `bin/keel eval`.

The agent answers in the language of the question. Notes do not need translations.

## Block more kinds of personal data

PII packs are lists of patterns in `pii/<name>.json`. A match in `errors` blocks import and fails lint. A match in `warnings` prints a warning.

1. Make `pii/uk.json`:
   ```json
   {
     "errors": [["UK National Insurance number", "\\b[A-CEGHJ-PR-TW-Z]{2}\\d{6}[A-D]\\b"]],
     "warnings": []
   }
   ```
2. Add it to `keel.yaml`: `pii_packs: [default, uk]`.
3. Run `python3 -m unittest discover -s tests` and `bin/keel lint`.

Patterns find common formats only. Read every change before you approve it.
