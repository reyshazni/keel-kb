# 8. BM25 index in SQLite FTS5

Date: 2026-12-14. Status: accepted. Amends ADR 0002.

## Context
- keel search scored raw term counts with no IDF, so common words weighed as much as rare ones. It lost to plain BM25 on SciFact (0.481 vs 0.652 nDCG@10) and NFCorpus.
- It read every candidate file on each query: 13.6 s p50 at 57,638 docs.
- DuckDB full-text search downloads its extension on first use, drops non-Latin text by default, and does not update on table changes. It does not fit.

## Decision
- `keel index` writes `.index/search.sqlite`: an FTS5 table in stdlib `sqlite3`, with columns id, title, aliases, summary, body.
- Text is split by keel's own tokenizer before FTS5 sees it, so Chinese and Japanese bigrams stay the same as in search.
- A query takes the top 200 candidates by FTS5 `bm25()` with column weights, then keel rescores them with its field weights, glossary groups, and coverage bonus. Each term is weighted by its BM25 idf, scaled so a term in one doc weighs 1.
- If the index is missing or older than any doc, search scans files as before, with the same idf weights.
- Still no embeddings. ADR 0002 stands for that part.

## Consequences
- Local sample, the same 60 questions per dataset, nDCG@10 before and after:

  | Dataset | Before | After |
  |---|---|---|
  | SciFact | 0.478 | 0.576 |
  | MIRACL en | 0.736 | 0.784 |
  | MIRACL ja | 0.740 | 0.784 |
  | MIRACL zh | 0.527 | 0.552 |
  | NFCorpus | 0.300 | 0.311 |
  | Kubernetes | 0.259 | 0.246 |

  The full benchmark on GitHub runners replaces these numbers.
- A KB needs `keel index` after edits for fast search. Search stays correct without it, only slower.
- The index is a cache in `.index/`, never committed.
