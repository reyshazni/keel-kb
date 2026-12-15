# Alternatives

| Tool | Storage | How it answers | Who writes | Checks | License |
|---|---|---|---|---|---|
| keel-kb | Markdown in git, originals kept | Your agent: keyword search, graph, SQL | Agent proposes, you approve | Lint, PII scan, eval, CI | MIT |
| [OpenKB](https://github.com/VectifyAI/OpenKB) | Originals and an LLM-written wiki | The LLM navigates the wiki | The LLM | `openkb lint` | Apache-2.0 |
| [Karpathy LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) | Originals and an LLM-written wiki | The LLM reads an index | The LLM | The LLM | A pattern, not a tool |
| [Basic Memory](https://github.com/basicmachines-co/basic-memory) | Markdown, SQLite index | Full text plus vectors | MCP tools | Schema validation | AGPL-3.0 |
| [qmd](https://github.com/tobi/qmd) | Markdown, SQLite index | BM25, embeddings, local reranker | You | None | MIT |
| [GraphRAG](https://github.com/microsoft/graphrag) | LLM-built graph | Graph and community summaries | Batch pipeline | None | MIT |
| [Obsidian](https://obsidian.md/license), [Logseq](https://github.com/logseq/logseq) | Markdown | App search | You, in the app | Manual | Proprietary, AGPL-3.0 |

Rows were checked against each project's own page on 2026-12-14.

## When to pick something else

| You need | Pick |
|---|---|
| A note-taking app with a UI | Obsidian or Logseq. They open a keel-kb folder fine |
| Better recall on loosely worded questions, offline | qmd |
| An LLM that writes the whole wiki for you | OpenKB or the LLM wiki pattern |
| Search across millions of documents with per-document permissions | A search platform such as Onyx or RAGFlow |

## Known limits of keel-kb

| Limit | Effect |
|---|---|
| Keyword search | It misses some paraphrased questions: 75% hit@5 on paraphrases in the demo [benchmark](benchmark.md), against 88% for one of the two embedding models. Embeddings also win on MIRACL en and SciFact |
| No web UI | You work through an agent or a terminal |
| Git has no per-file read permission | One repository per audience |
| Slow past about 10,000 docs | 8.3 s per search (p50) at 57,638 docs. See [Scale](benchmark.md#scale) |
| Regex PII patterns | Common formats only. Read every change |
| Answer quality is not benchmarked | The [benchmark](benchmark.md) measures retrieval only |
