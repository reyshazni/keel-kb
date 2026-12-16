# keel-kb

A knowledge base your AI agent keeps up to date, and you can still trust. Every answer cites the note and the original it came from.

```mermaid
flowchart LR
  subgraph ingest["1. Ingest: keep the original, check it, file it"]
    direction TB
    src["File, chat, or old wiki<br/>keel ingest · capture · import"] --> mask{"Masking gate<br/>secrets, cards, national IDs"}
    mask -- "block" --> refused["Refused<br/>a secret goes to the keychain"]
    mask -- "pass or mask" --> raw["raw/: the original, never edited<br/>sha256 in raw/MANIFEST.csv"]
    raw -- "CSV, Excel" --> table["DuckDB table<br/>+ data-dictionary card"]
    raw -- "PDF, Word, text" --> draft["Markdown draft in inbox/"]
    draft --> note["Agent writes a note in kb/docs/domain/<br/>owner, review date, sources, footnotes to raw/"]
    table --> note
    note --> lint["keel lint<br/>fields, links, citations, sha256, masking"]
    lint --> review["git mode: keel propose, pull request, CI, review<br/>local mode: saved directly"]
    review --> index["keel index<br/>BM25F search index, index.md, link graph"]
  end
  subgraph answer["2. Answer: search, read, compute, cite"]
    direction TB
    q["Question, any language"] --> search["keel search 'question' --also 'other words'<br/>FTS5 candidates, BM25F per field,<br/>lists merged by reciprocal rank fusion"]
    search --> strong{"Strong hit?"}
    strong -- "no" --> none["Read index.md first<br/>then answer: Not in the KB"]
    strong -- "yes" --> get["keel get<br/>read one section"]
    get --> walk["keel graph<br/>steps before and after"]
    get --> nums["keel metric · keel sql<br/>DuckDB computes the number"]
    walk --> cite["Answer with citations<br/>note id + original in raw/"]
    nums --> cite
  end
  index --> search
  guard["Write guard hook: the agent cannot edit raw/,<br/>keel.yaml, or its own settings"] -.-> ingest
```

## Start here

| You are | Read |
|---|---|
| Trying it for the first time | [Installation](getting-started/installation.md), then [First steps](getting-started/first-steps.md) |
| Asking questions or adding knowledge through your agent | [Ask questions](guides/ask-questions.md) and [Add knowledge](guides/add-knowledge.md) |
| Setting up a KB for a team | [Create or join a KB](guides/start-your-own-kb.md), then [Organize your KB](guides/organize-your-kb.md) |
| Deciding whether to adopt it | [How it works](concepts/how-it-works.md) and [Benchmark](concepts/benchmark.md) |
| Looking up a command, field, or setting | [CLI](reference/cli.md), [Note format](reference/doc-format.md), [Configuration](reference/configuration.md) |

## What it looks like

| You say | You get |
|---|---|
| "How much is a tune-up?" | "79 USD, parts extra." with a link to `operations-do-a-tune-up` |
| "¿Cuánto cuesta una puesta a punto?" | The same answer, in Spanish |
| "How much were store sales in November?" | "2,288 USD", from the saved net sales metric, split by channel and computed in DuckDB |
| "Do we ship abroad?" | "Not in the KB." |
| "From January, refunds above 500 USD need the owner." | The agent finds the old rule, asks which is right, shows the change, and saves it after you agree |

These come from the demo KB, a fictional 12-person bike shop.

`keel graph view` draws the KB on a live page in your browser. Each gap has a prompt to copy to your agent. See [See the graph](guides/organize-your-kb.md#see-the-graph).

![keel graph view: the demo KB drawn as a graph, colored by domain, with missing notes as dashed circles](assets/graph-view-light.png)

## Try it

```sh
uv tool install keel-kb
keel init acme-demo --demo
cd acme-demo
claude          # or codex, or agy
```

Then ask: `How much is a tune-up?`
