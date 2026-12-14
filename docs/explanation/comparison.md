# keel-kb compared with other tools

```mermaid
quadrantChart
  title Where each tool sits
  x-axis "Needs an LLM to index" --> "No LLM to index"
  y-axis "App or service" --> "Plain files in git"
  quadrant-1 "Offline and plain files"
  quadrant-2 "LLM-built and plain files"
  quadrant-3 "LLM-built index"
  quadrant-4 "Offline index"
  keel-kb: [0.9, 0.9]
  qmd: [0.8, 0.6]
  Basic Memory: [0.75, 0.7]
  OpenKB: [0.2, 0.75]
  Karpathy wiki: [0.15, 0.8]
  GraphRAG: [0.1, 0.2]
  LightRAG: [0.2, 0.3]
  Obsidian or Logseq: [0.95, 0.45]
```

The positions are a judgment, not a measurement. The measured comparison is in [How we evaluate keel-kb against other tools](benchmark.md).

| Tool | Storage | Retrieval | Agent write path | Governance | License | Source |
|---|---|---|---|---|---|---|
| keel-kb | Markdown in git, raw originals in `raw/` | Keyword with glossary aliases, graph, DuckDB SQL | Skills plus CLI, human approval before commit | Lint, PII packs, owners, review dates, CI | MIT | this repo |
| OpenKB | `raw/` sources and an LLM-compiled markdown wiki | The LLM navigates the wiki. Long docs use a PageIndex tree. No embeddings | The LLM writes the wiki (`openkb add`) | `openkb lint` | Apache-2.0 | https://github.com/VectifyAI/OpenKB |
| Karpathy LLM wiki pattern | Raw sources, an LLM-kept markdown wiki, a schema doc | The LLM reads `index.md`, then pages | The LLM edits the wiki | Lint by the LLM | A pattern, not a tool | https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f |
| Basic Memory | Markdown files, SQLite index | Full text plus vectors (FastEmbed), hybrid mode | MCP server and CLI tools | Schema validation commands. No PII scan or approval gate | AGPL-3.0 | https://github.com/basicmachines-co/basic-memory |
| qmd | Markdown, SQLite FTS5 index | BM25, local embeddings, query expansion, local reranker | MCP server | None built in | MIT | https://github.com/tobi/qmd |
| Microsoft GraphRAG | LLM-built entity graph | Graph and community summaries | Batch pipeline | None built in. The README warns that indexing is expensive | MIT | https://github.com/microsoft/graphrag |
| LightRAG | Graph plus vector store | Graph and vector modes, `mix` by default | Insert API | None built in | MIT | https://github.com/HKUDS/LightRAG |
| Obsidian | Local markdown | App search | Plugins | Manual | Proprietary, free for commercial use | https://obsidian.md/license |
| Logseq | Markdown, a SQLite version in beta | App search | Plugins | Manual | AGPL-3.0 | https://github.com/logseq/logseq |

Rows were checked against each project's own README or license page on 2026-12-14.

## Which one to pick

| If you need | Pick |
|---|---|
| Reviewed company rules, cited answers, and an audit trail in git | keel-kb |
| Better recall on paraphrased questions, still offline | qmd, or keel-kb with qmd behind `bin/keel search` |
| A personal note graph that an agent reads and writes over MCP | Basic Memory |
| An LLM that writes and keeps the wiki for you | OpenKB or the Karpathy pattern |
| Themes across a large document set | GraphRAG or LightRAG |
| A note-taking app for people | Obsidian or Logseq |

## Wiki-only answers and precise facts

A commenter on the Karpathy gist reports that wiki-only answers lost detail on fact questions, compared with answers that also read the source pages (0.64 against 0.79 on 77 questions). We could not confirm the comment a second time. keel-kb keeps every original in `raw/`, and its docs are the source text, not an LLM summary of it. Track B in [How we evaluate keel-kb against other tools](benchmark.md) tests this claim on our corpus.
