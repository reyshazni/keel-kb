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

## What it does

keel-kb keeps team knowledge as markdown in git. Your AI agent answers from it and proposes changes to it. People review those changes the way they review code.

## What you can rely on

- Answers cite the note they come from. If nothing matches, the agent says "Not in the KB" instead of guessing. [How it works](https://reyshazni.github.io/keel-kb/concepts/how-it-works/)
- Numbers come from a saved definition run on the original spreadsheet, not from the model reading a table.
- Originals are stored unchanged with a SHA-256 hash, and lint fails if one changes. A write guard keeps the agent away from them and from its own settings.
- A PII and secret check runs before anything is stored. Secrets point to the OS keychain instead.
- In git mode, every change goes through review, and CI runs lint and a retrieval test on each pull request.
- keel has no server, no account, and no telemetry. It uses the network only through git, for `keel sync` and `keel workspace`, and the optional PDF converter downloads its models once. Your agent's model provider sees what the agent reads, as with any coding agent.
- Each design decision is written down, with its cost. [Decisions](https://reyshazni.github.io/keel-kb/adr/)

## Trade-offs

- Keyword search, not embeddings. It ties or beats BM25 on 7 of 8 public datasets, and embeddings still win on English questions worded unlike the note. [Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/)
- No web UI. People work through an AI agent or the terminal.
- Git has no per-file read permission, so you make one KB per audience.
- Built for thousands of notes. Past about 10,000, search gets slow.
- macOS and Linux. Windows is not supported yet.

[Alternatives](https://reyshazni.github.io/keel-kb/concepts/alternatives/) compares it with other tools.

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
