# 6. Benchmark method: rules before judges, offline first

Date: 2026-12-14. Status: accepted.

## Context
A comparison with other tools must be repeatable by anyone, and fair to tools that need an LLM.

## Decision
- Track A measures retrieval offline with hit@k, MRR, recall@5, and abstain rate. It needs no LLM and no API key.
- Track B measures answers with one pinned LLM for every tool. The headline metrics are answer accuracy and source links: answer accuracy, citation precision and recall, and supported citation (the gold answer is in a cited doc). All four are string rules with no LLM judge. Abstention comes next. Tokens and seconds are secondary. An LLM judge scores faithfulness only as a spot check, from another model family, with 20% checked by hand.
- Track C measures the cost to change one fact.
- Corpus, questions, runner, and results are committed in `bench/`.

## Consequences
- Track A results exist from the first release. Track B needs one LLM run before answer quality can be compared.
- The keel-kb authors wrote the first question set. That is a known bias until others add questions.
