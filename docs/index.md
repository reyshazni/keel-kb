# keel-kb

A company knowledge base in plain markdown and git. People and AI agents use it together. Every answer links to the doc that proves it.

```mermaid
flowchart LR
  P[People] -->|ask, tell a rule, share a file| AG["Your AI agent<br/>Claude Code, Codex, Cursor..."]
  AG -->|runs commands| CLI[bin/keel]
  CLI -->|search, read, graph| KB[("kb/<br/>markdown docs<br/>in git")]
  CLI -->|ingest, capture| RAW[("raw/<br/>original files<br/>in git, never edited")]
  RAW -->|rebuilt by bin/keel index| DB[("data/kb.duckdb<br/>local cache, not in git")]
  CLI -->|read-only SQL| DB
  AG -->|change as a diff| H{Human approves?}
  H -->|yes: commit| KB
  AG -->|answer + doc ids| P
```

## Start here

| You want to | Read |
|---|---|
| Try it in 10 minutes | [Tutorial: your first answered question](tutorials/first-kb.md) |
| Do one task | [How-to guides](how-to/add-knowledge.md): add knowledge, ingest a file, query tables, add a language, add a PII pack, use other agents, start your own KB |
| Look up a command, field, or setting | [Reference](reference/cli.md): CLI, frontmatter, configuration, skills, graph relations |
| Understand why it works this way | [Explanation](explanation/agent-native.md): agent-native, architecture, git and markdown, comparison, benchmark, limitations |
| See the decisions | [Architecture decision records](adr/index.md) |

## Quickstart

Needs git 2.42 or newer and Python 3.9 or newer.

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
bin/setup
bin/keel search "refund"
```

Then open your agent in the folder and ask a question.
