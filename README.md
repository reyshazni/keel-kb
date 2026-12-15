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
    get --> graph["keel graph<br/>steps before and after"]
    get --> nums["keel metric · keel sql<br/>DuckDB computes the number"]
    graph --> cite["Answer with citations<br/>note id + original in raw/"]
    nums --> cite
  end
  index --> search
  guard["Write guard hook: the agent cannot edit raw/,<br/>keel.yaml, or its own settings"] -.-> ingest
```

## What makes it different

| | Typical RAG chatbot | Markdown wiki for an LLM | keel-kb |
|---|---|---|---|
| Where knowledge lives | Vector database | Markdown files | Markdown in git, originals in `raw/` |
| How the agent finds a note | Embedding similarity | Reads the index, greps files | Ranked search (BM25F) with the agent's own extra keywords |
| Numbers | The model reads table text | The model sums a CSV | A defined metric runs in DuckDB, split by channel or category |
| Proof for each answer | A retrieved chunk | The page the model read | The note, its section, and the unchanged original with its sha256 |
| Secrets and personal data | Up to you | Up to you | Blocked or masked before anything is stored |
| Changes | Re-index | The agent edits files | Reviewed in a pull request. Lint and a retrieval test run in CI |
| Runs on | A server and an embedding model | Your laptop | Your laptop. No server, no account, no telemetry |

## Measured, not claimed

- Search: on 8 public datasets, keel is never significantly below plain BM25, and significantly above it on 4 languages of MIRACL (en, es, ja, zh). SciFact nDCG@10 is 0.660 against 0.652. Embeddings still win on English questions worded unlike the note. [Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/)
- Agent answers: the same 48 questions, the same model, keel against an agent with only the markdown files and an index. The benchmark page has the full results for a small KB, a KB of 1,018 notes, and a table of 100,000 orders.
- Each design decision is written down, with its cost and its sources. [Decisions](https://reyshazni.github.io/keel-kb/adr/)

## Trade-offs

- No embeddings. The agent adds the words a note would use with `--also`, so most wording gaps close. Paraphrased English questions still favor embeddings.
- No web UI. People work through an AI agent or the terminal.
- Git has no per-file read permission, so you make one KB per audience.
- macOS and Linux. Windows is not supported yet.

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
