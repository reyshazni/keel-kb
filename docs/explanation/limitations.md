# Limitations: when not to use keel-kb

```mermaid
flowchart TD
  Q{Your situation} -->|many editors without an agent or terminal| NO1[Use a wiki]
  Q -->|thousands of docs, many paraphrased questions| NO2[Add qmd or embeddings behind bin/keel search, or use another tool]
  Q -->|per-document read permissions| NO3[Use a system with access control, or one repo per audience]
  Q -->|live operational data| NO4[Keep it in its system, add a pointer card]
  Q -->|a small team, reviewed rules, agents| YES[keel-kb fits]
```

| Limit | Effect | What reduces it |
|---|---|---|
| No web UI | People work through an agent or a terminal | An agent session for each person |
| Keyword search | Misses paraphrases. The benchmark shows 75% hit@5 on paraphrased questions | Glossary aliases, better titles and summaries, or qmd behind `search` |
| Git discipline | Non-technical staff cannot commit alone | Agents run the skills and show the diff |
| Scale | Tested on a small KB only. Search reads candidate files on every call | ripgrep prefilter. Add an index such as SQLite FTS5 when the KB grows |
| Skills are Claude Code first | Other agents get [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md), not automatic skill loading | Agents that support the Agent Skills format, or reading `SKILL.md` by hand |
| Regex PII detection | Finds common formats only | PII packs per country, human review of every diff |
| Git has no per-file read permission | Everyone with the repo reads every doc | One repo per audience. `restricted` content never enters the repo |
| No answer track in the benchmark yet | Answer quality against OpenKB and others is not measured yet | Track B in [How we evaluate keel-kb against other tools](benchmark.md) |
