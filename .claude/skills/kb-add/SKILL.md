---
name: kb-add
description: Add or update knowledge from the user's chat text or from a file (PDF, DOCX, PPTX, Excel, CSV). Use without being asked whenever the user states a fact worth keeping (a rule, process step, approver, number, deadline, fee, owner, decision) instead of asking a question, shares or names a file to keep, corrects something in the KB, or answers a "Not in the KB" gap. Also on /kb-add, "add to KB", "update the note", "this is the rule now". Example triggers in other languages (edit them for yours, see https://reyshazni.github.io/keel-kb/guides/customize/): Spanish "guarda esto en la KB", "la regla es"; Indonesian "simpan ke knowledge", "catat ini".
---

# kb-add

Goal: turn the user's input into a correct, reviewed KB doc with a traceable source. Never invent content.

## 1. Capture the source (always first)
- **Chat text**: pipe the user's exact words (verbatim, not your paraphrase) into
  `bin/keel capture --title "<short title>"` . Use a heredoc: `bin/keel capture --title "x" <<'TXT' ... TXT`.
- **File**: `bin/keel ingest "<path>" --domain <domain> [--classification internal|confidential]`
  - PDF/DOCX/PPTX: produces a draft in `inbox/`. Read it with `bin/keel get inbox/<file>.md --lines 1:200` in chunks.
  - Excel/CSV: loads a DuckDB table and drafts `kb/data-dictionary/<table>.md`. Fill in column meanings with the user; do NOT copy rows into markdown. Add `--sheet` for non-first sheets.
- If capture or ingest reports possible personal data or credentials: stop, tell the user, do not continue.
- Is this information live data or personal data (contact lists, pay, ID numbers, health data, account balances)? Then do not create a content doc. Create a pointer card instead: `bin/keel new source --domain <d> --slug <s>`.

## 2. Find what already exists
`bin/keel search "<key terms in every language listed in keel.yaml>" -n 5`. Open the best hits with `bin/keel get <id>`.

## 3. Decide
- Same topic exists: edit that doc in place, keep its `id`, update `sources` (append the new raw path), `last_reviewed`, `review_by` (+6 months).
- New topic: `bin/keel new <note|sop|policy|guide|faq|reference|decision> --domain <d> --slug <kebab-slug>`, then fill it.
- A definition of a number people ask for ("sales means net of refunds"): `bin/keel new metric --domain <d> --slug <s>`. Fill the definition, unit, engine, and the `## Query` block. With engine `keel-sql`, the query filters on `{start}` and `{end}`. For data in another system, use engine `semantic-layer`, `sql-view`, or `external`, put the metric name or SQL to run there, and link the pointer card in `uses`.
- **Conflict** with an existing doc (different number, approver, step order, deadline): STOP. Show both statements with their ids and sources. Ask which is correct. If the new one wins, update the doc (or for a policy/decision: mark the old one `status: superseded` with `superseded_by`).

## 4. Write rules
- Only what the source says. Copy numbers, amounts, deadlines, approvers exactly. Unknown fields stay `TODO` and you tell the user.
- One topic per doc, under ~800 words. Split bigger sources into several docs that link with `[[id]]`.
- `summary`: one specific line (who, what, when). `aliases`: synonyms in every language listed in keel.yaml people would type.
- `status: active` only if the user confirms the content is current and approved; otherwise `draft`.
- Fill graph relations with existing ids (check with `bin/keel search`): `part_of` (parent process), `depends_on` (must happen or be known first), `next` (following step), `uses` (pointer card or data table), `related`. For a multi-step process create one parent doc and link each step with `part_of` and `next`.
- New recurring term? Add a row to `kb/glossary.md`.
- When an inbox draft has been fully turned into docs, tell the user it can be removed from `inbox/`.

## 5. Validate and show
1. `bin/keel index && bin/keel lint` (fix every ERROR).
2. Run `bin/keel graph orphans` and connect any new doc that shows up there.
3. If the user gave a typical question, append it to `evals/golden.jsonl` with the expected id, then `bin/keel eval`.
4. Read `mode` in `keel.yaml` (`bin/keel index` also prints it), then finish with step 6a or 6b.

## 6a. mode: git: show, then commit only after explicit approval
Show `git diff --stat` and the relevant diff, plus a 2-line summary of what changed. After the user approves: `git add -A && git commit -m "docs: add|update <id> (source: chat|file)"`. Do not push unless asked.

## 6b. mode: local: save, then tell
The files are already saved. Tell the user in one line what changed, with the note id, for example "Saved: updated `finance-approval-limits` (refund limit 1,000 USD)". Do not run git, do not show a diff, and do not ask for approval. Conflicts still stop and ask in step 3.
