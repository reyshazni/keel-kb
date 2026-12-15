# 12. Agent-written queries over one lexical index

Date: 2026-12-15. Status: accepted. Amends ADR 0002 and ADR 0008.

## Context
- The answer eval on the demo KB lost 3 of 48 questions to an agent that reads only `index.md`. One miss was a vocabulary gap: "running low on brake pads" against a note titled "Order stock from a supplier".
- Hybrid search, BM25 plus embeddings, scores higher on SciFact. But it needs a model download, numpy, and minutes of indexing per 5,000 docs. It also breaks the stdlib-only rule for `keel/`.
- Research from 2026 points at the agent, not the retriever:
  - SAGE (arXiv 2602.05975): with deep research agents, BM25 beat LLM-based retrievers by about 30%, because agents write keyword queries. Adding keywords to documents gave +8% on short questions.
  - SIRA (arXiv 2605.06647): an LLM predicts the words a query lacks, then runs one weighted BM25 query. It beat dense and learned sparse retrievers on 10 BEIR datasets.
  - DivInit (arXiv 2606.17209): several different first queries beat parallel copies of one query by 5 to 7 points.
  - Embeddings vs. Grep (arXiv 2611.20455): when an LLM adds the missing words to the query, BM25 catches up with dense retrieval in code search.
- Ranking constants were fixed in code. A team could not tune them for its KB.

## Decision
- `keel search` takes more queries with `--also`. keel searches each one and merges the lists by reciprocal rank fusion. A doc is weak only if it is weak in every list.
- The answer protocol has the agent write 2 or 3 keyword sets with other words: the name of the process, the system, or the rule. It asks for different words, not paraphrases.
- The `kb-add` skill writes aliases with the words of the situation, not only the name of the process.
- Every ranking constant moves to the `search:` block of `keel.yaml`, with its default in `keel.kb.SearchSettings`. The YAML subset reads one level of nesting for this.
- Still no embeddings. Add them only when the answer eval shows misses that more queries and aliases cannot fix.

## Consequences
- A search with 3 queries costs 3 index lookups. That is milliseconds with the index.
- The agent uses more tokens per search call, but fewer calls and reads.
- The weak flag and `kb/index.md` stay the last checks before "Not in the KB".
- Without a current index, search reads every doc. The ripgrep prefilter is removed. On FiQA with 50 queries, ripgrep was slower than a full scan at the same nDCG@10: 6.6 s against 5.4 s p50 at 10,000 docs. A question has many words, so ripgrep matched almost every file. The index took 2.0 s.
