# Benchmark

Retrieval only, no LLM, on public datasets the keel-kb authors did not write. Run on GitHub Actions on 2026-12-14, with keel before the BM25 index of [ADR 0008](../adr/0008-bm25-index-in-sqlite.md).

## Results in short

- keel-kb ties BM25 on most datasets, and the 95% intervals overlap.
- keel-kb beats BM25 on Chinese (MIRACL zh): 0.536 vs 0.368 nDCG@10, p = 0.0002.
- keel-kb loses to BM25 on the two science datasets, SciFact and NFCorpus. keel-kb has no IDF weighting, so common words count as much as rare ones.
- Embeddings win on English questions that are worded unlike the doc (MIRACL en, SciFact). They lose on Kubernetes and on Indonesian and Japanese.
- keel-kb gets slow and less accurate past about 10,000 docs. At 57,638 docs a query takes 13.6 s (p50). See [Scale](#scale).
- qmd results are not valid yet. See [Known issues](#known-issues).

## Independent results: nDCG@10 [95% CI]

| Dataset | Docs | Questions | keel-kb | BM25 | Dense |
|---|---|---|---|---|---|
| Kubernetes docs + Stack Overflow | 999 | 255 | 0.286 [0.245, 0.329] | 0.284 [0.243, 0.326] | 0.213 [0.175, 0.253] |
| BEIR SciFact | 5,183 | 300 | 0.481 [0.431, 0.530] | 0.652 [0.608, 0.697] | 0.720 [0.676, 0.763] |
| BEIR NFCorpus | 3,633 | 323 | 0.272 [0.241, 0.304] | 0.307 [0.275, 0.343] | 0.341 [0.307, 0.377] |
| MIRACL en | 10,000 | 100 | 0.709 [0.658, 0.760] | 0.706 [0.654, 0.759] | 0.866 [0.823, 0.900] |
| MIRACL es | 10,000 | 100 | 0.626 [0.568, 0.688] | 0.636 [0.573, 0.695] | 0.706 [0.650, 0.762] |
| MIRACL id | 10,000 | 100 | 0.740 [0.683, 0.801] | 0.765 [0.712, 0.817] | 0.662 [0.600, 0.722] |
| MIRACL ja | 10,000 | 100 | 0.747 [0.684, 0.805] | 0.701 [0.638, 0.762] | 0.560 [0.480, 0.637] |
| MIRACL zh | 10,000 | 100 | 0.536 [0.474, 0.597] | 0.368 [0.303, 0.435] | 0.580 [0.512, 0.648] |

- Dense is `BAAI/bge-small-en-v1.5` for English and `paraphrase-multilingual-MiniLM-L12-v2` for es, id, ja, zh, through fastembed 0.9.1. BM25 is rank_bm25 0.2.2 with the same CJK bigrams as keel-kb.
- MIRACL is the dev set, MTEB hard-negatives subset: 100 random questions, their gold docs, and random distractors up to 10,000 docs.
- Kubernetes: the English docs (CC BY 4.0) and real Stack Overflow question titles (CC BY-SA). Gold docs are the docs pages that the accepted answer links to. Test split only.

### Recall, MRR, and significance

p is a paired randomization test of nDCG@10 against keel-kb. Below 0.05 means the difference is unlikely to be chance.

| Dataset | System | recall@10 | MRR@10 | p vs keel-kb | s/query |
|---|---|---|---|---|---|
| Kubernetes | keel-kb | 0.458 | 0.254 | | 1.608 |
| | BM25 | 0.454 | 0.250 | 0.88 | 0.001 |
| | Dense | 0.342 | 0.189 | 0.001 | 0.005 |
| SciFact | keel-kb | 0.581 | 0.457 | | 1.971 |
| | BM25 | 0.774 | 0.619 | 0.0002 | 0.017 |
| | Dense | 0.845 | 0.685 | 0.0002 | 0.034 |
| NFCorpus | keel-kb | 0.130 | 0.454 | | 0.279 |
| | BM25 | 0.152 | 0.509 | 0.0002 | 0.004 |
| | Dense | 0.162 | 0.529 | 0.0002 | 0.015 |
| MIRACL en | keel-kb | 0.838 | 0.755 | | 0.830 |
| | BM25 | 0.853 | 0.725 | 0.93 | 0.022 |
| | Dense | 0.932 | 0.902 | 0.0002 | 0.015 |
| MIRACL es | keel-kb | 0.716 | 0.710 | | 0.361 |
| | BM25 | 0.711 | 0.723 | 0.71 | 0.013 |
| | Dense | 0.792 | 0.774 | 0.04 | 0.015 |
| MIRACL id | keel-kb | 0.833 | 0.793 | | 0.487 |
| | BM25 | 0.870 | 0.787 | 0.41 | 0.011 |
| | Dense | 0.753 | 0.715 | 0.04 | 0.014 |
| MIRACL ja | keel-kb | 0.885 | 0.728 | | 0.485 |
| | BM25 | 0.864 | 0.697 | 0.14 | 0.022 |
| | Dense | 0.659 | 0.585 | 0.0008 | 0.010 |
| MIRACL zh | keel-kb | 0.697 | 0.581 | | 0.197 |
| | BM25 | 0.488 | 0.414 | 0.0002 | 0.011 |
| | Dense | 0.735 | 0.582 | 0.33 | 0.006 |

- keel-kb seconds per query include starting `bin/keel` as a new process for every question and reading the docs from disk. BM25 and Dense keep an index in memory. Building the Dense index took 107 to 1,268 s per dataset. keel-kb needs no index build.
- Raw data: `bench/results/<dataset>.json`.

## Scale

FiQA, 50 fixed questions with their 132 gold docs, plus random FiQA docs as distractors.

| Docs | keel-kb nDCG@10 | keel-kb p50 s | keel-kb p95 s | BM25 nDCG@10 | BM25 p50 s | keel-kb index s | Peak MB |
|---|---|---|---|---|---|---|---|
| 1,000 | 0.345 | 0.33 | 0.52 | 0.571 | 0.002 | 0.5 | 82 |
| 10,000 | 0.174 | 2.45 | 4.20 | 0.338 | 0.038 | 4.6 | 112 |
| 57,638 | 0.084 | 13.65 | 23.90 | 0.165 | 0.336 | 26.7 | 301 |

- keel-kb scans every candidate file on each query. Query time grows with the KB.
- A personal or team KB of a few thousand notes stays under a few seconds. Past about 10,000 docs, keel-kb needs a real index. That work is open.

## Known issues

- qmd 2.9.0 scored 0.000 in `query` mode on every dataset, at about 0.1 s per query. That speed means the call returned no results, not that qmd ranked badly. `search` mode scored 0.164 on Kubernetes but near 0 on the other sets. We think the harness maps qmd result paths to doc ids wrongly. qmd is left out of the tables until this is fixed. Raw numbers are in the JSON files.

## Setup

| Item | Value |
|---|---|
| Date | 2026-12-14 |
| Runner | GitHub Actions `ubuntu-latest`: 4 CPUs, 15 GB RAM, no GPU |
| Python | 3.12.16 |
| Workflow | `.github/workflows/bench.yml`, one job per dataset |
| k | 10 |

## Why we evaluate

- A KB that returns the wrong doc gives a wrong answer with a real citation. Retrieval quality is the first thing to measure.
- keel-kb bets on keyword search instead of embeddings. That bet can be wrong, so this page tests it in public, including where it loses.
- `keel eval` guards one KB against regressions. It does not compare keel-kb with other tools. This benchmark does.

## Metrics

| Metric | Meaning | Source of the method |
|---|---|---|
| nDCG@10 | Ranking quality of the top 10, with more credit for gold docs ranked higher | BEIR, https://arxiv.org/abs/2104.08663 |
| recall@k | Share of all gold docs in the top k. Matters for multi-hop questions | BEIR |
| MRR@k | Mean of 1 / rank of the first gold doc | BEIR |
| hit@1, hit@5 | A gold doc is ranked first, or in the top 5 (demo only) | BEIR |
| No result on unanswerable | The system returns nothing for a question the KB cannot answer (demo only) | SQuAD 2.0, https://arxiv.org/abs/1806.03822 |
| 95% CI | Bootstrap interval over questions, 2,000 resamples | Own code, `bench/stats.py` |
| p vs keel-kb | Paired randomization test, 5,000 swaps | Own code, `bench/stats.py` |

The 40 questions in `bench/questions.jsonl` have 8 questions for each type:

| Type | Tests | Example |
|---|---|---|
| exact | Words in the question match the doc | "how much does a tune-up cost" |
| paraphrase | Different words, same meaning | "how worn can a chain get before we swap it" |
| table | The answer is in `orders.csv` | "total web sales in November 2026" |
| multihop | The answer needs 2 or 3 docs | "who approves a 6,000 USD purchase order and when is it paid" |
| unanswerable | The KB does not hold the answer | "what is the wifi password" |

## Demo KB (smoke test)

Run on 2026-12-14, macOS, k = 5, 40 questions (32 answerable, 8 unanswerable), 18 notes. Every system got the same markdown files, glossary included. keel-kb leaves the glossary out of its results, because it uses the glossary to expand the query. Raw data: `bench/results/retrieval.json`.

This run checks that keel-kb's own features work. It cannot rank the systems: the keel-kb authors wrote the notes and the questions, and with 32 answerable questions the 95% intervals overlap for every system.

| System | hit@5 [95% CI] | hit@1 | MRR [95% CI] | paraphrase hit@5 | table hit@5 | multihop recall@5 | unanswerable: no result |
|---|---|---|---|---|---|---|---|
| keel-kb | 0.91 [0.81, 1.00] | 0.66 | 0.77 [0.65, 0.88] | 75% | 88% | 77% | 50% |
| BM25 (rank_bm25 0.2.2) | 0.88 [0.75, 0.97] | 0.66 | 0.74 [0.62, 0.86] | 75% | 75% | 90% | 0% |
| Dense bge-small-en-v1.5 | 0.88 [0.75, 0.97] | 0.72 | 0.78 [0.64, 0.90] | 75% | 88% | 81% | 0% |
| Dense paraphrase-multilingual-MiniLM | 0.88 [0.75, 0.97] | 0.47 | 0.61 [0.48, 0.75] | 88% | 75% | 62% | 0% |
| Basic Memory 1.1.0, text | 0.75 [0.59, 0.91] | 0.56 | 0.65 [0.49, 0.79] | 62% | 88% | 38% | 50% |
| Basic Memory 1.1.0, hybrid | 0.91 [0.81, 1.00] | 0.66 | 0.77 [0.65, 0.89] | 75% | 88% | 81% | 12% |

What the demo does show:
- keel-kb returns no result for 4 of 8 unanswerable questions and marks every result `[weak]` for the other 4. So the tool itself signals all 8. Embedding search always returns 5 notes.
- Metrics, connector cards, and the glossary work as designed. Their checks live in `tests/test_cli.py`.

The independent results are at the top of this page.

## How to run

```sh
bench/setup.sh                                  # needs uv
bench/.work/venv/bin/python -m bench.run        # all systems, about 10 minutes
bench/.work/venv/bin/python -m bench.run keel-kb "BM25 (rank_bm25)"   # some systems
```

The independent datasets download into `bench/.work` (gitignored), never into the repo:

```sh
bench/.work/venv/bin/python -m bench.datasets.fetch beir:scifact miracl:ja k8s
bench/.work/venv/bin/python -m bench.beir beir:scifact miracl:ja k8s --systems keel,bm25,dense
bench/.work/venv/bin/python -m bench.scale --sizes 1000,10000,57638
```

To run all datasets on GitHub instead: `gh workflow run bench.yml`.

The runner gives Basic Memory a throwaway `HOME` in `bench/.work/home`, so the run does not change your own configuration.
