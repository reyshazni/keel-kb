# Changelog

## 0.0.1 (2026-12-14)

First release. keel-kb is a knowledge base in plain markdown that your AI agent reads and keeps current, with one CLI, `keel`.

- Agents: Claude Code, Codex, and Antigravity. `keel init` writes each agent's instructions, skills, and a write guard that keeps the agent away from originals, caches, and its own settings.
- Ask: `keel search` (BM25 with IDF), `keel get` by section, `keel graph`, and `keel sql` and `keel metric` for numbers from spreadsheets. Every answer cites the note it came from.
- Add: `keel ingest` for files, `keel capture` for chat text, and `keel import` for an existing markdown wiki. Originals stay unchanged in `raw/`, with a hash.
- Check: `keel lint` for links, sources, provenance, and PII. `keel eval` checks search quality. CI runs both on every pull request in git mode.
- Teams: `keel workspace` makes one folder for the KB and the team's code repositories, and `keel propose` sends knowledge changes for review.
- Safety: PII and secret rules that block, mask, or warn. keel never overwrites files it did not write.
