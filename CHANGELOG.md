# Changelog

## 0.0.4 (2026-12-15)

- `keel doctor` checks your install, KB, each agent's write guard (on a test write to `raw/`), the team folder, index, lint, eval, and git, all offline, with a fix for each problem. The report leaves out names, paths, the remote URL, and note content, so you can send it as it is. `--copy` copies it to the clipboard.
- `keel sync` (git mode) merges the team's latest KB into your branch. A conflict in a generated file, such as `kb/index.md`, is rebuilt with `keel index`. A conflict in a note stops with both versions shown, then `keel sync --continue` or `--abort`. When your proposal branch is merged, also by squash, it switches back to `main`. `AGENTS.md` tells the agent to run it at the start of each session.
- `.gitattributes` marks `raw/MANIFEST.csv` as `merge=union`, so two people who add a file both keep their row. `keel init` writes it, and `keel upgrade` adds it to an existing KB.
- The kb-add skill uses `keel propose` when the KB has a remote, and a plain commit when it has none. The agent never pushes, force-pushes, or merges a pull request unless you ask.
- `keel propose --summary "refund limit changed from 200 to 300 USD, source: memo X"` adds one plain line per change to the commit, and `gh pr create --fill` makes it the pull request text. A reviewer can approve without reading the diff. The kb-add skill tells the agent to write it.
- `keel propose` stops before it makes the branch when git cannot tell who you are, and shows the two commands to set them. Before, the commit failed and left you on the new branch.
- `keel capture --author`, `keel import --owner`, and the glossary owner from `keel init` default to your git `user.name`, else your login name, else `unknown`. Before, they used `$USER`.
- `keel capture` writes the title, author, and `--via` on one line each, so a line break in them can no longer add a frontmatter key.
- Answer rules in `AGENTS.md`: read a short note whole, open up to 3 notes, use `keel sql` when the question names a filter that the metric lacks, and before "Not in the KB", read the index, and for a count, total, or ranking, try `keel sql`. On the 48 questions of `bench/answers.py`, keel went from 43 to 45 correct. An agent that reads only `index.md` scored 48 on this 18-note demo.
- kb-capture also runs when a discussion agrees on a list of open questions or blockers.
- `keel new` without `--domain` lists the domains. `keel workspace --check` prints one line when nothing changes. `keel eval` says what a valid question line needs. Lint shows a code block in backticks, so a quote in it no longer breaks the message.
- Docs: the benchmark uses the current engine, with the BM25 index. The write guard is described as a guardrail, not a sandbox. `bench/answers.py` measures answers end to end.

## 0.0.3 (2026-12-14)

- Breaking: the `default` PII pack now holds only card numbers, IBAN, and secrets. Email and phone moved to a new `contact` pack, and private IPs and home folder paths to a new `infra` pack. They are not personal data, or not always. To keep the old checks: `pii_packs: [default, contact, infra]`.
- When keel finds a secret, every message says where to store it. `keel hints secrets` shows the keychain commands for macOS (`security`) and Linux (`secret-tool`), with one naming rule: service `keel.<kb>.<system>`, account = the login at that system. The keychain tells items apart by service and account only, so the `keel.<kb>` prefix keeps them apart from other apps. `AGENTS.md` tells the agent the same.
- Windows is not supported yet. The docs no longer suggest WSL.

## 0.0.2 (2026-12-14)

Fixes from the first real setup in an existing folder with an LLM wiki.

- PII: meeting passcodes in text and in Teams, Zoom, and Webex links are now secrets. Redaction placeholders such as `[REDACTED]` are not.
- PII: the card rule accepts only real card groupings, so a 15-digit meeting ID is no longer a card number.
- PII: `pii_allow` in `keel.yaml` accepts a false positive for one file, by path and rule, never by value. Findings show line numbers.
- Import: `superseded_by` and the other relations map to the new ids. A source that names a page moves to `related`. Footnotes to paths with spaces pass lint.
- Import: warns when you pass a pages folder that has `raw/` next to it, and never imports the KB itself when you pass the team folder. `--domain` puts every page in one domain. The report explains each count.
- Import: git runs once per folder, not once per source. A dry run of 122 pages and 64 raw files took 4.6 seconds before and 3.3 seconds after, on one laptop. Where each process start is slow, the gain is larger.
- Lint: raw files from `keel import` that no doc cites give one summary line, not one warning each.
- `keel workspace --check` lists the files. `--diff` shows the changes.
- Docs: "Set up in a folder you already use", and how to read the import report.

## 0.0.1 (2026-12-14)

First release. keel-kb is a knowledge base in plain markdown that your AI agent reads and keeps current, with one CLI, `keel`.

- Agents: Claude Code, Codex, and Antigravity. `keel init` writes each agent's instructions, skills, and a write guard that keeps the agent away from originals, caches, and its own settings.
- Ask: `keel search` (BM25 with IDF), `keel get` by section, `keel graph`, and `keel sql` and `keel metric` for numbers from spreadsheets. Every answer cites the note it came from.
- Add: `keel ingest` for files, `keel capture` for chat text, and `keel import` for an existing markdown wiki. Originals stay unchanged in `raw/`, with a hash.
- Check: `keel lint` for links, sources, provenance, and PII. `keel eval` checks search quality. CI runs both on every pull request in git mode.
- Teams: `keel workspace` makes one folder for the KB and the team's code repositories, and `keel propose` sends knowledge changes for review.
- Safety: PII and secret rules that block, mask, or warn. keel never overwrites files it did not write.
