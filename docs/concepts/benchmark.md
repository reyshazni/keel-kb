# Benchmark

Two questions, measured on keel 1.1.0:

1. Does an agent answer better with keel than with plain markdown and an index page?
2. Does keel search rank better than BM25 on public datasets that the keel authors did not write?

## Results in short

- Answers: on a 1,000-page KB, keel answered 104 of 104 questions over two runs, and index-only 100 of 104. Both are near the ceiling, so read this as parity or a small edge. With keel, the agent needs ~51% fewer steps, ~34% fewer tokens, and ~8% less money per question (p below 0.01). It is slower: 16.6 s against 9.9 s median per question.
- The table and demo-only rows were measured with the longer `AGENTS.md` of keel 1.1.1, which cost ~13% to ~26% more per question on text KBs.
- Search: level with BM25 on English BEIR, and below Lucene BM25 (Pyserini) by 0.005 to 0.023. Above rank_bm25 on the multilingual MIRACL subsets, with p below 0.05 on en, es, ja, and zh. The CJK gains come mostly from tokenization.

## Answers: keel against an index-only agent

Both setups get the same KB: the Acme Bikes demo, plus 1,000 Kubernetes pages as distractors, or the orders table grown to 100,000 rows. Both use the same agent and model, `claude-haiku-5-5` through Claude Code, and the same judge, `claude-sonnet-5-5`.

| Setup | What the agent has |
|---|---|
| keel | The KB as `keel init` makes it: `AGENTS.md`, skills, the guard, and the `keel` CLI |
| index-only | The same markdown and raw files, `kb/index.md`, and a short `CLAUDE.md`: read the index, open pages, answer with sources. Its shell can run any command, `duckdb` included |

| KB | keel `AGENTS.md` | Runs | Setup | Correct | Cited | Steps, mean (SD) | Tokens, median | USD per question | Seconds, median |
|---|---|---|---|---|---|---|---|---|---|
| Demo + 1,000 Kubernetes pages | 7.3 KB | 2 | keel | 104/104 | 104/104 | 3.6 (0.9) | 80 k | 0.0037 | 16.6 |
| | | | index-only | 100/104 | 103/104 | 7.3 (1.9) | 121 k | 0.0040 | 9.9 |
| Orders table, 100,000 rows | 13.8 KB | 2 | keel | 15/16 | 16/16 | 6.3 (1.6) | 177 k, 209 k | 0.0055, 0.0064 | not measured |
| | | | index-only | 14/16 | 16/16 | 12.8 (3.5) | 204 k, 250 k | 0.0063, 0.0067 | not measured |
| Demo only, 18 notes | 13.8 KB | 1 | keel | 52/52 | 52/52 | 3.9 (1.1) | 116 k | 0.0043 | not measured |
| | | | index-only | 52/52 | 52/52 | 6.4 (2.1) | 96 k | 0.0034 | not measured |

Paired by question, keel minus index-only, with a 95% bootstrap CI and a paired randomization test:

| KB | Steps | Tokens | USD per question |
|---|---|---|---|
| Demo + 1,000 pages, run 1 | -3.6 [-4.0, -3.1], p 0.0002 | -25 k [-33 k, -18 k], p 0.0002 | -0.0003 [-0.0005, -0.0001], p 0.001 |
| Demo + 1,000 pages, run 2 | -3.8 [-4.3, -3.2], p 0.0002 | -33 k [-40 k, -25 k], p 0.0002 | -0.0003 [-0.0006, -0.0001], p 0.004 |
| Orders table, run 1 | -6.9 [-9.5, -4.1], p 0.008 | -43 k [-103 k, +21 k], p 0.23 | -0.0008 [-0.0025, +0.0008], p 0.45 |
| Orders table, run 2 | -6.0 [-8.9, -3.8], p 0.008 | -24 k [-55 k, +5 k], p 0.23 | -0.0003 [-0.0013, +0.0006], p 0.59 |
| Demo only | -2.5 [-3.1, -1.9], p 0.0002 | +3.8 k [-6 k, +13 k], p 0.44 | +0.0009 [+0.0007, +0.0011], p 0.0002 |

- Correct: the judge compares the reply with the expected answer, computed from the data for table questions. For a question with two fair readings, such as gross or net sales, either reading counts if the reply says which one it used.
- Cited: the reply links a doc that states each fact.
- Asked: the reply asks the user which meaning they intended. keel answers first and asks only when the readings give different numbers.
- The 52 questions in `bench/questions.jsonl` and `bench/questions_id.jsonl` cover exact, paraphrase, table, multi-hop, unanswerable, Indonesian, and ambiguous questions.
- Raw data: `bench/results/answers*.json`.

Limits of this eval:

- Two runs on the large KB and the table, one on the demo-only KB. Run 3 to 5 before you trust a small gap.
- The judge and the agent are from the same model family. Nobody hand-checked a sample of the judgments yet.
- The keel authors wrote the 52 questions while they built keel. There is no held-out set from someone else.
- A step is one agent turn. Tokens and USD are what you pay. Every question pays for the instructions in `AGENTS.md`, so keel after 1.1.1 cuts that file from 13.8 KB to 7.3 KB. The table and demo-only rows still use the longer file.
- keel is slower per question. Each `keel` command and the write guard hook start a Python process, about 0.35 s each, and a search over 1,000 docs takes about 0.7 s.

## Search: nDCG@10 against BM25

Retrieval only, no LLM. keel ranks with BM25F, see [ADR 0013](../adr/0013-bm25f-ranking-in-fts5.md).

| Dataset | Docs | Questions | keel [95% CI] | rank_bm25 | p vs rank_bm25 | Pyserini BM25 flat, multifield |
|---|---|---|---|---|---|---|
| BEIR SciFact | 5,183 | 300 | 0.660 [0.614, 0.705] | 0.652 | 0.52 | 0.679, 0.665 |
| BEIR NFCorpus | 3,633 | 323 | 0.302 [0.268, 0.336] | 0.307 | 0.30 | 0.322, 0.325 |
| Kubernetes docs + Stack Overflow | 999 | 255 | 0.265 [0.224, 0.306] | 0.284 | 0.17 | |
| MIRACL en | 10,000 | 100 | 0.771 [0.724, 0.819] | 0.706 | 0.0006 | |
| MIRACL es | 10,000 | 100 | 0.702 [0.643, 0.757] | 0.636 | 0.010 | |
| MIRACL id | 10,000 | 100 | 0.795 [0.747, 0.842] | 0.765 | 0.085 | |
| MIRACL ja | 10,000 | 100 | 0.791 [0.736, 0.842] | 0.701 | 0.0002 | |
| MIRACL zh | 10,000 | 100 | 0.528 [0.459, 0.596] | 0.368 | 0.0002 | |

- rank_bm25 0.2.2 runs with the same CJK bigrams as keel. It scores below Lucene BM25.
- Pyserini numbers are the published BEIR regressions (https://castorini.github.io/pyserini/2cr/beir.html), on the same full test sets. Lucene stems English words, and keel does not.
- p is a paired randomization test, 5,000 swaps. The 95% CI is a bootstrap over questions, 2,000 resamples. Both are in `bench/stats.py`.
- MIRACL is the dev set, MTEB hard-negatives subset: 100 random questions, their gold docs, and random distractors up to 10,000 docs. These subsets are easier than the full corpus, so the numbers do not compare with published MIRACL results. The ja and zh gains come mostly from CJK bigrams.
- Kubernetes: the English docs (CC BY 4.0) and real Stack Overflow question titles (CC BY-SA). Gold docs are the docs pages that the accepted answer links to.
- Raw data: `bench/results/<dataset>.json`.

## Speed

Measured on an Apple M4 Pro with 48 GB of memory.

- At 10,000 docs, one search takes about 0.7 s. That time starts a new `keel` process for each query, so Python startup is in it, with a warm file cache. Lucene answers in milliseconds from a running process.
- `keel index` takes about 6 s at 10,000 docs.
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
