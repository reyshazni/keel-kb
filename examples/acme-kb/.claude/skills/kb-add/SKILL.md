---
name: kb-add
description: Add or update knowledge from the user's chat text or from a file (PDF, DOCX, PPTX, Excel, CSV). Use without being asked whenever the user states a fact worth keeping (a rule, process step, approver, number, deadline, fee, owner, decision) instead of asking a question, shares or names a file to keep, corrects something in the KB, or answers a "Not in the KB" gap. Also on /kb-add, "add to KB", "update the note", "this is the rule now". Example triggers in other languages (add phrases for your languages to AGENTS.local.md, see https://reyshazni.github.io/keel-kb/guides/customize/): Spanish "guarda esto en la KB", "la regla es". Indonesian "simpan ke knowledge", "catat ini".
---

# kb-add

Goal: turn the user's input into a correct, reviewed KB doc with a traceable source. Never invent content.

## 1. Capture the source (always first)
- Live fact (a cluster, a dashboard, a database): pipe the read-only command into capture, `<command> | keel capture --title "<what>" --via "cmd: <command>"`. Cite the file it prints. Never cite a live system without a capture.
- File in a git repository: cite it pinned, `repo:<remote>@<full commit sha>:<path>#L10-L20`. Get the sha with `git rev-parse HEAD` in that repository.
- Chat text: pipe the user's exact words (verbatim, not your paraphrase) into
  `keel capture --title "<short title>"`. Use a heredoc: `keel capture --title "x" <<'TXT' ... TXT`.
- File: `keel ingest "<path>" --domain <domain> [--classification internal|confidential]`. If the file came from a wiki, drive, or URL, add `--origin <url>` and `--source-modified <date>` so the KB knows where to check for changes.
  - PDF/DOCX/PPTX: produces a draft in `inbox/`. Read it with `keel get inbox/<file>.md --lines 1:200` in chunks.
  - Excel/CSV: loads a DuckDB table and drafts `kb/data-dictionary/data-<table>.md`. Fill in column meanings with the user. Never copy rows into markdown. Add `--sheet` for non-first sheets.
- If capture or ingest reports possible personal data or credentials: stop, tell the user, do not continue.
- Is this information live data or personal data (contact lists, pay, ID numbers, health data, account balances)? Then do not create a content doc. Create a pointer card instead: `keel new source --domain <d> --slug <s>`.

## 2. Find what already exists
In `mode: git`, if the KB has a remote, run `keel sync` once per session before you write. If it fails, show the error and go on. If it reports a conflict in a note, show both versions, ask which is right, keep that one, then run `keel sync --continue`.

`keel search "<key terms>" --also "<the same terms in the other languages the team uses>" -n 5`. Open the best hits with `keel get <id>`.

## 3. Decide
- Same topic exists: edit that doc in place, keep its `id`, update `sources` (append the new raw path), `last_reviewed`, `review_by` (plus `review_months` from keel.yaml).
- New topic: `keel new <note|sop|policy|guide|faq|reference|decision> --domain <d> --slug <kebab-slug>`, then fill it.
- A definition of a number people ask for ("sales means net of refunds"): `keel new metric --domain <d> --slug <s>`. Fill the definition, unit, engine, and the `## Query` block. With engine `keel-sql`, the query filters on `{start}` and `{end}`. For data in another system, use engine `semantic-layer`, `sql-view`, or `external`, put the metric name or SQL to run there, and link the pointer card in `uses`.
- Conflict with an existing doc (different number, approver, step order, deadline): stop. Show both statements with their ids and sources. Ask which is correct. If the new one wins, update the doc (or for a policy/decision: mark the old one `status: superseded` with `superseded_by`). If nobody can decide now, keep both values visible: add `contradicts: [<other id>]` to the newer doc and tell the user who owns the decision. Lint keeps warning until it is resolved.

## 4. Write rules
- Only what the source says. Copy numbers, amounts, deadlines, approvers, commands, and step order exactly.
- More than one source: mark each claim with a footnote whose definition is one of `sources`, for example `[^1]: raw/chat/2026-11-02-limit.md`. Unknown fields stay `TODO` and you tell the user.
- One topic per doc, under about 800 words. Lint warns above 1,500 words. Split by topic into docs that link with `[[id]]`, never into "part 1, part 2". SOP titles start with a verb.
- An `id` never changes. Rename the title, not the id.
- `summary`: one specific line (who, what, when). `aliases`: synonyms that people type, in every language the team uses. Add the words of the situation, not only the name of the process: an expense claim note also gets "get my money back" and "paid for it myself".
- `status: active` only if the user confirms the content is current and approved. Otherwise `draft`.
- Fill graph relations with existing ids (check with `keel search`): `part_of` (parent process), `depends_on` (must happen or be known first), `next` (following step), `uses` (pointer card or data table), `related`. For a multi-step process create one parent doc and link each step with `part_of` and `next`.
- New recurring term? Add a row to `kb/glossary.md`.
- When an inbox draft is fully turned into docs, delete the draft from `inbox/`, as its header says.

## 5. Validate and show
1. `keel index && keel lint` (fix every ERROR).
2. Run `keel graph orphans` and connect any new doc that shows up there.
3. Read `mode` in `keel.yaml` (`keel index` also prints it), then finish with step 6a or 6b.

## 6a. mode: git: show, then commit only after explicit approval
Run git in the KB folder. From a team folder, use `git -C <kb folder>`. Show the user a short list of what changes: each file, new or changed, and each value from old to new, for example "`finance-approval-limits`: refund limit 200 to 300 USD". Show the full diff only if the user asks. Read `git status --short` and `git diff` yourself, because new files do not show in `git diff`. If the KB has no remote (`git remote get-url origin` fails), after the user approves: `git add -A && git commit -m "docs: add|update <id> (source: chat|file)"`. If it has a remote, after the user approves, run `keel propose --branch kb/<id> --message "docs: update <id>" --summary "<what changed, old to new>, source: <source>"`, with one `--summary` per change, for example `--summary "refund limit changed from 200 to 300 USD, source: memo 2026-12-01"`. It commits only KB files. What happens next depends on `publish` in `keel.yaml`:
- `publish: pr`: it commits on a new branch, and the summaries become the pull request text. It prints a push command. Do not run it: ask the user whether to push and open the pull request.
- `publish: push`: it commits on the default branch, merges the team's changes, and pushes. The user's approval of the change covers the push, so do not ask again. If it reports a conflict, resolve it the way `keel sync` asks, run `keel sync --continue`, then run `keel propose` again.
Never push or open a pull request another way. If the user wants the other route, show them the `publish` line to change in `keel.yaml`.

## 6b. mode: local: save, then tell
The files are already saved. Tell the user in one line what changed, with the note id, for example "Saved: updated `finance-approval-limits` (refund limit 1,000 USD)". Do not run git, do not show a diff, and do not ask for approval. Conflicts still stop and ask in step 3.
