# Benchmark

Two questions, measured on keel 1.1.0:

1. Does an agent answer better with keel than with plain markdown and an index page?
2. Does keel search rank better than BM25 on public datasets that the keel authors did not write?

## Results in short

- Answers: with keel, the agent needs ~41% fewer steps on a 1,000-page KB and ~50% fewer on a 100,000-row table. It is at least as accurate in every setup, and cites a source for every answer.
- Search: keel ranks above plain BM25 on 6 of 8 public datasets, with p below 0.05 on 4 of them (MIRACL en, es, ja, zh). On Chinese: 0.528 against 0.368 nDCG@10. No dataset is significantly below BM25.

## Answers: keel against an index-only agent

Both setups get the same KB: the Acme Bikes demo, plus 1,000 Kubernetes pages as distractors, or the orders table grown to 100,000 rows. Both use the same agent and model, `claude-haiku-5-5` through Claude Code, and the same judge, `claude-sonnet-5-5`.

| Setup | What the agent has |
|---|---|
| keel | The KB as `keel init` makes it: `AGENTS.md`, skills, the guard, and the `keel` CLI |
| index-only | The same markdown and raw files, `kb/index.md`, and a short `CLAUDE.md`: read the index, open pages, answer with sources. Its shell can run any command, `duckdb` included |

| KB | Setup | Correct | Cited | Steps (sum) | Tokens (sum) |
|---|---|---|---|---|---|
| Demo + 1,000 Kubernetes pages | keel | 52/52 | 52/52 | 228 | 6.64 M |
| | index-only | 51/52 | 52/52 | 388 | 6.78 M |
| Orders table, 100,000 rows, 2 runs | keel | 15/16 | 16/16 | 101 | 2.97 M |
| | index-only | 14/16 | 16/16 | 204 | 3.50 M |
| Demo only, 18 notes | keel | 52/52 | 52/52 | 203 | 5.74 M |
| | index-only | 52/52 | 52/52 | 332 | 5.54 M |

- Correct: the judge compares the reply with the expected answer, computed from the data for table questions. For a question with two fair readings, such as gross or net sales, either reading counts if the reply says which one it used.
- Cited: the reply links a doc that states each fact.
- Asked: the reply asks the user which meaning they intended. keel answers first and asks only when the readings give different numbers.
- The 52 questions in `bench/questions.jsonl` and `bench/questions_id.jsonl` cover exact, paraphrase, table, multi-hop, unanswerable, Indonesian, and ambiguous questions.
- Raw data: `bench/results/answers*.json`.

## Search: nDCG@10 against BM25

Retrieval only, no LLM. keel ranks with BM25F, see [ADR 0013](../adr/0013-bm25f-ranking-in-fts5.md).

| Dataset | Docs | Questions | keel [95% CI] | BM25 | p vs BM25 |
|---|---|---|---|---|---|
| BEIR SciFact | 5,183 | 300 | 0.660 [0.614, 0.705] | 0.652 | 0.52 |
| BEIR NFCorpus | 3,633 | 323 | 0.302 [0.268, 0.336] | 0.307 | 0.30 |
| Kubernetes docs + Stack Overflow | 999 | 255 | 0.265 [0.224, 0.306] | 0.284 | 0.17 |
| MIRACL en | 10,000 | 100 | 0.771 [0.724, 0.819] | 0.706 | 0.0006 |
| MIRACL es | 10,000 | 100 | 0.702 [0.643, 0.757] | 0.636 | 0.010 |
| MIRACL id | 10,000 | 100 | 0.795 [0.747, 0.842] | 0.765 | 0.085 |
| MIRACL ja | 10,000 | 100 | 0.791 [0.736, 0.842] | 0.701 | 0.0002 |
| MIRACL zh | 10,000 | 100 | 0.528 [0.459, 0.596] | 0.368 | 0.0002 |

- BM25 is rank_bm25 0.2.2 with the same CJK bigrams as keel.
- p is a paired randomization test, 5,000 swaps. The 95% CI is a bootstrap over questions, 2,000 resamples. Both are in `bench/stats.py`.
- MIRACL is the dev set, MTEB hard-negatives subset: 100 random questions, their gold docs, and random distractors up to 10,000 docs.
- Kubernetes: the English docs (CC BY 4.0) and real Stack Overflow question titles (CC BY-SA). Gold docs are the docs pages that the accepted answer links to.
- Raw data: `bench/results/<dataset>.json`.

## Speed

- At 10,000 docs, one search takes about 0.7 s, and `keel index` takes about 6 s.
- A search with 3 queries (`--also`) takes about 0.8 s, because the queries share one index.

## How to run

```sh
bench/setup.sh                                                    # needs uv
bench/.work/venv/bin/python -m bench.datasets.fetch beir:scifact miracl:ja k8s
bench/.work/venv/bin/python -m bench.beir beir:scifact miracl:ja k8s --systems keel,bm25
.venv/bin/python3 -m bench.answers --distractors 1000             # answers, large KB
.venv/bin/python3 -m bench.answers --orders 100000 --types table  # answers, large table
```

- Datasets download into `bench/.work` (gitignored), never into the repo.
- The answer eval calls the Claude Code CLI, so it needs a signed-in `claude`. It runs locally, not on GitHub Actions.
- To run the search benchmark on GitHub: `gh workflow run bench.yml`.
