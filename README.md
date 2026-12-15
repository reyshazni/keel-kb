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

Your agent (Claude Code, Codex, or Antigravity) reads and writes your knowledge through one small CLI. It searches, reads one section, follows links between notes, and queries spreadsheets with SQL. When it wants to change something, you see the change first.

```console
$ keel search "who approves a 500 USD refund"
[32.9] sales-process-a-refund  kb/docs/sales/sales-process-a-refund.md
    Process a refund above the approval limit : How sales staff process a refund, and who approves refunds above 200 USD.
    L28 [Steps]: 4. If the refund is above 200 USD, ask the approver named in [[finance-approval-limits]].
[17.6] finance-approval-limits  kb/docs/finance/finance-approval-limits.md
...

$ keel metric sales-net-sales --from 2026-11-01 --to 2026-12-01
# metric sales-net-sales (Net sales), unit: USD, engine: keel-sql
...
value   orders
4171.0  14

$ keel search "do we ship internationally"
No match in the KB. ... answer 'Not in the KB'.
```

## Why engineers pick it

- **Answers you can check.** Every claim cites a note id, numbers come from a saved SQL definition, and an empty search says "Not in the KB" instead of letting the model guess. [How it works](https://reyshazni.github.io/keel-kb/concepts/how-it-works/)
- **Your files, your git.** Markdown and the original files, nothing else. No server, no vector database, no API key in the repo. [Why keel-kb](https://reyshazni.github.io/keel-kb/concepts/why-keel-kb/)
- **Small and auditable.** The core is a Python package of about 4,000 typed lines, with DuckDB as its one dependency. CI checks every change with ruff, mypy strict, and tests. [Decisions](https://reyshazni.github.io/keel-kb/adr/)
- **Safe by default.** SQL is read-only with no file or network access, paths stay inside the KB, and a PII check blocks card numbers, IBANs, and credentials. [Sandbox ADR](https://reyshazni.github.io/keel-kb/adr/0004-sql-and-path-sandbox/)
- **Reviewed changes.** In git mode, the agent proposes a diff and you approve it. A local mode exists for personal notes. [Modes](https://reyshazni.github.io/keel-kb/concepts/how-it-works/#two-modes)
- **Measured in public.** On 8 public datasets, keel-kb ties or beats BM25 on 7 and loses on 1 science set. Embeddings win on English paraphrases. All numbers have 95% intervals. [Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/)

## Not for you if

- You need a web UI for non-technical users today.
- You need search across millions of documents with per-document permissions.
- You want an LLM to write the whole knowledge base for you without review.

[Alternatives](https://reyshazni.github.io/keel-kb/concepts/alternatives/) covers what to use instead.

## Try it in a minute

```sh
uv tool install keel-kb
keel init acme-demo --demo && cd acme-demo
claude          # or codex, or agy. Then ask: How much is a tune-up?
```

- New to the terminal: [Installation](https://reyshazni.github.io/keel-kb/getting-started/installation/) walks through every step. Needs [uv](https://docs.astral.sh/uv/).
- Your own KB, or join your team's: [Create or join a KB](https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/).
- Upgrades never touch your notes: `uv tool upgrade keel-kb`, then `keel upgrade`.

## Status

keel-kb is on PyPI and new releases come often. Before 1.0, a minor version can change the note format, and the [changelog](CHANGELOG.md) lists the upgrade steps first. The CLI and the note format are stable enough to try. The [benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/) measures retrieval only.

---

<p align="center">
  <b><a href="https://reyshazni.github.io/keel-kb/">Read the full documentation →</a></b><br>
  <sub>MIT licensed · <a href="CONTRIBUTING.md">Contributing</a> · <a href="SECURITY.md">Security</a> · <a href="AGENTS.md">AGENTS.md</a> (for contributors)</sub>
</p>
