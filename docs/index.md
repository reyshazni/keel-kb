# keel-kb

A knowledge base your AI agent keeps up to date, and you can still trust. Every answer links to the doc that proves it.

```mermaid
flowchart LR
  Y[You] -->|ask or tell| AG[Your AI agent]
  AG -->|keel| KB[(Notes in plain files)]
  KB -->|answer + source| Y
  AG -->|proposed change| OK{You approve?}
  OK -->|yes| KB
```

## What it does

You ask your agent a question, or tell it a fact. The agent answers from your notes, or updates the right note. Notes are plain markdown, in git for a team.

## What you can rely on

- Every answer cites the note it came from. If the KB does not know, the agent says "Not in the KB".
- Numbers come from a saved definition, run on the spreadsheet itself.
- Your original files stay unchanged, and keel detects any change to them.
- Passwords, keys, and card numbers are blocked before they are stored.
- For a team, each change is shown in git and saved only after a yes. Conflicts always stop and ask.
- Notes are plain files. Any editor opens them. No account, no server, no lock-in.
- It works with Claude Code, Codex, and Antigravity.

## Trade-offs

- Search uses words, not meaning, so a question worded very differently from the note can miss. The glossary and the agent's check of the index help.
- There is no web page. You work through your AI agent.
- Anyone who can read the KB can read all of it. Make one KB per audience.

## What it looks like

| You say | You get |
|---|---|
| "How much is a tune-up?" | "79 USD, parts extra. (operations-do-a-tune-up)" |
| "¿Cuánto cuesta una puesta a punto?" | The same answer, in Spanish |
| "How much were sales in November?" | "Gross or net? Gross counts refunded orders." Then: "Net sales: 4,171 USD (sales-net-sales)", from the saved definition, run on the spreadsheet |
| "Do we ship abroad?" | "Not in the KB." |
| "From January, refunds above 500 USD need the owner." | The agent finds the old rule, asks which is right, shows the change, and saves it after you agree |

These come from the demo KB, a fictional 12-person bike shop.

## Install

```sh
uv tool install keel-kb
keel init acme-demo --demo
cd acme-demo
claude          # or codex, or agy
```

Then ask: `How much is a tune-up?`

New to the terminal, or no agent yet? [Installation](getting-started/installation.md) walks through every step, from opening a terminal to the first answer.

## Learn more

| Next | Page |
|---|---|
| Try it in 10 minutes | [First steps](getting-started/first-steps.md) |
| Do a specific task | [Guides](guides/ask-questions.md) |
| Understand the design | [Why keel-kb](concepts/why-keel-kb.md) |
| Look up a command or field | [Reference](reference/cli.md) |
