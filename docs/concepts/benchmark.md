# Benchmark

Retrieval only, no LLM, on public datasets the keel-kb authors did not write. Run on GitHub Actions on 2026-12-14, with the BM25 index of [ADR 0008](../adr/0008-bm25-index-in-sqlite.md).

## Results in short

- keel-kb ties or beats BM25 on 7 of 8 datasets. A tie means no significant difference (p of 0.05 or more).
- keel-kb beats BM25 on MIRACL en, ja, and zh, with p below 0.05. On Chinese: 0.559 vs 0.368 nDCG@10, p = 0.0002.
- keel-kb loses to BM25 on SciFact: 0.588 vs 0.652, p = 0.0002. Before the IDF weighting of ADR 0008, it scored 0.481.
- Embeddings win on English questions that are worded unlike the doc (MIRACL en, SciFact), and on NFCorpus. They lose on Kubernetes, Indonesian, and Japanese.
- keel-kb gets slow and less accurate past about 10,000 docs. At 57,638 docs a query takes 8.3 s (p50). See [Scale](#scale).
- qmd results are not valid yet. See [Known issues](#known-issues).

## Independent results: nDCG@10 [95% CI]

| Dataset | Docs | Questions | keel-kb | BM25 | Dense |
|---|---|---|---|---|---|
| Kubernetes docs + Stack Overflow | 999 | 255 | 0.281 [0.241, 0.324] | 0.284 [0.243, 0.326] | 0.213 [0.175, 0.253] |
| BEIR SciFact | 5,183 | 300 | 0.588 [0.541, 0.636] | 0.652 [0.608, 0.697] | 0.720 [0.676, 0.763] |
| BEIR NFCorpus | 3,633 | 323 | 0.299 [0.267, 0.334] | 0.307 [0.275, 0.343] | 0.342 [0.308, 0.378] |
| MIRACL en | 10,000 | 100 | 0.757 [0.709, 0.805] | 0.706 [0.654, 0.759] | 0.866 [0.823, 0.900] |
| MIRACL es | 10,000 | 100 | 0.667 [0.607, 0.725] | 0.636 [0.573, 0.695] | 0.706 [0.650, 0.762] |
| MIRACL id | 10,000 | 100 | 0.794 [0.742, 0.845] | 0.765 [0.712, 0.817] | 0.662 [0.600, 0.722] |
| MIRACL ja | 10,000 | 100 | 0.784 [0.726, 0.838] | 0.701 [0.638, 0.762] | 0.560 [0.480, 0.637] |
| MIRACL zh | 10,000 | 100 | 0.559 [0.495, 0.621] | 0.368 [0.303, 0.435] | 0.580 [0.512, 0.648] |

- Dense is `BAAI/bge-small-en-v1.5` for English and `paraphrase-multilingual-MiniLM-L12-v2` for es, id, ja, zh, through fastembed 0.9.1. BM25 is rank_bm25 0.2.2 with the same CJK bigrams as keel-kb.
- MIRACL is the dev set, MTEB hard-negatives subset: 100 random questions, their gold docs, and random distractors up to 10,000 docs.
- Kubernetes: the English docs (CC BY 4.0) and real Stack Overflow question titles (CC BY-SA). Gold docs are the docs pages that the accepted answer links to. Test split only.

### Recall, MRR, and significance

p is a paired randomization test of nDCG@10 against keel-kb. Below 0.05 means the difference is unlikely to be chance.

| Dataset | System | recall@10 | MRR@10 | p vs keel-kb | s/query |
|---|---|---|---|---|---|
| Kubernetes | keel-kb | 0.456 | 0.249 | | 0.794 |
| | BM25 | 0.454 | 0.250 | 0.87 | 0.001 |
| | Dense | 0.342 | 0.189 | 0.002 | 0.005 |
| SciFact | keel-kb | 0.730 | 0.551 | | 1.458 |
| | BM25 | 0.774 | 0.619 | 0.0002 | 0.016 |
| | Dense | 0.845 | 0.685 | 0.0002 | 0.034 |
| NFCorpus | keel-kb | 0.140 | 0.497 | | 1.007 |
| | BM25 | 0.152 | 0.509 | 0.23 | 0.003 |
| | Dense | 0.163 | 0.531 | 0.0004 | 0.017 |
| MIRACL en | keel-kb | 0.884 | 0.789 | | 1.835 |
| | BM25 | 0.853 | 0.725 | 0.02 | 0.021 |
| | Dense | 0.932 | 0.902 | 0.0004 | 0.017 |
| MIRACL es | keel-kb | 0.762 | 0.736 | | 1.831 |
| | BM25 | 0.711 | 0.723 | 0.19 | 0.021 |
| | Dense | 0.792 | 0.774 | 0.34 | 0.020 |
| MIRACL id | keel-kb | 0.890 | 0.832 | | 1.511 |
| | BM25 | 0.870 | 0.787 | 0.19 | 0.012 |
| | Dense | 0.753 | 0.715 | 0.0002 | 0.010 |
| MIRACL ja | keel-kb | 0.914 | 0.771 | | 1.615 |
| | BM25 | 0.864 | 0.697 | 0.003 | 0.018 |
| | Dense | 0.659 | 0.585 | 0.0002 | 0.008 |
| MIRACL zh | keel-kb | 0.719 | 0.597 | | 1.746 |
| | BM25 | 0.488 | 0.414 | 0.0002 | 0.017 |
| | Dense | 0.735 | 0.582 | 0.67 | 0.010 |

- keel-kb seconds per query include starting `keel` as a new process for every question. BM25 and Dense keep their index in memory.
- `keel index` took 1.4 to 6.6 s per dataset. Building the Dense index took 135 to 1,275 s.
- Raw data: `bench/results/<dataset>.json`.

## Scale

FiQA, 50 fixed questions with their 132 gold docs, plus random FiQA docs as distractors. keel-kb runs `keel index` first.

| Docs | keel-kb nDCG@10 | keel-kb p50 s | keel-kb p95 s | BM25 nDCG@10 | BM25 p50 s | keel-kb index s | Peak MB |
|---|---|---|---|---|---|---|---|
| 1,000 | 0.474 | 0.26 | 0.28 | 0.571 | 0.002 | 0.6 | 108 |
| 10,000 | 0.255 | 1.52 | 1.58 | 0.338 | 0.030 | 4.0 | 126 |
| 57,638 | 0.137 | 8.25 | 8.44 | 0.165 | 0.285 | 24.1 | 365 |

- Query time still grows with the KB, also with the index built.
- A personal or team KB of a few thousand notes answers in about 1 s or less. Past about 10,000 docs, keel-kb is slow. That work is open.

## Known issues

- qmd 2.9.0 scored 0.000 in `query` mode on every dataset, at about 0.1 s per query. That speed means the call returned no results, not that qmd ranked badly. `search` mode scored 0.164 on Kubernetes and 0.203 on NFCorpus, but 0.078 or less on the other sets. We think the harness maps qmd result paths to doc ids wrongly. qmd is left out of the tables until this is fixed. Raw numbers are in the JSON files.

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
- keel-kb returns no result for 4 of 8 unanswerable questions, and marks every result `[weak]` for 3 of the other 4. "what was revenue in 2024" matches the net sales metric at full strength, so the agent must see that the data has no 2024. Embedding search always returns 5 notes.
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
