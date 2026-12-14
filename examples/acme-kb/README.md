# Acme Bikes KB

A knowledge base that your AI agent reads and keeps current. It runs on [keel-kb](https://github.com/reyshazni/keel-kb).

Ask your agent a question in plain words. It searches these notes, reads only the section it needs, and answers with a link to the source. When you tell it something new, it shows you the change before it saves.

## Use it

1. Install keel once:

    ```sh
    uv tool install keel-kb
    ```

2. In the folder that holds this one, run `keel workspace` once. It clones the team's code repositories next to it.
3. Start Claude Code, Codex, or Antigravity in that folder. Each teammate can use a different one.
4. Ask a question, or tell the agent something to remember.

`AGENTS.md` tells the agent how to work here. A hook blocks the agent from changing original files and generated files.

## What is here

| Path | What it holds |
|---|---|
| `kb/docs/` | The notes, one markdown file per topic |
| `kb/glossary.md` | Terms and their aliases |
| `raw/` | Original files. Notes cite them. Never edited by hand |
| `inbox/` | Files waiting to be added |
| `evals/golden.jsonl` | Questions that check search |
| `keel.yaml` | Settings for this knowledge base |
| `AGENTS.local.md` | Your own rules for the agent |

## Check it

```sh
keel lint     # broken links, missing sources, personal data, stale notes
keel eval     # search still finds the right note for each test question
```

---

Built with [keel-kb](https://github.com/reyshazni/keel-kb): a knowledge base for AI agents, in plain markdown, with no vector database and no API key. [Docs](https://reyshazni.github.io/keel-kb/)
