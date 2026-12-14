# keel-kb

A knowledge base your AI agent keeps up to date, and you can still trust. Every answer links to the doc that proves it.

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

These come from the demo KB, a fictional 12-person bike shop.

## Install

=== "Ask your agent"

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

=== "Manual"

    ```sh
    git clone https://github.com/reyshazni/keel-kb.git
    cd keel-kb
    bin/setup
    ```

    The last line is `SETUP OK`. Then open your agent in the `keel-kb` folder and ask a question.

See [Installation](getting-started/installation.md) for what you need and what setup does.

## Learn more

| Next | Page |
|---|---|
| Try it in 10 minutes | [First steps](getting-started/first-steps.md) |
| Do a specific task | [Guides](guides/ask-questions.md) |
| Understand the design | [Why keel-kb](concepts/why-keel-kb.md) |
| Look up a command or field | [Reference](reference/cli.md) |
