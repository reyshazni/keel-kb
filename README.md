<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-light.svg">
    <img src="docs/assets/logo.svg" alt="keel-kb logo" width="96">
  </picture>
</p>

<h1 align="center">keel-kb</h1>

<p align="center">
  A knowledge base your AI agent keeps up to date, and you can still trust.<br>
  Plain markdown in git. Every answer cites the note and the original it came from.
</p>

<p align="center">
  <a href="https://github.com/reyshazni/keel-kb/actions/workflows/kb-checks.yml"><img src="https://github.com/reyshazni/keel-kb/actions/workflows/kb-checks.yml/badge.svg" alt="kb-checks"></a>
  <a href="https://reyshazni.github.io/keel-kb/"><img src="https://github.com/reyshazni/keel-kb/actions/workflows/docs.yml/badge.svg" alt="docs"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">
  <b><a href="https://reyshazni.github.io/keel-kb/">Documentation</a></b> ·
  <a href="https://reyshazni.github.io/keel-kb/getting-started/installation/">Install</a> ·
  <a href="https://reyshazni.github.io/keel-kb/concepts/how-it-works/">How it works</a> ·
  <a href="https://reyshazni.github.io/keel-kb/concepts/benchmark/">Benchmark</a>
</p>

---

Your agent (Claude Code, Codex, or Antigravity) reads and writes your team's knowledge through one small CLI. keel stores each original unchanged, checks it for secrets, and turns it into notes and tables. Your agent then searches, reads one section, computes numbers in SQL, and cites its sources. You review every change, as you review code.

## See your KB

`keel graph view` draws every note on a live page in your browser. A dashed circle is a note that other notes link to, but that nobody wrote yet. Click it to copy a prompt for your agent.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/graph-view-dark.png">
    <img src="docs/assets/graph-view-light.png" alt="keel graph view: the demo KB drawn as a graph, colored by domain, with missing notes as dashed circles" width="900">
  </picture>
</p>

## How it works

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

## How it differs

| | Typical RAG system | Plain markdown wiki | keel-kb |
|---|---|---|---|
| Notes stored as | Chunks in a vector database | Markdown files | Markdown files |
| Finding a note | Embedding similarity | The agent reads the index and greps | Ranked search (BM25F), with extra keywords the agent adds |
| Numbers | The model reads retrieved table text | The agent reads or scripts the CSV itself | Metrics defined once and run in DuckDB |
| Secrets and personal data | Depends on the pipeline | Not checked | Checked on ingest and in lint, then blocked or masked |
| Agent writes | Usually none, the pipeline re-embeds | Saved directly | git mode: a diff you review. local mode: saved directly |
| What you run | A vector database and an embedding model | Nothing | A Python CLI, `keel-kb` |

## Measured, not claimed

- Every answer correct on a 1,000-page KB (104 of 104), in ~51% fewer steps and at ~8% lower cost than plain markdown with an index.
- A cited source on every answer.
- ~16% better search than BM25 across 5 languages, and ~43% better on Chinese.

[Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/) · [Decisions](https://reyshazni.github.io/keel-kb/adr/)

## Good to know

- No vector database and no embedding model. The agent adds the words a note would use with `--also`.
- People work through their AI agent or the terminal.
- One KB per audience, because git shares a whole repository.
- Runs on macOS and Linux.

## Try it in a minute

```sh
uv tool install keel-kb
keel init acme-demo --demo && cd acme-demo
claude          # or codex, or agy. Then ask: How much is a tune-up?
```

- New to the terminal: [Installation](https://reyshazni.github.io/keel-kb/getting-started/installation/) walks through every step. It needs [uv](https://docs.astral.sh/uv/).
- Your own KB, or your team's: [Create or join a KB](https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/).
- Upgrades never touch your notes: run `uv tool upgrade keel-kb`, then `keel upgrade` in each KB.
- Something wrong: run `keel doctor --copy` and paste the report into an issue.

## Status

keel-kb is on PyPI and releases come often. Before 1.0, a minor version can change the note format or `keel.yaml`. The [changelog](CHANGELOG.md) lists the upgrade steps first, and `keel migrate` rewrites old settings.

---

<p align="center">
  <b><a href="https://reyshazni.github.io/keel-kb/">Read the full documentation →</a></b><br>
  <sub>MIT licensed · <a href="CONTRIBUTING.md">Contributing</a> · <a href="SECURITY.md">Security</a> · <a href="AGENTS.md">AGENTS.md</a> (for contributors)</sub>
</p>
