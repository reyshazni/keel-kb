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

### Ask your agent

Paste this into Claude Code, Codex, Cursor, Gemini CLI, or any agent that can run commands:

```text
Install keel-kb for me and get it ready to use.

1. Check that git is 2.42 or newer and Python is 3.11 or newer. If one is missing or too old, tell me the exact command to install it on my system, then stop.
2. Clone https://github.com/reyshazni/keel-kb.git into a folder named keel-kb and work inside it.
3. Run bin/setup. The last line must be SETUP OK. If a line starts with SETUP FAILED, show it to me and do what it says.
4. Read AGENTS.md and follow it from now on.
5. Show me it works: answer "How much is a tune-up?" from the demo KB, with its source.
6. Ask me whether I want my own KB in local mode (personal notes on this device, no git) or git mode (shared, every change reviewed). Then set it up with https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/.
```

### Manual

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
bin/setup
```

The last line is `SETUP OK`. Then open your agent in the folder and ask something, or run the commands yourself:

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
