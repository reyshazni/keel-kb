# Organize your KB

- One KB per team, in its own git repository, next to the team's code.
- Start your agent in the team folder for everything.
- Use 3 to 10 domains, chosen by who owns the knowledge.

## The team folder

```text
payments-team/              team folder, not a git repository
├── team-kb/                the KB repository
├── payments-service/       code repository, cloned by keel workspace
├── AGENTS.md, CLAUDE.md    written by keel workspace, never in git
└── .claude/, .codex/, .agents/   guard and skills, written by keel workspace
```

Agents load settings and hooks only from the start folder and its parents. So `keel workspace` writes agent files in the team folder that point at `team-kb/`. It also clones each missing repository in `repos:`.

- It never changes a file that keel did not write.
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

1. Run `keel init team-kb --mode git`, or `--mode local`, inside the folder.
2. Move the folder's `CLAUDE.md` or `AGENTS.md` content into `team-kb/AGENTS.local.md`.
3. Move `.claude/settings.json` to `.claude/settings.local.json`. Claude Code merges both files.
4. Import the earlier wiki, see below.
5. Run `keel workspace`.

Your own `.claude/skills/` stay. keel adds only `kb-*` skills.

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

An import gives domains by the wiki's folders, which are often doc types. To move docs to a domain by owner, run `keel move`. Ids stay the same, so no link breaks, and keel rebuilds the indexes:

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
