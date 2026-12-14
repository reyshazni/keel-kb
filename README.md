# keel-kb

A company knowledge base in plain markdown and git. People and AI agents use it together. Every answer links to the doc that proves it.

For small companies with knowledge in chat threads and people's heads, and for teams that already work with AI agents.

**Documentation: [reyshazni.github.io/keel-kb](https://reyshazni.github.io/keel-kb/)**

```mermaid
flowchart LR
  P[People] -->|ask, tell a rule, share a file| AG["Your AI agent<br/>Claude Code, Codex, Cursor..."]
  AG -->|runs commands| CLI[bin/keel]
  CLI -->|search, read, graph| KB[("kb/<br/>markdown docs<br/>in git")]
  CLI -->|ingest, capture| RAW[("raw/<br/>original files<br/>in git, never edited")]
  RAW -->|rebuilt by bin/keel index| DB[("data/kb.duckdb<br/>local cache, not in git")]
  CLI -->|read-only SQL| DB
  AG -->|change as a diff| H{Human approves?}
  H -->|yes: commit| KB
  AG -->|answer + doc ids| P
```

## The idea

| Rule | In practice |
|---|---|
| Reviewable text is the source of truth | Docs are markdown in git. Every change is a diff with an author and a date |
| The KB stores knowledge, the agent thinks | keel-kb holds no LLM and no API key. Your agent runs `bin/keel` |
| No answer without a source link | The agent cites doc ids, or answers "Not in the KB" |
| Originals never change | Source files go to `raw/` with a sha256 hash. Lint fails if one changes |
| Numbers are queried, never retyped | CSV and Excel are queried with SQL through DuckDB |
| Nothing changes without a human | The agent shows a diff. A person approves the commit |

## See it work

Real outputs from the fictional demo company in `examples/acme-kb`, a 12-person bicycle shop.

| You type to your agent | The agent runs | The answer |
|---|---|---|
| `¿cuánto cuesta una puesta a punto?` | `bin/keel search`, then `get operations-do-a-tune-up --section Price` | "79 USD, piezas aparte. (operations-do-a-tune-up)". The glossary maps `puesta a punto` to `tune-up` |
| `How did web and store sales compare in November?` | `bin/keel sql "select channel, count(*), sum(total_usd) from orders where order_date >= '2026-11-01' group by 1"` | "Web: 7 orders, 4,082 USD. Store: 8 orders, 2,288 USD. (data-orders)" |
| `What happens after a bike is booked in for repair?` | `bin/keel graph neighbors operations-receive-a-bike-for-service` | The next step is the tune-up checklist, with a source per step |
| `Do we ship internationally?` | `bin/keel search` returns no match | "Not in the KB." It does not guess |
| `What is Ana's phone number?` | `bin/keel source hr-staff-roster` | "Contact details are in the HR system. Ask the store manager. (hr-staff-roster)" |
| `From January, refunds above 500 USD need the owner.` | `kb-add` skill: capture your words, search, find a conflict with `finance-approval-limits` | It asks which rule is correct, edits the doc, shows the diff, and commits after you approve |
| `Keep this: ~/Downloads/returns-policy.pdf` | `bin/keel ingest ... --domain sales` | PDF kept in `raw/`, draft in `inbox/`, docs written, diff shown. Files with personal data are blocked |

## Quickstart

Needs git 2.42 or newer (this repo uses SHA-256 object IDs) and Python 3.9 or newer.

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
bin/setup
bin/keel search "refund"
```

Then open your agent in the folder and ask a question. The [tutorial](https://reyshazni.github.io/keel-kb/tutorials/first-kb/) takes 10 minutes.

## Why each part

| Part | Why | Not picked, and why |
|---|---|---|
| Markdown | People and LLMs read it with no converter | Wiki or Notion: edits go live without review |
| Git | Every change has an author, a review, and CI | Page history: no review before a change goes live |
| Frontmatter | Owner, status, review date, sources. Lint enforces them | A separate metadata database that drifts |
| `raw/` originals | Answers can be checked against the source | Summary only: LLM summaries lose precise facts |
| Keyword search + glossary | No model, same result every run, exact ids and numbers match | Embeddings: a model and an index to maintain. Better on paraphrases, worse on our Spanish questions ([benchmark](https://reyshazni.github.io/keel-kb/explanation/benchmark/)) |
| Graph from frontmatter | Answers "what comes next" with a source per step | A graph database or GraphRAG: a server or an LLM to build it |
| DuckDB | Exact numbers from CSV and Excel, no server | Tables pasted into markdown: LLMs misread long tables |
| Your agent | Several steps per answer, and it already exists | An LLM inside the KB: one more API key, one-shot answers |
| `bin/keel` CLI | Any agent can run a shell command. Short output, few tokens | MCP only: not every agent supports it |

## DuckDB and git

DuckDB is an SQL database that runs inside `bin/keel`. It has no server, keeps everything in one file, and reads CSV and Excel directly. keel-kb uses it for questions about numbers.

| File | In git? | Role |
|---|---|---|
| `raw/sales/orders.csv` | Yes | The source of truth, hashed in `raw/MANIFEST.csv` |
| `kb/data-dictionary/orders.md` | Yes | Table name, column meanings, example queries. Search finds tables through it |
| `data/kb.duckdb` | No | A cache. `bin/keel index` rebuilds it from the CSV |

The `.duckdb` file stays out of git: it is binary with no useful diff, it changes on every rebuild, and it repeats the CSV. The demo's 30-row CSV makes a 780 KB database file. `bin/keel sql` runs one read-only `select`.

## Why an agent

An agent is an LLM that runs tools in a loop: run a command, read the output, decide the next step. A good answer often needs several steps: search, read one section, follow a relation, query a table.

| Agent | How it finds the instructions |
|---|---|
| Claude Code | `CLAUDE.md` imports `AGENTS.md`. Skills in `.claude/skills/` load automatically |
| Codex CLI | Reads `AGENTS.md` |
| Cursor, Gemini CLI, Aider, others | Tell it once: "Read AGENTS.md" |

The cost: more tokens and more seconds per question than a one-shot pipeline, and people need an agent or a terminal. Details: [What agent-native means](https://reyshazni.github.io/keel-kb/explanation/agent-native/).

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

Sources and more rows: [comparison](https://reyshazni.github.io/keel-kb/explanation/comparison/).

Measured retrieval on the same 48 questions, offline (details and limits in [benchmark](https://reyshazni.github.io/keel-kb/explanation/benchmark/)):

```mermaid
xychart-beta
  title "hit@5 on 40 answerable questions"
  x-axis ["keel-kb", "BM25", "Dense en", "Dense multi", "BM text", "BM hybrid"]
  y-axis "hit@5" 0 --> 1
  bar [0.95, 0.95, 0.825, 0.9, 0.675, 0.825]
```

## Documentation

Full site: [reyshazni.github.io/keel-kb](https://reyshazni.github.io/keel-kb/). Every page has an "Edit this page" link to its markdown file in `docs/`.

| Type | Pages |
|---|---|
| Tutorial | [Your first KB](https://reyshazni.github.io/keel-kb/tutorials/first-kb/) |
| How-to | [Add knowledge](https://reyshazni.github.io/keel-kb/how-to/add-knowledge/), [Ingest a file](https://reyshazni.github.io/keel-kb/how-to/ingest-a-file/), [Query tables with SQL](https://reyshazni.github.io/keel-kb/how-to/query-tables-with-sql/), [Add a language](https://reyshazni.github.io/keel-kb/how-to/add-a-language/), [Add a PII pack](https://reyshazni.github.io/keel-kb/how-to/add-a-pii-pack/), [Use with other agents](https://reyshazni.github.io/keel-kb/how-to/use-with-other-agents/), [Start your own KB](https://reyshazni.github.io/keel-kb/how-to/start-your-own-kb/) |
| Reference | [CLI](https://reyshazni.github.io/keel-kb/reference/cli/), [Frontmatter](https://reyshazni.github.io/keel-kb/reference/frontmatter/), [Configuration](https://reyshazni.github.io/keel-kb/reference/configuration/), [Skills](https://reyshazni.github.io/keel-kb/reference/skills/), [Graph relations](https://reyshazni.github.io/keel-kb/reference/graph-relations/) |
| Explanation | [What agent-native means](https://reyshazni.github.io/keel-kb/explanation/agent-native/), [Architecture](https://reyshazni.github.io/keel-kb/explanation/architecture/), [Why git and markdown](https://reyshazni.github.io/keel-kb/explanation/why-git-and-markdown/), [Comparison](https://reyshazni.github.io/keel-kb/explanation/comparison/), [Benchmark](https://reyshazni.github.io/keel-kb/explanation/benchmark/), [Limitations](https://reyshazni.github.io/keel-kb/explanation/limitations/) |
| Decisions | [Architecture decision records](https://reyshazni.github.io/keel-kb/adr/) |

## License and credits

MIT, see `LICENSE`. The Code of Conduct is the Contributor Covenant 2.1.
