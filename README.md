<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-light.svg">
    <img src="docs/assets/logo.svg" alt="keel-kb logo" width="96">
  </picture>
</p>

<h1 align="center">keel-kb</h1>

<p align="center">
  A knowledge base your AI agent keeps up to date, and you can still trust.<br>
  Plain markdown in git. Every answer cites the note it came from.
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
  <a href="https://reyshazni.github.io/keel-kb/concepts/why-keel-kb/">Why keel-kb</a> ·
  <a href="https://reyshazni.github.io/keel-kb/concepts/benchmark/">Benchmark</a>
</p>

---

Your agent (Claude Code, Codex, Cursor, or any agent that runs commands) reads and writes your knowledge through one small CLI. It searches, reads one section, follows links between notes, and queries spreadsheets with SQL. When it wants to change something, you see the change first.

```console
$ bin/keel search "who approves a 500 USD refund"
[67.8] sales-process-a-refund  examples/acme-kb/kb/docs/sales/process-a-refund.md
    L28: 4. If the refund is above 200 USD, ask the approver named in [[finance-approval-limits]].
[32.8] finance-approval-limits  examples/acme-kb/kb/docs/finance/approval-limits.md

$ bin/keel metric sales-net-sales --from 2026-11-01 --to 2026-12-01
value   orders
4171.0  14

$ bin/keel search "do we ship internationally"
No match in the KB. ... answer 'Not in the KB'.
```

## Why engineers pick it

- **Answers you can check.** Every claim cites a note id, numbers come from a saved SQL definition, and an empty search says "Not in the KB" instead of letting the model guess. [How it works](https://reyshazni.github.io/keel-kb/concepts/how-it-works/)
- **Your files, your git.** Markdown and the original files, nothing else. No server, no vector database, no API key in the repo. [Why keel-kb](https://reyshazni.github.io/keel-kb/concepts/why-keel-kb/)
- **Small and auditable.** The core is a stdlib Python package of about 2,100 typed lines. DuckDB is optional. CI checks every change with ruff, mypy strict, and tests. [Decisions](https://reyshazni.github.io/keel-kb/adr/)
- **Safe by default.** SQL is read-only with no file or network access, paths stay inside the KB, and a PII check blocks card numbers, IBANs, and credentials. [Sandbox ADR](https://reyshazni.github.io/keel-kb/adr/0004-sql-and-path-sandbox/)
- **Reviewed changes.** In git mode, the agent proposes a diff and you approve it. A local mode exists for personal notes. [Modes](https://reyshazni.github.io/keel-kb/concepts/how-it-works/#two-modes)
- **Measured in public.** On 8 public datasets, keel-kb ties BM25 on 5, beats it on Chinese, and loses on 2 science sets. Embeddings win on English paraphrases. All numbers have 95% intervals. [Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/)

## Not for you if

- You need a web UI for non-technical users today.
- You need search across millions of documents with per-document permissions.
- You want an LLM to write the whole knowledge base for you without review.

[Alternatives](https://reyshazni.github.io/keel-kb/concepts/alternatives/) covers what to use instead.

## Try it in a minute

```sh
git clone https://github.com/reyshazni/keel-kb.git && cd keel-kb && bin/setup
```

Or paste one prompt into your agent and let it install and walk you through it: see [Installation](https://reyshazni.github.io/keel-kb/getting-started/installation/). Needs git 2.42 or newer and Python 3.11 or newer.

## Status

Version 0.1, not yet released. The CLI and the note format are stable enough to try. Answer-quality benchmarks are still in progress, and the [benchmark page](https://reyshazni.github.io/keel-kb/concepts/benchmark/) says what is measured and what is not.

---

<p align="center">
  <b><a href="https://reyshazni.github.io/keel-kb/">Read the full documentation →</a></b><br>
  <sub>MIT licensed · <a href="CONTRIBUTING.md">Contributing</a> · <a href="SECURITY.md">Security</a> · <a href="AGENTS.md">AGENTS.md</a></sub>
</p>
