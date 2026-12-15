# 13. BM25F ranking with a length normalization per field

Date: 2026-12-15. Status: accepted. Amends ADR 0008.

## Context
- keel took 200 candidates from FTS5 `bm25()`, then scored them again: a linear sum of field matches, a cap of 5 body matches per term, and a bonus for matching every term. No paper supports that score. On SciFact it ranked below the FTS5 order it started from (0.587 against 0.619 nDCG@10), and below plain BM25 (0.652).
- Robertson, Zaragoza, and Taylor (CIKM 2004, "Simple BM25 extension to multiple weighted fields") show that field scores must not be added after saturation. Weight the term counts per field, add them, then saturate. Spärck Jones (UCAM-CL-TR-655, 2005) says the same.
- FTS5 `bm25()` weights the term count of each column, but normalizes by one document length (sqlite.org/fts5.html). With it, MIRACL id and zh fell below keel's old score (0.755 against 0.794, and 0.499 against 0.559). The gold passages of the questions that lost were 1.4 to 1.6 times the average length. A long passage with the name in its title lost to shorter ones.
- Robertson and Zaragoza ("The Probabilistic Relevance Framework: BM25 and Beyond", 2009, section 3.6.3, eq. 3.19 to 3.21) give BM25F with a b per field. Each field is normalized by its own average length, so a title is not scaled down by the length of the body.
- keel's word pattern kept a trailing period: "epilepsy." and "epilepsy" were different terms. 291 of 300 SciFact queries had such a term, and so did every sentence end in every document.
- The user decided that keel has no language settings: the agent handles languages with `--also` queries.

## Decision
- FTS5 MATCH selects up to `search.candidates` docs (1000) in plain `bm25()` order. keel then scores each with eq. 3.19 to 3.21: per field, the weighted term count divided by `(1 - b) + b * length / average length`, summed, then saturated with k1, times the idf.
- The idf counts docs over the whole collection, as the paper did, with the FTS5 floor of 1e-6 for a term in more than half the docs.
- No tuning: k1 is 1.2 and every b is 0.75, the usual BM25 values. Field weights stay as in `keel.yaml`: title 5, aliases 4, summary 3, id 3, body 1. `search.k1` and `search.<field>_b` let a team change them after `keel eval`.
- `keel index` stores the average length of each field. Without a current index file, search builds the same tables in memory, so both paths rank the same way.
- A word may hold `-`, `.`, or `/` inside but not at its ends, as at a Unicode UAX #29 word break. "covid-19" stays one term, and "epilepsy." becomes "epilepsy".
- Each query term matches as a token prefix, so "refund" also finds "refunds" and "refunded" in any language. With no stemmer, word normalization still improves retrieval: McNamee, Nicholas, and Mayfield ("Don't Have a Stemmer? Be Un+concern+ed", SIGIR 2008 poster) measure it over 13 languages.
- No stopword lists. BM25 idf already gives a word in most documents a weight near 0.
- `search.weak_score` is 3: the lowest whole number above the best score of every unanswerable demo question.
- `search.body_hit_cap` and `search.coverage_weight` are removed. keel ignores them in an old `keel.yaml`.
- The index file records a layout version. keel reads no file in an older layout, and `keel index` writes a new one.

## Consequences
- nDCG@10, 95% CI, paired p against keel before this change and against plain BM25:

  | Dataset | Before | After | p before | BM25 | p BM25 |
  |---|---|---|---|---|---|
  | SciFact | 0.587 | 0.660 [0.614, 0.705] | 0.0002 | 0.652 | 0.52 |
  | NFCorpus | 0.300 | 0.302 [0.268, 0.336] | 0.81 | 0.307 | 0.30 |
  | Kubernetes | 0.281 | 0.265 [0.224, 0.306] | 0.24 | 0.284 | 0.17 |
  | MIRACL en | 0.757 | 0.771 [0.724, 0.819] | 0.39 | 0.706 | 0.0006 |
  | MIRACL es | 0.678 | 0.702 [0.643, 0.757] | 0.12 | 0.636 | 0.010 |
  | MIRACL id | 0.794 | 0.795 [0.747, 0.842] | 0.94 | 0.765 | 0.085 |
  | MIRACL ja | 0.784 | 0.791 [0.736, 0.842] | 0.65 | 0.701 | 0.0002 |
  | MIRACL zh | 0.559 | 0.528 [0.459, 0.596] | 0.19 | 0.368 | 0.0002 |

- keel is not significantly below BM25 or below its old score on any dataset. On SciFact, keel and BM25 are level. keel is significantly above BM25 on MIRACL en, es, ja, and zh.
- The demo: MRR@5 0.771 against 0.839 before (p 0.058). All 8 unanswerable questions have only weak hits.
- Scoring runs in Python over at most 1000 candidates per query. On FiQA with 10,000 docs and 50 queries, `keel search` took 0.676 s p50 per call against 0.732 s before, most of it process start. `keel index` took 6.0 s against 14.1 s. nDCG@10 there was 0.352 against 0.263 before, and 0.338 for BM25.
