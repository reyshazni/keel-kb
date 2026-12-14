# Use other agents

Any agent that can run a shell command works with keel-kb. It needs two things in your KB folder: [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/keel/assets/AGENTS.md), which `keel init` writes, and the `keel` command.

| Agent | Setup |
|---|---|
| Claude Code | None. It reads `CLAUDE.md`, which imports `AGENTS.md` and `AGENTS.local.md`, and loads the skills in `.claude/skills/` |
| Codex CLI | None. It reads `AGENTS.md` |
| Cursor, Gemini CLI, Aider, others | Tell it once: "Read AGENTS.md and AGENTS.local.md, and follow the answer protocol" |

To add knowledge with an agent other than Claude Code, tell it: "Follow .claude/skills/kb-add/SKILL.md". The skill is plain markdown with commands.

Allow the agent to run `keel`. In Claude Code, the `keel hook pre-tool` hook in `.claude/settings.json` blocks writes to `raw/`, caches, generated files, and files keel manages. Other agents have no such hook, so `keel lint` still checks the `raw/` hashes. Do not let it edit `raw/`, `data/`, `.index/`, or the generated `INDEX.md` files. `.claude/settings.json` shows these rules for Claude Code.

Test it with two questions:

| Question | Expected answer |
|---|---|
| "When must the day report reach the finance lead?" | By 18:30 (finance-close-the-day) |
| "Do we ship internationally?" | Not in the KB |
