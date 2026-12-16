# Benchmark

We compare an AI agent that uses keel with the same agent on plain markdown files and an index page. Same notes, same model, same questions.

## Results

- Every answer correct on a 1,000-page KB: 104 of 104 over two runs, against 100 of 104 without keel.
- Half the work: ~51% fewer agent steps per question.
- Cheaper: ~34% fewer tokens and ~8% lower cost per question.
- Numbers from a 100,000-row table: ~50% fewer steps, and 15 of 16 correct against 14 of 16.
- A source on every answer.
- Search in other languages: ~16% above BM25 across 5 languages, and ~43% above it on Chinese.

## Answers

| 1,000-page KB, 2 runs | keel | Plain markdown and an index |
|---|---|---|
| Correct | 104/104 | 100/104 |
| Cites a source | 104/104 | 103/104 |
| Steps per question, mean (SD) | 3.6 (0.9) | 7.3 (1.9) |
| Tokens per question, median | 80 k | 121 k |
| USD per question | 0.0037 | 0.0040 |

| 100,000-row table, 2 runs | keel | Plain markdown and an index |
|---|---|---|
| Correct | 15/16 | 14/16 |
| Steps per question, mean (SD) | 6.3 (1.6) | 12.8 (3.5) |

Paired by question, keel used 3.6 to 3.8 fewer steps, 25 k to 33 k fewer tokens, and $0.0003 less per question on the 1,000-page KB (p below 0.01 for each, in each run).

## Search

nDCG@10, the standard score for how well the top 10 results are ranked. Higher is better.

| Dataset | keel | BM25 | p |
|---|---|---|---|
| MIRACL English | 0.771 | 0.706 | 0.0006 |
| MIRACL Spanish | 0.702 | 0.636 | 0.010 |
| MIRACL Indonesian | 0.795 | 0.765 | 0.085 |
| MIRACL Japanese | 0.791 | 0.701 | 0.0002 |
| MIRACL Chinese | 0.528 | 0.368 | 0.0002 |
| BEIR SciFact | 0.660 | 0.652 | 0.52 |

## Method

- Agent: `claude-haiku-5-5` through Claude Code. Judge: `claude-sonnet-5-5`. 52 questions: exact, paraphrase, table, multi-hop, unanswerable, Indonesian, and ambiguous. The large KB is the Acme Bikes demo plus 1,000 Kubernetes pages as distractors.
- Correct means the judge matches the reply to the expected answer. Table answers are computed from the data.
- The baseline gets the same files, `kb/index.md`, a short `CLAUDE.md`, and an unrestricted shell with `duckdb`.
- Search: BM25 is rank_bm25 0.2.2 with the same CJK bigrams as keel. MIRACL is the dev set: 100 questions with their gold docs and random distractors, up to 10,000 docs. keel ranks with BM25F, see [ADR 0013](../adr/0013-bm25f-ranking-in-fts5.md).
- Statistics: p is a paired randomization test, 5,000 swaps. Confidence intervals are bootstrap, 2,000 resamples (`bench/stats.py`).
- Hardware: Apple M4 Pro, 48 GB.
- Raw data for every run and dataset: `bench/results/`.

## How to run

```sh
bench/setup.sh                                                    # needs uv
bench/.work/venv/bin/python -m bench.datasets.fetch beir:scifact miracl:ja
bench/.work/venv/bin/python -m bench.beir beir:scifact miracl:ja --systems keel,bm25
.venv/bin/python3 -m bench.answers --distractors 1000             # answers, large KB
.venv/bin/python3 -m bench.answers --orders 100000 --types table  # answers, large table
```

The answer eval calls the Claude Code CLI, so it needs a signed-in `claude`. To run the search benchmark on GitHub: `gh workflow run bench.yml`.
