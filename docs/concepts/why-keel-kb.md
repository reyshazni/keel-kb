# Philosophy

keel-kb is a knowledge base that an AI agent can keep up to date and that you can still trust. Your agent does the reading, the searching, and the bookkeeping. You decide what is true. Every answer points to the doc that proves it.

A keel keeps a boat on course and upright. keel-kb does the same for an agent: it keeps answers tied to sources and keeps changes under review.

```mermaid
flowchart LR
  subgraph You
    C[Curate sources]
    A[Approve changes]
  end
  subgraph Agent[Your agent]
    S[Search and read]
    W[Write and link docs]
  end
  subgraph Files[Files in git]
    R[(raw/ originals)]
    K[(kb/ docs)]
  end
  C --> R
  R --> W
  W -->|diff| A
  A -->|commit| K
  K --> S
  S -->|answer + doc ids| You
```

## Six principles

### 1. Files over apps

Your knowledge is a folder of markdown files in git. Any editor, any agent, and any future tool can read it. keel-kb is a small CLI on top of that folder. If keel-kb disappears, your knowledge does not.

This follows Steph Ango's "file over app": "if you want to create digital artifacts that last, they must be files you can control, in formats that are easy to retrieve and read" ([source](https://stephango.com/file-over-app)).

### 2. The agent thinks, the KB does not

keel-kb holds no LLM, no embeddings, and no API key. Your agent (Claude Code, Gemini CLI, Codex, or Antigravity) runs plain commands: search, read a section, follow a link, run a query. It decides the next step from the output.

The team behind Claude Code made the same call for code: "Early versions of Claude Code used RAG + a local vector db, but we found pretty quickly that agentic search generally works better" ([Boris Cherny](https://x.com/bcherny/status/2017824286489383315)). keel-kb applies that idea to knowledge.

### 3. Every answer is grounded

An answer without a source is a guess. So:

- Every claim cites a doc id, such as `(sales-process-a-refund)`.
- Numbers come from a SQL query over the original file, never from text the LLM read and retyped.
- When nothing matches, the answer is "Not in the KB". A wrong answer with a confident tone is the worst outcome.

### 4. Knowledge compounds, under review

Andrej Karpathy's LLM wiki pattern showed the key idea: knowledge is "compiled once and then kept current, not re-derived on every query" ([source](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)). keel-kb keeps that idea and adds two guards:

- Originals in `raw/` never change. Every doc lists the sources it came from, so anyone can check it.
- In `git` mode, the agent proposes every change as a diff, and a human approves it before the commit. In `local` mode, for personal notes, the agent saves directly and says what it changed. In both modes, a conflict with an existing note stops and asks.

| | LLM wiki pattern | keel-kb |
|---|---|---|
| Who writes the docs | The LLM, often alone | The agent proposes, a human approves |
| What an answer comes from | Wiki pages the LLM wrote | Source docs, cited by id, with the originals kept |
| How numbers are answered | Read from pages | SQL over the original file |
| How the KB is checked | The LLM lints it | Deterministic lint, PII scan, and retrieval eval in CI |

### 5. Measure, then decide

Search is deterministic: the same question gives the same ranking on every run. `keel eval` measures retrieval with zero LLM tokens. The [benchmark](benchmark.md) compares keel-kb with other tools on the same questions and publishes its limits.

A new engine, such as hybrid search with embeddings, joins only when the benchmark shows that it improves accuracy on real questions.

### 6. Small on purpose

The core is a small stdlib Python package and a shell script. There is no server, no database to run, and no account. DuckDB and file converters are optional. Every feature has to earn its place in the code, and the rest stays out.

## Who it is for

| Use | Example |
|---|---|
| Personal | Research notes, a reading log, a hobby, a trip plan |
| Team | Runbooks, decisions, onboarding, how the team works |
| Project | The knowledge behind a codebase, a club, a household, or a course |

The demo, which `keel init --demo` copies, is a small team: a fictional bike shop with 12 people.

## Non-goals

keel-kb does not try to be these, and will not:

| Not | Use instead |
|---|---|
| A note-taking app with a UI | Obsidian, Logseq. They open a keel-kb folder fine |
| A chatbot or an LLM provider | Your own agent |
| A RAG platform for millions of documents | Onyx, RAGFlow, or another search platform |
| A permissions system with per-document access | One repo per audience, or a platform with ACLs |
| A sync or collaboration service | Git and your git host |
| A place for live data or secrets | The system that owns the data, linked by a pointer card |
