<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-light.svg">
    <img src="docs/assets/logo.svg" alt="keel-kb logo" width="120">
  </picture>
</p>

# keel-kb

A knowledge base your AI agent keeps up to date, and you can still trust. Every answer links to the doc that proves it.

[![kb-checks](https://github.com/reyshazni/keel-kb/actions/workflows/kb-checks.yml/badge.svg)](https://github.com/reyshazni/keel-kb/actions/workflows/kb-checks.yml) [![docs](https://github.com/reyshazni/keel-kb/actions/workflows/docs.yml/badge.svg)](https://reyshazni.github.io/keel-kb/) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[Documentation](https://reyshazni.github.io/keel-kb/)** · [First steps](https://reyshazni.github.io/keel-kb/getting-started/first-steps/) · [Why keel-kb](https://reyshazni.github.io/keel-kb/concepts/why-keel-kb/) · [Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/)

```mermaid
flowchart LR
  Y[You] -->|ask or tell| AG[Your AI agent]
  AG -->|bin/keel| KB[(Notes in plain files)]
  KB -->|answer + source| Y
  AG -->|proposed change| OK{You approve?}
  OK -->|yes| KB
```

## Highlights

- **Talk, do not file.** Ask a question or state a fact in chat. Your agent finds the answer or updates the right note.
- **Answers with sources.** Every answer cites the note it came from. If the KB does not know, it says "Not in the KB".
- **You stay in control.** On your own device, the agent saves notes and tells you what changed. For a team, it shows each change in git and saves only after your yes. Conflicts always stop and ask.
- **Your files, forever.** Notes are plain markdown in git. Any editor opens them. No account, no server, no lock-in.
- **Exact numbers.** Spreadsheets stay as they are. Questions about numbers run a query, so nothing is misread or retyped.
- **Any agent.** Claude Code, Codex, Cursor, or another agent that can run a command.

## What it looks like

| You say | You get |
|---|---|
| "How much is a tune-up?" | "79 USD, parts extra. (operations-do-a-tune-up)" |
| "¿Cuánto cuesta una puesta a punto?" | The same answer, in Spanish |
| "How much were sales in November?" | "Gross or net? Gross counts refunded orders." Then: "Net sales: 4,171 USD (sales-net-sales)", from the saved definition, run on the spreadsheet |
| "Do we ship abroad?" | "Not in the KB." |
| "From January, refunds above 500 USD need the owner." | The agent finds the old rule, asks which is right, shows the change, and saves it after you agree |

These come from the demo KB in `examples/acme-kb`, a fictional 12-person bike shop.

## Install

Needs git 2.42 or newer and Python 3.11 or newer, on macOS or Linux.

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
bin/setup
```

Then open your agent in the folder and ask something. Or run the commands yourself:

```sh
bin/keel search "refund"
bin/keel get sales-process-a-refund --section Steps
bin/keel sql "select channel, sum(total_usd) from orders group by 1"
```

## How it compares

| | keel-kb | LLM wiki tools (OpenKB, Karpathy pattern) | RAG platforms |
|---|---|---|---|
| Who writes notes | Your agent proposes, you approve | The LLM | You upload files |
| Answers come from | Source notes, cited by id | LLM-written pages | Retrieved chunks |
| Numbers | SQL on the original file | Read from text | Read from text |
| Runs its own LLM | No, your agent brings one | Yes | Yes |

Search is benchmarked against BM25, two embedding models, and Basic Memory: it ties BM25 on finding the right note, and trails on loosely worded questions. Answer accuracy is not measured yet. See [Benchmark](https://reyshazni.github.io/keel-kb/concepts/benchmark/) and [Alternatives](https://reyshazni.github.io/keel-kb/concepts/alternatives/).

## Documentation

| Section | For |
|---|---|
| [Getting started](https://reyshazni.github.io/keel-kb/getting-started/installation/) | Install and ask your first question |
| [Guides](https://reyshazni.github.io/keel-kb/guides/ask-questions/) | Ask, add knowledge, start your own KB, use other agents, customize |
| [Concepts](https://reyshazni.github.io/keel-kb/concepts/why-keel-kb/) | Why it exists, how it works, benchmark, alternatives |
| [Reference](https://reyshazni.github.io/keel-kb/reference/cli/) | CLI, doc format, configuration, skills, decisions |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Agents start with [AGENTS.md](AGENTS.md).

## License

MIT. See [LICENSE](LICENSE).
