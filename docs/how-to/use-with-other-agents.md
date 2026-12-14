# How to use keel-kb with other agents

```mermaid
flowchart LR
  CC[Claude Code] -->|CLAUDE.md imports| AG[AGENTS.md]
  O[Codex, Cursor, Gemini CLI, Aider, others] -->|read| AG
  AG --> CLI[bin/keel]
  CC -->|skills| SK[.claude/skills]
  O -.->|read SKILL.md by hand| SK
```

Every agent needs only two things: [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) and a shell that runs `bin/keel`.

1. Run `bin/setup` in the repo.
2. Open your agent in the repo root.
3. If the agent does not load [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) by itself, tell it: "Read AGENTS.md and follow the answer protocol."
4. Ask a question. Make sure that the answer cites doc ids, for example `(finance-close-the-day)`.
5. To add knowledge, tell the agent: "Follow .claude/skills/kb-add/SKILL.md." The skill is plain markdown with shell commands.
6. Give the agent permission to run `bin/keel` commands. Do not give it write access to `raw/`, `data/`, `.index/`, or the generated index files. `.claude/settings.json` shows the rules for Claude Code.

Test the setup with these two questions:

| Question | Expected answer |
|---|---|
| "When must the day report reach the finance lead?" | By 18:30 `(finance-close-the-day)` |
| "Do we ship internationally?" | Not in the KB |
