# Changelog

## 1.5.0 (2026-12-24)

Your own text in the workspace `AGENTS.md` and `CLAUDE.md` now stays. Run `keel workspace` or `keel upgrade` in each workspace.

- keel owns one block in the workspace `AGENTS.md` and `CLAUDE.md`, between `<!-- BEGIN:keel -->` and `<!-- END:keel -->`. All other text is yours and stays byte for byte. A marker counts only alone on its line, indented 0 to 3 columns, outside a code fence. An example of the markers in a fence or indented 4 columns stays yours. If a code fence never closes and keel must add a block, keel stops and changes nothing.
- keel makes a backup, `<name>.keel-backup-YYYYMMDD` (then `-2`, `-3`), when it first adds its block to an `AGENTS.md` or `CLAUDE.md` that holds your text. It also makes one when it first changes a settings file that holds your entries. A 1.4.0 conversion makes one when text or entries of yours remain. It makes one backup per file, and none for a file that only keel wrote.
- When keel writes its block again, it makes no backup. Text outside the block stays. If you edit text inside the block, keel replaces your edit and the edit is lost.
- keel merges three settings files by entry, one for each agent in `agents:`: `.claude/settings.json` for `claude`, `.codex/hooks.json` for `codex`, and `.agents/hooks.json` for `antigravity`. Your entries stay. keel writes the file again as formatted JSON, so its layout can change. keel does not write `.codex/config.toml` in the workspace.
- If the settings file of an agent in `agents:` is invalid JSON or not UTF-8, keel stops before it writes any file. If the file belongs to an agent you removed from `agents:`, keel prints a note, leaves the file, and goes on.
- `.keel/workspace.json` records what keel added. If it is unreadable, keel stops and says to delete it. If you remove an agent from `agents:`, keel takes out only its own part. A link inside the workspace stays and its target loses keel's part.
- Agents can edit the workspace `AGENTS.md` and `CLAUDE.md`. The write guard still blocks the workspace agent settings, the `kb-*` skills, and `.keel/workspace.json`. keel no longer adds the two `deny` rules for `Edit(/AGENTS.md)` and `Edit(/CLAUDE.md)`. The 1.4.0 conversion removes them from `.claude/settings.json`.
- Claude Code reads `AGENTS.md` by itself only when no other Claude file hides it. keel adds a `CLAUDE.md`, which hides it. If nothing hides `AGENTS.md`, keel puts `@AGENTS.md` in the `CLAUDE.md` block. If your `CLAUDE.md` has text and no `@AGENTS.md` line, keel puts the workspace rules in the block instead. If your `CLAUDE.md` already has the line, keel does not add it again.
- The answer protocol in the KB's `AGENTS.md` changed. A new Step 0 tells the agent to compare your rules with the steps before any tool call. If a rule conflicts, the agent asks which to follow before it acts. In one conflict case, measured on 2026-12-24 with `claude-haiku-5-5`, the agent asked in 9 of 10 runs, and in 10 of 10 on a repeat. Without keel's conflict rule the agent asked in 0 of 10 runs. With the rule but without Step 0, two earlier texts asked in at most 1 of 10 runs (0 of 10 and 1 of 10). We did not measure the effect on answer accuracy. Run `keel upgrade`.
- `keel doctor` warns when the block is missing or changed, and when `disableAllHooks` is set. With `codex` in `agents:`, it also warns about an `AGENTS.override.md` and an `AGENTS.md` over 32 KiB. It checks that the workspace hook names its own KB.
- `keel workspace --check` lists `new:`, `change:`, `change (backup would be made):`, `emptied:`, and `removed:`. `keel workspace --check --diff` does not mark the backup. `keel upgrade --check` prints the backup line before the diff. After you remove an agent, a file that still holds your text or entries shows as `change:`. Only a file that keel deletes shows as `removed:`. A link whose target keel empties shows as `emptied:`.
- A 1.4.0 workspace converts on the next `keel workspace` or `keel upgrade`, also when you renamed its KB folder.
- A file counts as keel's own only when a line starts with the `Managed by keel.` comment. The words in the middle of your text no longer make keel replace the file.
- A link to a file outside the workspace: keel writes its block or entries through the link and prints a note. If you remove an agent, keel leaves that file as it is and prints a note to remove keel's part by hand if no other workspace uses it.
- Limit: two workspaces that link `AGENTS.md` or `CLAUDE.md` to one outside file replace each other's block on each run. keel prints a note and does not refuse. A shared settings file holds the entries of both.
- A comma inside a quoted list value no longer splits it: `["a, b", c]` is two values. `keel import`, `keel ingest`, and `keel migrate` quote a list value that holds a comma. Before, `keel import` broke one source into several.
- `keel upgrade --check` lists every file that `keel upgrade` writes, also `.gitignore`, `.gitattributes`, and a deleted `README.md` or `AGENTS.local.md`. It exits 1 for these, so CI can fail until you run `keel upgrade` and commit.
- `keel import` keeps all text of a page that has a horizontal rule near its top. Before, it lost the text above the last rule. Frontmatter lines that keel cannot read go to `x_unread_frontmatter`, and relations that name no page go to `x_unresolved_<relation>`.
- `keel import` finds the page of a `[[folder/page]]` link by its path. A link in a table (`[[page\|text]]`) works. The report lists links that fit several pages. `supersedes` stays a relation, and the last line gives the number of files copied.
- `keel lint --mask` and `keel import` no longer mask what `masking.allow` accepts.
- `keel migrate` removes a block list together with its old key. If your `masking:` block lacks a setting that an old key holds, keel stops, changes nothing, and names the keys to move.
- `keel mode` no longer damages a `keel.yaml` that has no `mode` line and no final newline.
- `keel index` deletes its own index files in a domain folder with no docs. A `|` in a title no longer adds a table column.
- `keel lint` reports an impossible `last_verified` date on a connector card. Before, it crashed.
- `keel ingest`, `keel capture`, and `keel import` accept a `MANIFEST.csv` that starts with a byte order mark.
- `keel graph` ignores links inside code, as `keel lint` does. `keel graph orphans` lists docs whose file name ends in `glossary.md`. The Mermaid export numbers its nodes (`n0`, `n1`), so two nodes never become one.
- A search with several queries no longer merges notes that have no id.
- `keel doctor` finds an open git revert, and gives the correct fix for a rebase, cherry-pick, or revert. It reads the `.gitignore` lines correctly when `kb_root` is set.
- `keel get --toc`, `keel get --section`, `keel lint`, and `keel sync --continue` read a code fence inside a longer fence correctly.
- `keel metric` finds a value with an accent, such as Café, when the question says cafe, and no longer says that the word names nothing.
- `keel move` says that only `[[id]]` links keep working. Run `keel lint` to find relative Markdown links that broke.

## 1.4.0 (2026-12-16)

- `publish` in `keel.yaml` picks how `keel propose` sends a change you approved: `pr` (the default, a branch for a pull or merge request) or `push` (commit on the default branch, merge the team's changes, push). `keel init` asks for it, or takes `--publish`. In an existing KB, add `publish: push` to `keel.yaml` to switch, and remove any push rule you added to `AGENTS.local.md`. See ADR 0016.
- `keel graph view` opens a live page at `http://127.0.0.1:17072/` that draws every note, colored by domain, and updates when a note changes. `--save` writes one offline file, `.index/graph.html`, to share. It shows the gaps to fill (missing notes that other notes link to, notes with no links, notes due for review), each with a prompt to copy to your agent. It also shows the share of healthy notes, linked and reviewed on time, and a replay of how the KB grew.

## 1.3.0 (2026-12-16)

- A quiet chat by default: the agent answers without narrating its steps or pasting command output. Claude Code starts in focus view with the Concise output style. Codex hides its reasoning and keeps replies short through a new managed `.codex/config.toml`. Every agent follows a new chat rule in `AGENTS.md`. See [A quiet chat](https://reyshazni.github.io/keel-kb/guides/agents/#a-quiet-chat). Run `keel upgrade`.
- `keel lint` prints errors and a warning count. `keel lint --warnings` lists each warning, as CI and `kb-review` do.
- `keel eval` is a tool for keel developers now. `keel init` no longer makes `evals/golden.jsonl`, CI no longer runs it, and the skills no longer ask for golden questions. The command still works. Run `keel upgrade` to drop the eval step from CI.
- In git mode, `kb-add` shows a short list of what changes, old value to new, instead of the raw diff. The full diff comes when you ask.

## 1.2.0 (2026-12-16)

- `AGENTS.md` is half as long: 7.3 KB, down from 13.8 KB. The answer rules stay. The writing rules moved into the `kb-add` skill, which loads only when the agent saves a fact. Every question now pays for about 1,600 fewer instruction tokens. On a 1,000-page KB, an agent with keel now costs about the same per question as one with plain markdown, down from ~13% more. Run `keel upgrade`.
- The answer contract says that no doc saying something is not a fact that it is false. The agent then answers "Not in the KB" and says what the KB does cover, instead of a guessed "no".

## 1.1.1 (2026-12-15)

Fixes from moving a 130-note team KB from keel 0.0.4 to 1.1.0. Run `keel upgrade` and `keel index` in each KB.

- `keel init` no longer keeps your `README.md`, `AGENTS.local.md`, `kb/glossary.md`, or `evals/golden.jsonl` in silence. It prints each file it kept. In a terminal, it asks whether to keep your `README.md` and `AGENTS.local.md` or use keel's. If you delete one of those two later, `keel upgrade` writes keel's starter.
- `.gitignore` lines are anchored: `/data/`, `/.index/`, `/inbox/*.md`. Before, `data/` also hid a domain folder named `kb/docs/data/`, so its notes were never committed. `keel upgrade` replaces the old lines. A new `!/raw/**` line keeps every original committed, also when a global gitignore matches it, such as `*.log`.
- In git mode, `keel lint` names each note or original that git ignores. Before, the gap showed only in CI, as an index diff. The CI message for that diff now points to `keel lint`.
- `keel move <id>... --domain <d>` moves docs or source cards to another domain and sets `domain:`. Ids stay, so no link breaks. It rebuilds the indexes.
- `keel import` skips the files that the old wiki's own git ignores, such as private contracts, and lists their folders as `IGNORED`.
- An exact alias match ranks as one again. keel averages each field's length over the docs that have the field, as Lucene does, so a note with several aliases is not marked weak when most notes have none. See ADR 0015.
- The write guard no longer reads heredoc text as commands. A heredoc piped to `pbcopy` that mentions a managed file passes. A heredoc fed to a shell or interpreter is still checked.
- The `indonesia` masking pack matches a NIK only with a real province code, birth day, and month. 16-digit account ids no longer match.
- Docs: how to retire an old KB, how to check `owner:` values written by keel 0.0.x, and the new `keel move`.

## 1.1.0 (2026-12-15)

The first stable release. From here on, a patch holds bug fixes only and a breaking change needs a major version. The agent now searches with several queries in its own words, and every ranking setting lives in `keel.yaml`. Run `keel upgrade` in each KB to get the new protocol and skills.

- `keel.yaml` names its layout with `apiVersion: keel/v1`, in place of `format: 1`. keel refuses a KB with a newer `apiVersion` and tells you to upgrade. keel still reads `format`, and `keel migrate` rewrites it.
- `keel metric` and `keel sql` print a "cite all of these" line with links to the metric and to the data card the number is read from. The answer contract has the agent cite every link on it, so a number always names its source data.
- Secret and personal data checks are now called masking. `keel.yaml` has a `masking:` block (packs, errors, warnings, style, keep, allow) in place of the `pii_*` keys. The packs are by kind of data: `secrets`, `payment`, `contact`, `infra`, and `indonesia`, and a team's own packs go in `masking/`. keel still reads the old keys and pack names, and `keel lint` warns. Run `keel migrate` once per KB to rewrite them. `keel lint --mask` replaces `--fix-pii`, which still works.
- Search ranks with BM25F, the field-weighted BM25 of Robertson and Zaragoza: each field is normalized by its own average length, with k1 1.2 and b 0.75. On SciFact, nDCG@10 went from 0.587 to 0.660, level with plain BM25. keel is now significantly above plain BM25 on MIRACL en, es, ja, and zh, and below it on no dataset. See ADR 0013. Run `keel index` after the upgrade.
- Search has no language rules: no stopword lists and no `languages` key. Words that end a sentence, such as `epilepsy.`, now match. A query word matches the start of a word.
- Breaking: the `search.body_hit_cap` and `search.coverage_weight` keys are gone, and keel ignores them. New keys: `search.k1`, `search.title_b`, `search.alias_b`, `search.summary_b`, `search.id_b`, `search.body_b`. `search.candidates` now defaults to 1000, and `search.weak_score` to 3.
- `keel search` takes more queries with `--also "<other words>"` and merges the lists by reciprocal rank fusion. The answer protocol has the agent search once with the question and 2 or 3 keyword sets in other words, so a note that uses other words than the question is still found. Run `keel upgrade` to get the new protocol.
- `keel.yaml` has a `search:` block with every ranking setting and its default: result count, weak score, fusion constant, candidates, field weights, body hit cap, coverage bonus, and the factor for inactive docs. A KB without the block uses the defaults. See the configuration reference.
- The `kb-add` skill writes aliases with the words of the situation, such as "get my money back" for an expense claim note, not only the name of the process.
- A metric note can list `dimensions`, such as `[channel, category]`. `keel metric` then prints the total and one row per channel and category, so "sales in one channel" has its own figure. With a period, a word that matches several metrics, such as gross and net sales, runs all of them. `keel metric` also prints its query, for a filter that no dimension covers.
- Ambiguous questions: a word in `keel metric` that names a dimension value, such as `store` in `keel metric store sales`, becomes a filter. keel lists each reading of the question with its number and says whether they differ. The agent answers the reading that matches the question first, lists the others, and asks one short question only when the numbers differ. This follows AmbigQA (EMNLP 2020) and the interpretation checks of AIR (arXiv 2610.24248).
- The answer protocol in `AGENTS.md` answers with the metric that fits best and labels the others, in place of asking back. For a question over several periods or groups, the agent gives the combined figure first. Run `keel upgrade` to get it.
- When all search matches are weak, `keel search` tells the agent to read `kb/index.md` before it answers "Not in the KB", because a note can use other words than the question.
- keel no longer uses ripgrep. Without a current index, search reads every note, which was faster than the ripgrep prefilter in the benchmark. ripgrep is no longer an optional install.
- Search is faster on large KBs: keel checks the index once per call, not once per query, and builds snippets only for the hits it shows. At 10,000 notes, a search with 3 queries went from 3.4 s to 0.8 s.
- `keel lint` warns when `raw/MANIFEST.csv` lists one file twice, or repeats its header. A union merge of two captures of the same file can leave these rows.
- Fix: when `keel sync` leaves a merged proposal branch and then stops on a conflict, it still says that it switched to `main`.
- Fix: `keel upgrade` and `keel workspace` delete the workspace files that keel wrote for an agent no longer in `agents:`, such as the parent folder's `CLAUDE.md` and `.claude/`.
- Fix: when `keel ingest` reloads a table from a new version of its file, the data-dictionary card's `sources` and text point at the new file in `raw/`.

## 0.0.5 (2026-12-15)

- `keel mode git` and `keel mode local` switch the mode safely. To git: it makes the repository and a first commit if needed, lists what local mode left uncommitted, and reports notes that miss the fields git mode needs. To local: it stops while commits or a proposal branch are not pushed (`--force` to switch anyway), then goes back to `main`. `keel mode` alone prints the mode. See "Switch between local and git" in the docs.
- README and docs home: what keel-kb does, what you can rely on, and its trade-offs, in place of the sales list.
- Code built to change: every function has one job, under fixed limits that CI checks (complexity 8, 30 statements, 40 lines). Module layers are checked with import-linter, and dead code with vulture. Each AI agent is one entry in `keel/agents.py`. See ADR 0011. No change in behavior.
- Fix: `keel index` writes `ids.json` as UTF-8 on every platform.
- `keel doctor` warns when `domains:` is empty or misses folders in `kb/docs/`, and in git mode when KB files are changed but not committed or proposed.

## 0.0.4 (2026-12-15)

- Breaking: the guard blocks agent writes to `keel.yaml`. You edit it yourself, and the agent shows you the line to add. If `keel.yaml` does not load, the guard blocks writes until you fix it.
- Breaking: `keel ingest` and `keel import --domain` refuse a domain that `domains` in `keel.yaml` does not list. Add it there first.
- Breaking: `keel workspace` refuses a KB folder name with spaces or quotes, and a team folder already set up for another KB.
- Guard: also catches `RAW/x` on macOS, commands on a folder that holds protected files (`rm -rf .claude`), `2>`, `&>`, `>|`, quoted targets, `dd`, `curl -o`, `wget -O`, `find -delete`, git commands on protected paths, and commands behind `sudo`, `env`, or `bash -c`. It no longer blocks reads such as `cp raw/x /tmp/`, or quoted text such as `git commit -m "a > raw/x"`. It finds the KB when the agent works inside a code repository of the team folder.
- Secrets: every CSV row and the header are checked, not the first 5,000 rows, and the original of a text file too, not only its converted draft. Import masks frontmatter values. `pii_allow` works for ingest and capture. IBAN needs a valid checksum, a card number needs a real issuer prefix, and the credential rule skips code such as `os.getenv(...)`. No PII rule slows down on long input.
- Data: a bad `raw/MANIFEST.csv` header no longer wipes the rows. A blocked ingest keeps the existing table. Two files with the same name no longer replace each other's table. Table names such as `order` work.
- `keel sync`: a binary or deleted-file conflict waits for you to pick a side. `--continue` refuses conflict markers, also staged ones, and lint reports markers left in a note. Commits made after a squash merge stay on their branch. Paths with spaces work. It refuses during a rebase, never waits for a password, and lists conflicts outside the KB in a monorepo. A failed `keel propose` goes back to your branch, so you can retry.
- Search: works after you move the KB folder or rename a note, and ignores accents on Latin letters (`garantia` finds `garantía`). `keel index` drops a table whose raw file is gone.
- Setup: `keel init` checks everything before it writes, keeps line endings and bytes it cannot read, and refuses a KB inside a KB. `keel upgrade` removes the files of an agent you removed from `agents`.
- No more Python tracebacks: a bad PII pack, `keel.yaml` number, date such as `2026-02-30`, `evals/golden.jsonl` line, binary stdin, BOM, or unreadable file now gives one error line. `metric` refuses a reversed date range, `-n 0` is refused, and `sql` accepts `--` comments.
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
