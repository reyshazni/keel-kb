# Organize your KB

In short:

- One KB per team, in its own git repository. It sits in a team folder next to the team's code repositories.
- Run `keel workspace` once. Then start your agent in the team folder, for everything.
- Inside the KB, 3 to 10 domains, chosen by who owns the knowledge.

## Recommended setup for a team

```text
payments-team/              team folder, anywhere on your disk. Not a git repository
├── team-kb/                the KB: the only repository the team shares through keel
├── payments-service/       code repository, its own git. Cloned by keel workspace
├── platform-infra/         code repository, its own git
├── AGENTS.md, CLAUDE.md    written by keel workspace. Never in git
└── .claude/, .codex/, .agents/   written by keel workspace: the KB guard and skills
```

The KB lists the team's repositories by URL in `keel.yaml`. Each one is cloned next to the KB, so the paths are the same for everyone, wherever the team folder is:

```yaml
repos: [git@github.com:org/payments-service.git, git@github.com:org/platform-infra.git]
```

### Set up

| Who | Steps |
|---|---|
| The KB owner, once | [Create: team](start-your-own-kb.md#create-team) |
| Each teammate, once | [Join](start-your-own-kb.md#join) |
| A folder that already has code or a wiki | [Set up in a folder you already use](#set-up-in-a-folder-you-already-use) |
| After a new repository is added to `repos:` | `keel sync`, then `keel workspace`, in `payments-team/` |

`keel workspace` clones the repositories that are missing. It then writes the agent files into `payments-team/`. It never changes a file that keel did not write, and `keel upgrade` keeps those files current.

- One team folder holds the workspace of one KB. `keel workspace` stops if the folder is set up for another KB.
- The KB folder name can use only letters, digits, `.`, `_`, and `-`, because the hooks name it.
- `keel workspace` prints a warning for each repository it skips, for example when a folder with that name is not a git repository.

### Work

Start your agent in `payments-team/`, every time:

```sh
cd payments-team
claude              # or codex, or agy
```

In that one session:

- The KB's instructions, skills, and write guard load from the team folder.
- `keel` finds `team-kb/` by itself, so every `keel` command works from the team folder.
- The agent reads and changes code in every repository. Claude Code loads a repository's own `CLAUDE.md` and skills when it touches a file there. For Codex and Antigravity, the workspace `AGENTS.md` tells the agent to read them first.
- The guard blocks writes to the KB's `raw/`, caches, and generated files, and to the agent settings in the team folder. It never blocks code.
- Each repository keeps its own git. `keel propose` commits knowledge only. The agent runs git for code with `git -C payments-service ...`.

Tested on 2026-12-14 with Claude Code 2.1.346, Codex 0.177.4, and the Antigravity CLI 1.5.30. Each agent started in the team folder, changed code, failed to write to `team-kb/raw/`, and followed both the KB's rules and a code repository's own instructions.

A code repository's own hook settings, for example a formatter in its `.claude/settings.json`, do not run in this session. Agents read project settings only from the folder they start in. For heavy work in such a repository, start the agent in that repository instead.

### Why not the other layouts

| Layout | Problem | Source |
|---|---|---|
| Start the agent in `team-kb/` | It works, but each code repository must be added with `--add-dir` in every session | [Claude Code, large codebases](https://code.claude.com/docs/en/large-codebases) |
| Link repositories stored elsewhere with symlinks | Claude Code's search does not follow symlinked folders | [Claude Code issue](https://claudeissues.com/issue/27254-glob-tool-does-not-follow-symlinks) |
| Clone the code inside the KB and ignore it in `.gitignore` | Claude Code's search respects `.gitignore`, so it cannot find the code | [Claude Code, large codebases](https://code.claude.com/docs/en/large-codebases) |
| Add the code repositories to the KB as git submodules | Detached HEAD, and every teammate must run `git submodule update` | [Pro Git, Submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules) |
| One KB per repository or service | Questions cross services. One search, one glossary, and one graph cannot span several KBs | keel's search and graph work inside one KB |

The layout follows the manifest pattern of tools such as Google's `repo`: a list of repositories in one shared repository, each cloned at a fixed path relative to a top folder that can live anywhere ([repo manifest format](https://gerrit.googlesource.com/git-repo/+/HEAD/docs/manifest-format.md)).

Other rules:

- Knowledge that changes with each code change stays in the code repository: README, setup, API docs.
- Make a second KB only for a different audience: a client, or confidential notes. Give it its own team folder.

### Set up in a folder you already use

Your team folder can be one you already work in, with code and an earlier wiki in it. keel never overwrites a file it did not write, so do these steps in order.

1. Make the KB inside the folder: `keel init team-kb --mode local`, or `--mode git` for a shared KB. A team folder works with both modes.
2. Move the folder's own agent files. `keel workspace` stops if the folder already has an `AGENTS.md`, `CLAUDE.md`, or `.claude/settings.json`:

    | Old file | Move its content to |
    |---|---|
    | `CLAUDE.md` or `AGENTS.md` | `team-kb/AGENTS.local.md`. Keep project context and rules. Drop the parts that describe the old wiki's format, because keel's `AGENTS.md` replaces them |
    | `.claude/settings.json` | `.claude/settings.local.json` in the folder. Claude Code merges it with keel's file |
    | `.claude/skills/` | Nothing to do. keel adds only `kb-*` skills next to yours |

3. Import the earlier wiki, then run `keel workspace`. See the next section.

### Move an earlier wiki in

Pass the folder that holds both the wiki pages and their `raw/` sources, usually the wiki's root, not its `wiki/` subfolder. If you pass a pages folder that has a `raw/` next to it, the report starts with a `NOTE` that tells you which folder to pass instead.

```sh
keel import old-wiki          # dry run: writes nothing, prints a report
keel import old-wiki --apply
keel index && keel lint
```

Read the dry run report before `--apply`:

| Report line | What to do |
|---|---|
| `blocked by PII or secrets` | Each `BLOCKED` line names the file, the rule, and the line numbers. If it is a real secret, remove it from the old wiki first. If it is not, add the path that the report prints to `masking.allow` in `keel.yaml`. `--skip-blocked` leaves blocked files out instead |
| `sources keel cannot pin` | Free-text sources, such as "official guide". keel keeps them in `x_unresolved_sources`. No action needed |
| `domains, from the wiki's top folders` | keel turns each top folder into a domain. If those folders are page types, such as `concepts` or `runbooks`, pass `--domain <name>` to put every page in one domain |
| `links with no target` | Links to pages that do not exist. Fix them after the import, or leave them as plain text |

`masking.allow` accepts a false positive for one file, and optionally one rule. The value itself never goes in `keel.yaml`:

```yaml
masking:
  allow: [raw/import/old-wiki/meetings/2026-11-03.md#card number]
```

After the import, make the old wiki read-only, so nobody writes in two places:

```sh
chmod -R a-w old-wiki          # undo with: chmod -R u+w old-wiki
```

## Why the team folder needs keel workspace

Agents load project files only from the folder you start them in, and from its parent folders. A folder below it does not count. So the KB's own files in `team-kb/` do not load when you start in `payments-team/`. `keel workspace` writes copies that point at `team-kb/`:

| Agent | Loads from the start folder | Written by keel workspace |
|---|---|---|
| Claude Code | `CLAUDE.md` and `.claude/settings.json` | `CLAUDE.md` imports `team-kb/AGENTS.md`. The guard runs as `keel -C team-kb hook pre-tool` |
| Codex | `AGENTS.md` and `.codex/hooks.json` | The same guard |
| Antigravity | `AGENTS.md` and `.agents/` | The same guard and skills |

A personal KB needs no team folder: a local folder with `mode: local`, and the agent starts in it.

## How many KBs

Make one KB per audience, not one per topic. Git has no per-file read permission, so everyone who can read the repository can read every note. See [One KB per audience](start-your-own-kb.md#one-kb-per-audience).

| Situation | KBs |
|---|---|
| One team, all notes readable by everyone on it | One KB, one domain per area of work |
| Company knowledge, plus a team that holds confidential notes | Two KBs: a company KB with `max_classification: internal`, and a team KB |
| Work for several clients | One KB per client. Never mix clients |
| Personal notes and team notes | Two KBs. Your personal KB in `local` mode |

Do not split a KB only because it grows. Search, the indexes, and the graph work across the whole KB, and `keel` splits large domain indexes by itself.

## The layout inside a KB

keel fixes the top level, so every KB looks the same to every agent:

```text
my-kb/
  keel.yaml               settings
  kb/
    docs/<domain>/        notes: SOPs, policies, guides, FAQs, references
    decisions/<year>/     decisions, written once and then superseded, never edited
    sources/<domain>/     pointer cards and connector cards for other systems
    metrics/              metric definitions
    data-dictionary/      table and column definitions
    glossary.md           terms and aliases
  raw/                    original files, never edited
  inbox/                  files waiting to be added
  evals/golden.jsonl      test questions for search
```

You choose two things: the domains, and the doc types.

### Domains

A domain is one folder under `kb/docs/` and one value of the `domain` field. Pick domains by who owns the knowledge, not by document type.

- Start with 3 to 5 domains. Add one only when real docs need it. Diátaxis gives the same advice: do not create empty sections up front.
- Stay at 10 domains or fewer. With more, people and agents spend longer choosing where a doc goes. Johnny.Decimal uses the same limit of 10 for the same reason.
- List them in `keel.yaml`, for example `domains: [sales, finance, operations]`. Lint then rejects a typo in a `domain` field.
- Never nest domains. Use the doc type and the graph relations for structure inside a domain.

### Doc types

The type is a field, not a folder. `keel new <type> --domain <d> --slug <s>` puts the file in the right folder.

| Type | Write it for | Example title |
|---|---|---|
| `sop` | Steps someone follows | "Process a refund" |
| `policy` | A rule and who it applies to | "Refund approval limits" |
| `guide` | How something works, and why | "How payouts reach the bank" |
| `reference` | Facts to look up | "Service ports and owners" |
| `faq` | Short questions and answers | "Shipping FAQ" |
| `decision` | A choice, its reason, and what it replaced | "Use one KB per client" |
| `metric` | One number and how it is computed | "Net sales" |
| `source` | Where data lives in another system, and who owns it | "Payroll system" |
| `note` | Anything that fits no other type | "Meeting notes, 2026-12-14" |

## Example: software engineering team

Use the services or areas the team owns as domains.

```text
kb/
  docs/
    payments/             payments-restart-a-stuck-payout.md     (sop)
                          payments-how-payouts-reach-the-bank.md (guide)
                          payments-service-overview.md           (reference)
    platform/             platform-rotate-database-credentials.md (sop)
    oncall/               oncall-escalation-policy.md            (policy)
                          oncall-2026-11-03-payout-outage.md     (note)
  decisions/2026/         payments-use-postgres-for-the-ledger.md
  sources/platform/       platform-grafana.md                    (source, connector card)
  metrics/                payments-payout-success-rate.md
```

- Runbooks are `sop` docs. Title them with a verb.
- Architecture decisions are `decision` docs. When a decision changes, write a new one. Set the old one to `status: superseded` with `superseded_by: <new id>`, and keep its text. This follows the ADR practice of keeping reversed decisions and marking them superseded.
- Incident reviews are `note` docs in an `oncall` domain. Link them to the service with `related`.
- Dashboards, clusters, and databases are connector cards in `sources/`. The agent then queries them with the card's rules. See [Connector cards](../reference/doc-format.md#connector-cards).
- Design docs that change with every pull request stay in the code repository. Put the lasting answer, "how payouts work", in the KB.

## Example: business or operations team

Use the functions of the company as domains. The [demo KB](../getting-started/first-steps.md) uses this layout.

```text
kb/
  docs/
    company/              company-about-acme-bikes.md
    sales/                sales-process-a-refund.md              (sop)
                          sales-handle-a-warranty-claim.md       (sop)
    finance/              finance-close-the-day.md               (sop)
                          finance-approval-limits.md             (reference)
    operations/           operations-receive-a-bike-for-service.md (sop)
  decisions/2026/         finance-pay-suppliers-weekly.md
  sources/hr/             hr-staff-roster.md                     (source)
  sources/sales/          sales-pos-system.md                    (source)
  metrics/                sales-net-sales.md
  data-dictionary/        data-orders.md
```

- Most docs are `sop` and `policy` docs. One SOP covers one task, start to end.
- Personal data stays in the system that holds it. Write a `source` card that says where it is and who owns it.
- Put the numbers people ask about in `metrics/`, so every answer uses the same definition.

## Example: one person

Use the areas of your work and life as domains, for example `work`, `home`, `money`, `learning`. Use `mode: local`.

- A project is a `note` with `status: active`. When it ends, set `status: archived` instead of moving it. The link and the id stay the same.
- Keep each domain about one ongoing responsibility. This is the "areas" idea from the PARA method.

## Names and size

Agents read file names and folders before they read content, so names are part of the structure.

- The file is `<id>.md`, and `keel new` makes the id `<domain>-<slug>`. The id never changes. Rename the title, not the id.
- An SOP title starts with a verb: "Process a refund", not "Refunds".
- One topic per doc, under about 800 words. Lint warns above 1,500 words. Split by topic, never into "part 1" and "part 2".
- Put the words people search for in `aliases` and in `kb/glossary.md`, in every language in `keel.yaml`.

## Sources

| Advice | Source |
|---|---|
| Agents load `CLAUDE.md` from the start folder and its parents, and nested files only on demand | [Claude Code memory](https://code.claude.com/docs/en/memory) |
| Start folder, `--add-dir`, `additionalDirectories`, and search that respects `.gitignore` | [Claude Code, large codebases](https://code.claude.com/docs/en/large-codebases) |
| `--add-dir` for Codex and Antigravity | `codex --help` (0.177.4) and `agy --help` (1.5.30) |
| An Antigravity project holds several folders | [Antigravity projects](https://antigravity.google/docs/projects) |
| Submodule pitfalls | [Pro Git, Submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules) |
| Codex reads `AGENTS.md` from the repository root down to the start folder, up to 32 KiB | [Codex AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| Antigravity scans the workspace folder and its parents | [Antigravity customization discovery](https://antigravity.google/docs/customization-discovery/) |
| The nearest `AGENTS.md` wins in a monorepo | [agents.md](https://agents.md/) |
| Do not create empty sections up front | [Diátaxis](https://diataxis.fr/how-to-use-diataxis/) |
| At most 10 choices per level | [Johnny.Decimal](https://johnnydecimal.com/10-19-concepts/11-core/11.01-introduction/) |
| Organize by what you act on: projects, areas, resources, archives | [PARA](https://fortelabs.com/blog/para/) |
| Keep reversed decisions and mark them superseded | [Nygard, Documenting Architecture Decisions](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) |
| File names and folders are signals for agents | [Anthropic, Effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) |
