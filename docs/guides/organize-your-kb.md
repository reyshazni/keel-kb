# Organize your KB

In short:

- One KB per team, in its own git repository, next to the team's code repositories.
- Start the agent in one place for everything: the KB. Add the code repositories to the same session with `--add-dir`.
- Inside the KB, 3 to 10 domains, chosen by who owns the knowledge.

## Recommended setup for a team

```text
payments-team/                 plain folder that groups the team's repositories, not a git repository
  team-kb/                     the KB: one git repository, made with keel init --mode git
  repos/
    payments-service/          code repository, its own git history and remote
    platform-infra/            code repository, its own git history and remote
  archive/
    old-wiki/                  an earlier wiki, read-only after keel import
```

Start every session in `team-kb/`, and add the code repositories you need:

```sh
cd payments-team/team-kb
claude --add-dir ../repos/payments-service --add-dir ../repos/platform-infra
```

| Agent | Command | Source |
|---|---|---|
| Claude Code | `claude --add-dir ../repos/<repo>` | [Claude Code, large codebases](https://code.claude.com/docs/en/large-codebases) |
| Codex | `codex --add-dir ../repos/<repo>` | `codex --help`: "Additional directories that should be writable alongside the primary workspace" |
| Antigravity | `agy --add-dir ../repos/<repo>`, or add the folders to the project in the app | `agy --help`, [Antigravity projects](https://antigravity.google/docs/projects) |

What you get in that one session:

- The KB's instructions, skills, and write guard load, because the session starts in the KB.
- The agent reads and changes code in the added repositories. The guard does not block code: it protects only the KB's `raw/`, caches, generated files, and keel's own files.
- Each repository keeps its own git. `git push` in `team-kb/` pushes knowledge only. The agent runs git for code with `git -C ../repos/<repo>`.
- The KB's `AGENTS.md` tells the agent to read each added repository's `AGENTS.md` or `CLAUDE.md` before it changes code there. Claude Code does not load those files from an added directory by default, so this step matters.

To skip typing `--add-dir` in Claude Code, list the repositories once in `team-kb/.claude/settings.local.json`. That file is yours, and git ignores it:

```json
{ "permissions": { "additionalDirectories": ["../repos/payments-service", "../repos/platform-infra"] } }
```

This setting gives file access only. It does not load the repositories' skills or `CLAUDE.md`, as `--add-dir` does.

### Why not the other layouts

| Layout | Problem | Source |
|---|---|---|
| Start the agent in `payments-team/` | The KB's instructions, skills, and guard live in `team-kb/`, so none of them load. Claude Code does not inherit project settings across folders | [Claude Code, large codebases](https://code.claude.com/docs/en/large-codebases) |
| Clone the code repositories inside the KB and ignore them in `.gitignore` | Claude Code's search respects `.gitignore`, so it cannot find the code | [Claude Code, large codebases](https://code.claude.com/docs/en/large-codebases) |
| Add the code repositories to the KB as git submodules | Detached HEAD, and every teammate must run `git submodule update`. A pushed KB that points to an unpushed submodule commit breaks for others | [Pro Git, Submodules](https://git-scm.com/book/en/v2/Git-Tools-Submodules) |
| Put the KB inside a code repository | The KB's guard and skills load only when the agent starts in the KB folder, and the KB shares the code's readers | [Claude Code memory](https://code.claude.com/docs/en/memory) |
| One KB per repository or service | Questions cross services. One search, one glossary, and one graph cannot span several KBs | keel's search and graph work inside one KB |

Other rules:

- Knowledge that changes with each code change stays in the code repository: README, setup, API docs.
- Make a second KB only for a different audience: a client, or confidential notes.

### Move an earlier wiki in

Run these in `payments-team/team-kb/`:

```sh
keel import ../archive/old-wiki          # dry run: lists every page, link, and source it cannot move
keel import ../archive/old-wiki --apply
keel index && keel lint
```

Then make the old wiki read-only, so nobody writes in two places.

## Why the agent starts in the KB folder

Agents load project files only from the folder you start them in, and from its parent folders. A folder below it does not count:

| Agent | Loads from the start folder | Misses when you start in a parent folder |
|---|---|---|
| Claude Code | `CLAUDE.md` and the hook in `.claude/settings.json` | The KB's hook. The KB's `CLAUDE.md` loads only after the agent touches a file in the KB |
| Codex | `AGENTS.md` from the repository root down to the start folder, and `.codex/hooks.json` | The KB's `AGENTS.md` and hook |
| Antigravity | `AGENTS.md` and `.agents/` in the start folder and its parents | The KB's `AGENTS.md`, skills, and hook |

A personal KB follows the same rule: a local folder with `mode: local`, and the agent starts in it.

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
  sources/platform/       platform-grafana.md                    (connector)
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
                          finance-approval-limits.md             (policy)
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
