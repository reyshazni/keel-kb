# Organize your KB

- One KB per team, in its own git repository, next to the team's code.
- Start your agent in the team folder for everything.
- Use 3 to 10 domains, chosen by who owns the knowledge.

## The team folder

```text
payments-team/              team folder, not a git repository
├── team-kb/                the KB repository
├── payments-service/       code repository, cloned by keel workspace
├── AGENTS.md, CLAUDE.md    your text, plus a block written by keel workspace
└── .claude/, .codex/, .agents/   guard and skills, keel adds its part
```

Agents load settings and hooks only from the start folder and its parents. So `keel workspace` writes agent files in the team folder that point at `team-kb/`. It also clones each missing repository in `repos:`.

- It changes only keel's own part of a file. See [Set up in a folder you already use](#set-up-in-a-folder-you-already-use).
- It stops if the team folder belongs to another KB.
- The KB folder name can use only letters, digits, `.`, `_`, and `-`.
- It warns for each repository it skips, such as a folder that is not a git repository.
- `keel workspace --check` lists the files that differ. Add `--diff` for each change.

In a team folder session:

- Every `keel` command works, because keel finds `team-kb/` by itself.
- The agent changes code in every repository. The guard never blocks code.
- `keel propose` commits knowledge only. The agent runs `git -C payments-service ...` for code.
- A code repository's own hooks do not run. For heavy work there, start the agent in that repository.

### Why not other layouts

| Layout | Problem |
|---|---|
| Start the agent in `team-kb/` | You add each code repository with `--add-dir` in every session |
| Symlinked or `.gitignore`d code | Claude Code search does not find it |
| Git submodules | Detached HEAD, and `git submodule update` for everyone |
| One KB per service | Search, glossary, and graph work inside one KB only |

Knowledge that changes with each code change, such as API docs, stays in the code repository.

### Set up in a folder you already use

Your `CLAUDE.md`, `AGENTS.md`, and `.claude/settings.json` can stay where they are. keel keeps your text in `CLAUDE.md` and `AGENTS.md` byte for byte. In a settings file every entry stays, but the layout can change.

1. Run `keel init team-kb --mode git`, or `--mode local`, inside the folder.
2. Import the earlier wiki, see below.
3. Run `keel workspace --check` to see what keel will change. Add `--diff` for each change.
4. Run `keel workspace`.
5. Read the notes keel prints.

Your own `.claude/skills/` stay. keel adds only `kb-*` skills.

#### The keel block

keel owns the text between `<!-- BEGIN:keel -->` and `<!-- END:keel -->` in `AGENTS.md` and `CLAUDE.md`. It adds the block at the end of the file. Everything else is yours.

- A marker counts only when it is alone on its line, indented 0 to 3 columns, outside a code fence.
- An example of the markers in a code fence, or indented 4 columns, stays yours.
- If a file has one marker, or two blocks, keel stops and names the file. Fix the file and run `keel workspace` again.
- If a code fence in the file never closes, keel stops and does not add a block.
- If you or an agent edit the block, the next `keel workspace` or `keel upgrade` writes it again. keel makes no backup, so the edit is lost. Write your own rules outside the block. `keel doctor` warns when the block is missing or changed.
- Agents can edit the text outside the block. The write guard still blocks the workspace settings and hook files, `.mcp.json`, `.keel/workspace.json`, and the `kb-*` skills.

#### The backup

keel copies a file to `<name>.keel-backup-YYYYMMDD` in these cases. If that name exists, keel uses `-2`, then `-3`. keel never overwrites a backup.

- keel first adds its block to an `AGENTS.md` or `CLAUDE.md` that holds your text.
- keel first changes a settings file that holds entries of yours.
- keel converts a 1.4.0 team folder, and text or entries of yours remain in a file.

keel makes one backup for each file. A file that only keel wrote gets no backup.

When keel writes its block again, it makes no backup. Text outside the block stays. If you edit text inside the block, keel replaces your edit with its own text. That edit is lost and no backup holds it. Write your rules outside the block.

`keel workspace --check` marks these files as `change (backup would be made):`. The `--diff` view does not show the backup. `keel upgrade --check` prints the backup line before the diff.

#### The settings files

keel merges its entries into your `.claude/settings.json`, `.codex/hooks.json`, and `.agents/hooks.json` by entry. Your entries stay. keel writes the file again as formatted JSON, so the layout can change. The backup from the first change holds the old layout.

If the settings file of an agent in `agents:` is not valid JSON, or has bytes that are not UTF-8, keel stops before it writes any file. Fix the file and run `keel workspace` again.

If the file belongs to an agent you removed from `agents:`, keel does not stop. It prints a note, leaves the file as it is, and goes on. It keeps the record of its entries, so a later run takes them out after you fix the file.

keel records what it added in `.keel/workspace.json`. If keel cannot read this file, it stops and says to delete it.

#### How Claude Code loads the rules

Claude Code reads `AGENTS.md` by itself only when no other Claude file hides it. keel writes a `CLAUDE.md`, which hides `AGENTS.md`. So keel decides once how Claude Code gets the workspace rules. It decides from your files before it adds its block, and records the decision. Later runs keep it.

| Your files | What keel puts in the `CLAUDE.md` block |
|---|---|
| No `CLAUDE.md` text, and no other Claude file hides `AGENTS.md` | A line `@AGENTS.md`, then the KB files |
| `CLAUDE.md` already has a line `@AGENTS.md` | Only the KB files |
| `CLAUDE.md` has text and no `@AGENTS.md` line | The workspace rules, then the KB files |
| `AGENTS.md` and `CLAUDE.md` are one linked file | The same block as `AGENTS.md` |

Suppose your `AGENTS.md` has text, your `CLAUDE.md` has none, and another Claude file hides `AGENTS.md`. Then keel puts the workspace rules in the `CLAUDE.md` block and prints a note. You can add a line `@AGENTS.md` to your `CLAUDE.md` instead. The other Claude files are `CLAUDE.local.md`, `.claude/CLAUDE.md`, and a `CLAUDE.md` in a parent folder.

#### When your rule and a keel rule disagree

The keel block tells the agent to compare your rules with the KB rules before its first tool call. Two rules disagree when the agent cannot follow both.

1. Start your agent in the team folder.
2. The agent asks one question. It names both rules and says why keel needs its rule.
3. Answer which rule to follow. The agent follows neither rule before you answer.
4. The agent proposes an edit that removes the disagreement. It changes your rule only after you say yes.

keel prints a note after it adds a block to a file that holds your text. Use it as a reminder to check.

#### Change the agents

If you remove an agent from `agents:` in `keel.yaml`, keel removes only its own part. Your text stays. `keel workspace --check` shows a file that still holds your text or entries as `change:`. It shows a file that keel deletes as `removed:`, and a link whose target keel empties as `emptied:`.

- A link inside the team folder stays. Its target loses keel's part.
- A link to a file outside the team folder does not change. keel prints a note. If no other workspace uses that file, remove keel's part by hand.
- Two team folders can link `AGENTS.md` or `CLAUDE.md` to one outside file. Each run then replaces the block of the other. keel prints a note and does not stop. A shared settings file holds the entries of both.

A workspace made by keel 1.4.0 converts on the next `keel workspace` or `keel upgrade`. This also works after you rename the KB folder.

`keel doctor` also warns about `disableAllHooks` in your settings. When `codex` is in `agents:`, it warns about an `AGENTS.override.md` and an `AGENTS.md` over 32 KiB. Codex reads at most 32 KiB.

### Move an earlier wiki in

Pass the wiki's root folder, which holds the pages and `raw/`. If you pass the wrong folder, the report starts with a `NOTE`.

```sh
keel import old-wiki          # dry run: prints a report
keel import old-wiki --apply
keel index && keel lint
chmod -R a-w old-wiki          # make the old wiki read-only
```

| Report line | What to do |
|---|---|
| `blocked by PII or secrets` | Remove a real secret from the old wiki. For a false positive, add the printed path to `masking.allow`. Or pass `--skip-blocked` |
| `sources keel cannot pin` | Nothing. keel keeps them in `x_unresolved_sources` |
| `domains, from the wiki's top folders` | If the folders are page types, such as `runbooks`, pass `--domain <name>` |
| `links with no target` | Fix them after the import, or leave them |
| `links that fit several pages` | keel links to the first page. The `AMBIGUOUS` lines name the others. Fix the wrong ones after the import |
| `files the wiki's git ignores, skipped` | Nothing. The old wiki kept them private, so keel leaves them out. The `IGNORED` lines name the folders |

```yaml
masking:
  allow: [raw/import/old-wiki/meetings/2026-11-03.md#card number]
```

## How many KBs

Make one KB per audience, not per topic. See [One KB per audience](start-your-own-kb.md#one-kb-per-audience).

- Company knowledge plus confidential team notes: two KBs. Set `max_classification: internal` on the company KB.
- Several clients: one KB per client.
- Personal and team notes: two KBs. The personal one in `local` mode.

Do not split a KB because it grows. keel splits large domain indexes by itself.

## Inside a KB

```text
my-kb/
  keel.yaml
  kb/
    docs/<domain>/        notes
    decisions/<year>/     decisions, superseded, never edited
    sources/<domain>/     pointer and connector cards
    metrics/              metric definitions
    data-dictionary/      table and column definitions
    glossary.md           terms and aliases
  raw/                    original files, never edited
  inbox/                  files waiting to be added
```

### Domains

A domain is a folder under `kb/docs/` and the value of the `domain` field.

- Pick domains by owner, not by doc type: `payments`, `oncall`, or `sales`, `finance`.
- Start with 3 to 5, and stay at 10 or fewer.
- List them in `domains:` so lint rejects a typo.
- Never nest domains.

An import gives domains by the wiki's folders, which are often doc types. To move docs to a domain by owner, run `keel move`. Ids stay the same, so `[[id]]` links still work, and keel rebuilds the indexes. A relative Markdown link to or from a moved doc can break. Run `keel lint` after the move to find it:

```sh
keel move payments-api ledger --domain payments
```

### Doc types

The type is a field. `keel new <type> --domain <d> --slug <s>` puts the file in the right folder.

| Type | For |
|---|---|
| `sop` | Steps to follow. Runbooks. Title starts with a verb |
| `policy` | A rule and who it applies to |
| `guide` | How something works, and why |
| `reference` | Facts to look up |
| `faq` | Short questions and answers |
| `decision` | A choice and its reason. On a change, write a new one and set the old one to `status: superseded` |
| `metric` | One number and how to compute it |
| `source` | Where data lives in another system. Dashboards and databases get [connector cards](../reference/doc-format.md#connector-cards) |
| `note` | Anything else, such as an incident review |

### Names and size

- The id is `<domain>-<slug>` and never changes. Rename the title instead.
- Keep one topic per doc, under about 800 words. Lint warns above 1,500.
- Put search words in `aliases` and `kb/glossary.md`, in each language your team uses.

## See the graph

```sh
keel graph view
```

keel opens `http://127.0.0.1:17072/` in your browser. The page updates when you or your agent change a note. Press Ctrl-C in the terminal to stop it.

To share the graph, run `keel graph view --save`. keel writes `.index/graph.html`, one file that works offline.

![keel graph view: the demo KB drawn as a graph, colored by domain, with missing notes as dashed circles](../assets/graph-view-light.png)

- Each dot is a note, colored by domain. A note that many notes link to is bigger.
- A dashed circle is a missing note: other notes link to it, but it does not exist yet.
- "Gaps to fill" steps through missing notes, notes with no links, and notes due for review. Each one has a prompt to copy to your agent.
- Health is the share of notes that are linked and reviewed on time. A note with no links, or a note past its `review_by` date, counts as not healthy.
- "Replay growth" shows the KB grow, by the date git first saw each note.

Click "Gaps to fill" to step through the gaps. Each gap says why it is a gap and gives a prompt to copy to your agent.

![A gap in the side panel: the note is past its review date and has no links, with a prompt for kb-review and kb-connect](../assets/graph-view-gap.png)

Click any dot to open its note. The panel shows the owner, the dates, the sources, and how the note relates to other notes, in plain words.

![A note in the side panel: its owner, dates, sources, the notes it links to, the notes that link to it, and the glossary terms it uses](../assets/graph-view-note.png)
