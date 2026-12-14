# Organize your KB

This page answers three questions: where the KB folder lives, how many KBs you need, and how to lay out the folders inside one. It ends with layouts for an engineering team, a business team, and one person.

## Recommended setup for a team

Make one central KB per team, in its own repository. Group it with the team's code repositories in one workspace folder. Do not make one KB per repository or per service.

```text
~/work/payments-team/            the workspace: a plain folder, not a repository
  team-kb/                       the central KB: its own git repository, made with keel init --mode git
  repos/
    payments-service/            a code repository
    platform-infra/              a code repository
    mobile-app/                  a code repository
  archive/
    old-wiki/                    an earlier wiki, read-only after keel import
```

- One workspace folder per team. If you work with two teams, make `~/work/<team>/` for each.
- The KB sits at the top of the workspace, so every repository finds it at the same path: `../../team-kb`.
- Do not put the KB inside `repos/`, and do not make the workspace a git repository. The KB has its own history and its own readers.

| | One central KB per team | One KB per repository or service |
|---|---|---|
| A question that crosses services | One search finds it | You must know which KB to open |
| Graph links between services | Work | Break at the KB border |
| Glossary and metric definitions | One of each | One per KB, and they drift apart |
| Owner and review | One place | Spread out, and they go stale |

Put each kind of knowledge in one place:

| Knowledge | Where | Examples |
|---|---|---|
| How the team runs, fixes, and decides things | The team KB | Runbooks, on-call, decisions, how a flow works, who owns what |
| Facts that change with each code change | The code repository | README, setup, API docs, code comments |
| Notes that some readers must not see | A separate KB | A client KB, a confidential KB |

### Where to run what

| Task | Start the agent in | Commands |
|---|---|---|
| Ask the KB, add or fix knowledge | `team-kb/` | The agent runs `keel search`, `keel get`, and the `kb-*` skills |
| Change code, and look up team knowledge on the way | `repos/<repo>/` | `keel -C ../../team-kb search "..."`, then `keel -C ../../team-kb get <id>` |
| Work across several repositories | `~/work/payments-team/` | `keel -C team-kb search "..."` |
| Check the KB before a merge | CI of `team-kb` | `keel index`, `keel lint`, `keel eval`, from `.github/workflows/keel.yml` |

- Reading works from anywhere with `keel -C <path to the KB>`. Read with `get`, because the paths in the output are relative to the KB folder.
- Writing happens only with the agent started in `team-kb/`. Only there does the agent load the KB's skills, the write guard, and the review flow.
- Add one line to the `AGENTS.md` of each code repository: "For team knowledge, run `keel -C ../../team-kb search` first, and read with `keel -C ../../team-kb get <id>`. To change knowledge, ask the user to open `team-kb`."

### Move an earlier wiki in

```sh
cd team-kb
keel import ../archive/old-wiki          # dry run: shows every page, link, and source it cannot move
keel import ../archive/old-wiki --apply
keel index && keel lint
```

Then make the old wiki read-only, so nobody adds to two places.

## Where the KB lives

| Where | Use it for | How you open it |
|---|---|---|
| Its own git repository | A team or company KB. The recommended default | Open the repository in your agent |
| A `kb/` folder inside a code repository | The knowledge of one service or one codebase, reviewed with the code | `cd kb`, then start your agent there |
| A local folder, `mode: local` | Personal notes on one device | Open the folder in your agent |

Always start your agent in the KB folder itself, the folder with `keel.yaml`. Agents load their project files from the folder you open:

| Agent | What it loads from the folder you open | What it misses if you open a parent folder |
|---|---|---|
| Claude Code | `CLAUDE.md` and the hook in `.claude/settings.json` | The KB's `CLAUDE.md` loads only after the agent touches a file in the KB. The KB's hook does not load |
| Codex | `AGENTS.md` files from the repository root down to the folder you open | The KB's `AGENTS.md` and `.codex/hooks.json` |
| Antigravity | `AGENTS.md` and `.agents/` in the folder you open and its parent folders | The KB's `AGENTS.md`, skills, and hook |

So if your KB is `kb/` in a code repository, run `cd kb && claude`, not `claude` at the repository root. `keel` commands work from any folder inside the KB, and `keel -C kb <command>` works from the repository root.

A KB inside a code repository has one more cost: the code and the knowledge share one review process and one set of readers. If people outside the engineering team need the knowledge, give it its own repository.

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
| Codex reads `AGENTS.md` from the repository root down to the start folder, up to 32 KiB | [Codex AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| Antigravity scans the workspace folder and its parents | [Antigravity customization discovery](https://antigravity.google/docs/customization-discovery/) |
| The nearest `AGENTS.md` wins in a monorepo | [agents.md](https://agents.md/) |
| Do not create empty sections up front | [Diátaxis](https://diataxis.fr/how-to-use-diataxis/) |
| At most 10 choices per level | [Johnny.Decimal](https://johnnydecimal.com/10-19-concepts/11-core/11.01-introduction/) |
| Organize by what you act on: projects, areas, resources, archives | [PARA](https://fortelabs.com/blog/para/) |
| Keep reversed decisions and mark them superseded | [Nygard, Documenting Architecture Decisions](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) |
| File names and folders are signals for agents | [Anthropic, Effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) |
