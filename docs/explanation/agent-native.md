# What "agent-native" means

```mermaid
flowchart LR
  subgraph A[Pattern A: agent-native, keel-kb]
    U1[User] --> AG[User's own agent: Claude Code, Codex, Cursor, others]
    AG -->|search, get, graph, sql| CLI[bin/keel]
    CLI --> F[(Markdown files in git)]
    AG -->|answer + doc ids| U1
  end
  subgraph B[Pattern B: the app calls the LLM]
    U2[User] --> APP[KB app: web UI]
    APP -->|top-k chunks| VDB[(Vector index)]
    APP -->|prompt + chunks| LLM[LLM API set in the app]
    APP -->|answer| U2
  end
```

A knowledge base is agent-native when it holds no LLM of its own. It stores knowledge as plain files and gives a CLI that any agent can run. The user's agent does the reasoning. It decides what to search, which section to read, which relation to follow, and when to run SQL.

In the other pattern, the app holds the LLM. The app chunks the documents, embeds them, retrieves the top chunks, and calls an LLM API that is set in the app.

| | A. Agent-native | B. App calls the LLM |
|---|---|---|
| Examples | keel-kb, the Karpathy LLM wiki pattern | OpenKB, Onyx, RAGFlow, Dify, AnythingLLM |
| Where the LLM lives | In the user's agent | In the app |
| API key in the KB | None | One per app |
| How it answers | Many small steps: search, read one section, follow the graph, query a table, search again | Mostly one step: retrieve the top chunks, then generate |
| Source of the answer | The doc itself, cited by id | Chunks of the doc, or an LLM summary of it |
| Users | People who work with an agent or a terminal | Anyone with a browser |
| Read permissions | Per repo (git) | Per document or group in enterprise tools |
| Change control | Git diff, review, human approval | Admin panel, audit log |
| Cost per question | Higher: several tool calls | Lower: one call |
| Speed | Slower | Faster |
| Scale | Small to medium | Large |

## Why keel-kb is agent-native

keel-kb ranks two things above speed and cost: the answer is correct, and it links to the doc that proves it.

- The agent reads the source doc, not a chunk or a summary, so it can copy numbers exactly.
- Numbers in tables come from `bin/keel sql`, not from text the LLM read.
- Every answer cites doc ids. The answer contract in [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) forbids a claim without a citation.
- When search finds nothing, the agent says "Not in the KB" instead of filling the gap.
- Multi-step questions follow typed relations in the graph, so each step has its own source.

The benchmark measures these claims. See [How we evaluate keel-kb against other tools](benchmark.md). Its headline metrics are answer accuracy and citation accuracy.

## When pattern B is the better choice

- Most users do not use an agent or a terminal.
- You need permissions per document or per group.
- The KB has many thousands of documents from many systems.
- Cost and speed per question matter more than exact numbers.

## The two patterns combine

- A pattern B app can call `bin/keel` as a tool, for example through an MCP server that wraps the CLI.
- An agent can use the retrieval API of a pattern B tool as one more tool, next to `bin/keel`.

## What "agent" means here

An agent is an LLM that runs tools in a loop: it calls a command, reads the output, and decides the next step. Claude Code, Codex CLI, Cursor, Gemini CLI, and Aider are agents. Any agent that can read [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) and run a shell command can use keel-kb. See [How to use keel-kb with other agents](../how-to/use-with-other-agents.md).
