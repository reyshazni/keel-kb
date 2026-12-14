# 2. Keyword search over embeddings

Date: 2026-12-14. Status: accepted.

## Context
Embedding search needs a model, an index to rebuild, and gives scores that are hard to explain. A small company KB has a small, stable vocabulary.

## Decision
`bin/keel search` uses weighted keyword matching with glossary alias expansion and stopwords per language. Ties break on the doc id, so results are the same on every run. `bin/keel eval` measures retrieval with no LLM tokens.

## Consequences
- Search is local, fast to set up, and deterministic.
- Paraphrased questions miss more often. The benchmark in [How we evaluate keel-kb against other tools](../explanation/benchmark.md) measured 75% hit@5 on paraphrases, against 88% for BM25 and both dense models.
- The interface of `search` stays fixed, so a hybrid engine such as qmd can replace the scoring later without changes to agents or skills.
