# How to add a language

```mermaid
flowchart LR
  L[New language] --> Y[keel.yaml languages]
  L --> S[STOPWORDS_BY_LANG in keel/cli.py]
  L --> G[glossary.md aliases]
  L --> A[aliases in docs]
  L --> T[Skill trigger phrases]
  L --> E[evals/golden.jsonl questions]
```

The example adds French (`fr`).

1. Add the code to `keel.yaml`: `languages: [en, es, fr]`.
2. If `fr` is not in `STOPWORDS_BY_LANG` in `keel/cli.py`, add a line with common question words: `"fr": "le la les un une de des du et ou en avec pour que qui quoi comment quand est"`.
3. Add French words to the `Aliases` column of `kb/glossary.md`, for example `remboursement` on the `Refund` row.
4. Add French aliases to the `aliases` field of the docs people ask about most.
5. Add French trigger examples to the `description` of each skill in `.claude/skills/*/SKILL.md`, for example `"ajoute ça à la KB"`.
6. Add 2 or 3 French questions to `evals/golden.jsonl`.
7. Run `bin/keel index && bin/keel lint && bin/keel eval`. Expected: recall stays at or above 80%.

Agents answer in the language the user writes in. You do not need translated docs.
