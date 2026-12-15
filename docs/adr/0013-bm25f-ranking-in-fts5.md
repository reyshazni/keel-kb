# 13. BM25F ranking in FTS5, with no language settings

Date: 2026-12-15. Status: accepted. Amends ADR 0008.

## Context
- keel took 200 candidates from FTS5 `bm25()`, then scored them again: a linear sum of field matches, a cap of 5 body matches per term, and a bonus for matching every term. No paper supports that score. On SciFact it ranked below the FTS5 order it started from (0.587 against 0.619 nDCG@10), and below plain BM25 (0.652).
- Robertson, Zaragoza, and Taylor (CIKM 2004, "Simple BM25 extension to multiple weighted fields") show that field scores must not be added after saturation. Weight the term counts per field, add them, then saturate. Spärck Jones (UCAM-CL-TR-655, 2005) says the same.
- SQLite FTS5 `bm25()` does this: each column weight multiplies the term count of that column, then BM25 saturates with k1 1.2 and b 0.75 over the document length (sqlite.org/fts5.html).
- keel's word pattern kept a trailing period: "epilepsy." and "epilepsy" were different terms. 291 of 300 SciFact queries had such a term, and so did every sentence end in every document.
- The user decided that keel has no language settings: the agent handles languages with `--also` queries.

## Decision
- The score is FTS5 `bm25()` with the `search:` field weights of `keel.yaml`: title 5, aliases 4, summary 3, id 3, body 1. `inactive_factor` multiplies it. Search reads only the top hits. Hits print in score order.
- Without a current index file, search builds the same FTS5 table in memory, so both paths rank the same way.
- A word may hold `-`, `.`, or `/` inside but not at its ends, as at a Unicode UAX #29 word break. "covid-19" stays one term, and "epilepsy." becomes "epilepsy".
- Each query term matches as a token prefix, so "refund" also finds "refunds" and "refunded" in any language. With no stemmer, word normalization still improves retrieval: McNamee, Nicholas, and Mayfield ("Don't Have a Stemmer? Be Un+concern+ed", SIGIR 2008 poster) measure it over 13 languages.
- No stopword lists. BM25 idf already gives a word in most documents a weight near 0. Without stopwords, nDCG@10 was within 0.01 on every dataset.
- `search.weak_score` is 5: the lowest whole number above the best score of every unanswerable demo question.
- `search.candidates`, `search.body_hit_cap`, and `search.coverage_weight` are removed. keel ignores them in an old `keel.yaml`.
- The index file records a layout version. keel reads no file in an older layout, and `keel index` writes a new one.

## Consequences
- nDCG@10, 95% CI, paired p against keel before this change and against plain BM25:

  | Dataset | Before | After | p before | BM25 | p BM25 |
  |---|---|---|---|---|---|
  | SciFact | 0.587 | 0.657 [0.610, 0.703] | 0.0002 | 0.652 | 0.66 |
  | NFCorpus | 0.300 | 0.299 [0.266, 0.333] | 0.81 | 0.307 | 0.15 |
  | Kubernetes | 0.281 | 0.265 [0.225, 0.307] | 0.27 | 0.284 | 0.19 |
  | MIRACL en | 0.757 | 0.743 [0.690, 0.794] | 0.43 | 0.706 | 0.018 |
  | MIRACL es | 0.678 | 0.685 [0.626, 0.741] | 0.64 | 0.636 | 0.055 |
  | MIRACL id | 0.794 | 0.755 [0.706, 0.806] | 0.020 | 0.765 | 0.60 |
  | MIRACL ja | 0.784 | 0.774 [0.720, 0.825] | 0.56 | 0.701 | 0.004 |
  | MIRACL zh | 0.559 | 0.499 [0.431, 0.567] | 0.021 | 0.368 | 0.0002 |

- keel is not significantly below BM25 on any dataset. It is significantly above BM25 on MIRACL en, ja, and zh.
- MIRACL id and zh are significantly below keel before this change. The gold passages of the queries that lost are 1.4 to 1.6 times the average length. The gold passages of the queries that won are near the average. FTS5 normalizes length over the whole document, so a long passage with the name in its title loses. The old score had no length normalization. BM25F with a b per field fixes this (Robertson and Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond", 2009, section 3.6.3). FTS5 `bm25()` has one b, and the published b values per field were tuned for web search, not for keel. This is open.
- The demo: MRR@5 0.771 against 0.839 before (p 0.058). All 8 unanswerable questions have only weak hits.
