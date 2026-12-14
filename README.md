# keel-kb

A company knowledge base in plain markdown and git, built for people and AI agents to use together.

```mermaid
flowchart LR
  P[People] -->|ask, tell, share files| AG[AI agent]
  AG -->|bin/keel| CLI[keel CLI]
  CLI --> KB[(kb/ markdown in git)]
  CLI --> RAW[(raw/ originals)]
  CLI --> T[(DuckDB tables)]
  KB -->|diff| H{Human approves}
  H -->|commit| KB
```

## Agent-native

keel-kb holds no LLM. Your own agent (Claude Code, Codex, Cursor, or another) runs `bin/keel` to search, read sections, follow relations, and query tables. Then it answers with links to the source docs. Tools such as OpenKB, Onyx, or RAGFlow work the other way: the app holds the LLM and calls it for you. keel-kb chose the agent-native pattern for accurate answers with source links. See [What agent-native means](docs/explanation/agent-native.md).

## Who is this for

- Small companies that keep their rules in chat threads and in a few people's heads.
- Teams with tribal knowledge that a new hire cannot find.
- Agent-heavy teams that want agents to answer from reviewed sources and cite them.

## Quickstart

You need git 2.42 or newer (this repo uses SHA-256 object IDs) and Python 3.9 or newer. `bin/setup` also installs ripgrep and DuckDB.

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
bin/setup
bin/keel search "refund"
```

Expected output, from the fictional demo company in `examples/acme-kb`:

```text
[55.0] sales-process-a-refund  kb/docs/sales/process-a-refund.md
    Process a refund above the approval limit : How sales staff process a refund, and who approves refunds above 200 USD.
```

Then follow `docs/tutorials/first-kb.md` to answer your first question with an agent.

## Features

| Feature | Command |
|---|---|
| Keyword search with glossary aliases in several languages | `bin/keel search "reembolso"` |
| Read one section of a doc, not the whole file | `bin/keel get sales-process-a-refund --section Steps` |
| Glossary lookup | `bin/keel glossary refund` |
| Graph of process steps and dependencies | `bin/keel graph neighbors sales-process-a-refund --depth 2` |
| SQL over the original CSV or Excel files | `bin/keel sql "select channel, sum(total_usd) from orders group by 1"` |
| Pointer cards for data that lives in other systems | `bin/keel source` |
| Ingest PDF, DOCX, PPTX, Excel, CSV with the original kept | `bin/keel ingest file.pdf --domain sales` |
| Store a user's exact words as a source | `bin/keel capture --title "refund rule"` |
| Lint: frontmatter, links, raw immutability, PII | `bin/keel lint` |
| Docs due for review | `bin/keel stale --within 30` |
| Retrieval regression test, zero LLM tokens | `bin/keel eval` |
| New doc from a template with a stable id | `bin/keel new sop --domain sales --slug handle-a-return` |

## Pros and cons

Pros:
- Plain markdown in git: diff, review, blame, and offline use, with no vendor lock-in.
- Agent-first: one CLI front door that is cheap on tokens. It shows snippets first, then sections, and at most 2 docs.
- No embeddings or vector database. Search is local and deterministic. `bin/keel eval` measures it without LLM tokens.
- Governance built in: owners, review dates, lint, PII scan, CI, and human approval before commit.
- Tables stay in DuckDB over the original files, so agents query numbers and do not paste them.
- A graph of relations from frontmatter and `[[id]]` links.

Cons:
- No web UI. People work through an agent or a terminal.
- Keyword search can miss paraphrases that embedding search finds. Glossary aliases reduce this, but do not remove it. The benchmark shows it: 75% hit@5 on paraphrased questions.
- It needs git discipline. Non-technical staff need an agent session or a helper.
- Single-repo scale. It is tested on a small KB. Large KBs are not benchmarked yet.
- Claude Code skills are the main write path. Other agents get `AGENTS.md`, and the skills only if they support the Agent Skills format.
- PII detection is regex-based and incomplete. It is a guard, not a guarantee.

## Comparison

| Tool | Storage | Retrieval | Agent write path | Governance | License |
|---|---|---|---|---|---|
| keel-kb | Markdown in git | Keyword, glossary, graph, DuckDB SQL | Skills plus CLI, human approval | Lint, PII, owners, review dates, CI | MIT |
| OpenKB | Raw sources and an LLM-compiled wiki | The LLM navigates the wiki | The LLM writes the wiki | `openkb lint` | Apache-2.0 |
| Karpathy LLM wiki pattern | Markdown | The LLM reads an index | The LLM edits the wiki | Lint by the LLM | A pattern, not a tool |
| Basic Memory | Markdown, SQLite index | Full text plus vectors (FastEmbed) | MCP server | Schema validation | AGPL-3.0 |
| Microsoft GraphRAG | Generated index | Entity graph and community summaries | Batch pipeline | None built in | MIT |
| Obsidian, Logseq | Markdown | App search | Plugins | Manual | Proprietary, AGPL-3.0 |

Sources and more rows: `docs/explanation/comparison.md`.

Measured retrieval on the same 48 questions, offline (details and limits in `docs/explanation/benchmark.md`):

```mermaid
xychart-beta
  title "hit@5 on 40 answerable questions"
  x-axis ["keel-kb", "BM25", "Dense en", "Dense multi", "BM text", "BM hybrid"]
  y-axis "hit@5" 0 --> 1
  bar [0.95, 0.95, 0.825, 0.9, 0.675, 0.825]
```

## Documentation

| Type | Pages |
|---|---|
| Tutorial | [Your first KB](docs/tutorials/first-kb.md) |
| How-to | [Add knowledge](docs/how-to/add-knowledge.md), [Ingest a file](docs/how-to/ingest-a-file.md), [Query tables with SQL](docs/how-to/query-tables-with-sql.md), [Add a language](docs/how-to/add-a-language.md), [Add a PII pack](docs/how-to/add-a-pii-pack.md), [Use with other agents](docs/how-to/use-with-other-agents.md), [Start your own KB](docs/how-to/start-your-own-kb.md) |
| Reference | [CLI](docs/reference/cli.md), [Frontmatter](docs/reference/frontmatter.md), [Configuration](docs/reference/configuration.md), [Skills](docs/reference/skills.md), [Graph relations](docs/reference/graph-relations.md) |
| Explanation | [What agent-native means](docs/explanation/agent-native.md), [Architecture](docs/explanation/architecture.md), [Why git and markdown](docs/explanation/why-git-and-markdown.md), [Comparison](docs/explanation/comparison.md), [Benchmark](docs/explanation/benchmark.md), [Limitations](docs/explanation/limitations.md) |
| Decisions | [docs/adr/](docs/adr/) |

## License and credits

MIT, see `LICENSE`. The Code of Conduct is the Contributor Covenant 2.1.
