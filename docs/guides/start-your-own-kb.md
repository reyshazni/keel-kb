# Create or join a KB

| You want to | Go to |
|---|---|
| Start a new KB for yourself | [Create: personal](#create-personal) |
| Start a new KB for a team | [Create: team](#create-team) |
| Start a KB in a folder that already has code or an earlier wiki | [Create: in an existing folder](organize-your-kb.md#set-up-in-a-folder-you-already-use) |
| Use a KB that your team already made | [Join](#join) |

Both modes keep your original files unchanged, stop on conflicts, and cite sources in every answer.

| | Personal | Team |
|---|---|---|
| Mode | `local`: the agent saves and tells you what changed | `git`: the agent shows each change, and saves after your yes |
| Change later | `keel mode git` | `keel mode local` |
| Needs | keel and an agent | keel, an agent, git, and a private repository on GitHub or GitLab |
| Where you start the agent | The KB folder | The team folder that holds the KB and the code |

## Create: personal

```sh
keel init my-notes --mode local
cd my-notes
claude          # or codex, or agy
```

1. Open `keel.yaml` in any text editor. Set `name`, and list your topics as `domains`, for example `domains: [cooking, reading, travel]`.
2. Tell the agent what you know, or give it your files. See [Add knowledge](add-knowledge.md).

You can keep the folder anywhere, also in iCloud or Dropbox.

## Create: team

One person, the KB owner, does this once. If git does not know your name yet, run this first:

```sh
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

keel uses this name as the owner and author of what you add. Without it, keel uses your computer login name.

```sh
mkdir payments-team
cd payments-team
keel init team-kb --mode git
```

1. Open `team-kb/keel.yaml`. Set `name` and `domains`. List the team's code repositories:

    ```yaml
    domains: [payments, platform, oncall]
    repos: [git@github.com:org/payments-service.git, git@github.com:org/platform-infra.git]
    ```

2. Make `team-kb` a private repository. On GitHub, create an empty private repository named `payments-team-kb`, then run:

    ```sh
    cd team-kb
    git init -b main
    git add -A
    git commit -m "first commit"
    git remote add origin git@github.com:org/payments-team-kb.git
    git push -u origin main
    cd ..
    ```

3. Set up the team folder, then start your agent there:

    ```sh
    keel workspace
    claude          # or codex, or agy
    ```

4. Send your teammates the repository URL and a link to [Join](#join).

## Join

Your team already has a KB repository. Ask the KB owner for its URL. You need keel, an agent, and git, see [Installation](../getting-started/installation.md).

If git does not know your name yet, run the two `git config` commands from [Create: team](#create-team). `keel propose` and `keel sync` stop and show them when git cannot tell who you are.

```sh
mkdir payments-team
cd payments-team
git clone git@github.com:org/payments-team-kb.git team-kb
keel workspace
```

`keel workspace` clones the team's code repositories from `keel.yaml` next to `team-kb`, and sets up the team folder for your agent. Then start your agent and do the one-time trust step, as in section 5 of [Installation](../getting-started/installation.md#5-start-your-agent-in-the-demo):

```sh
claude          # or codex, or agy
```

If you already have some of the code repositories cloned elsewhere, `keel workspace` still clones its own copies into the team folder, so the paths are the same for everyone.

## Every day, in a team

```sh
cd payments-team
claude          # or codex, or agy
```

Ask questions, add knowledge, and change code in one session. Your agent follows these steps, and you can run them yourself:

| When | Command | What it does |
|---|---|---|
| Start of the session | `keel sync` | Merges the team's latest KB into your branch. If your last proposal is merged, it switches back to `main` first |
| You changed knowledge | `keel propose --branch kb/<topic> --summary "<what changed>, source: <source>"` | Commits only the KB's files on a new branch. Your summary becomes the pull request text |
| After propose | `git -C team-kb push -u origin kb/<topic>`, then `gh pr create --fill` inside `team-kb` | Sends the branch for review. The agent asks you before it pushes |
| The pull request shows a conflict | `keel sync` on that branch, then `git -C team-kb push` | Brings the branch up to date |

When a teammate adds a repository to `repos:`, run `keel sync`, then `keel workspace`.

### When keel sync finds a conflict

Two people changed the same knowledge. keel never picks one silently.

- Files that keel generates, such as `kb/index.md`, are rebuilt with `keel index`. You do nothing.
- `raw/MANIFEST.csv` keeps the rows of both people, because `.gitattributes` marks it `merge=union`. If both people captured the same file, `keel lint` warns about the second row. Delete one of them.
- A note that both people changed stops the sync. The note holds both versions between `<<<<<<<` and `>>>>>>>`. Your agent shows you both, you pick the right one with its owner, and the agent runs `keel sync --continue`. To go back instead, run `keel sync --abort`.
- A binary file, such as a PDF in `raw/`, or a file that one person deleted, has no markers. Keep one side with `git checkout --ours -- <path>` (yours) or `git checkout --theirs -- <path>` (the team's), then run `git add <path>`. To delete the file instead, run `git rm <path>`. Then run `keel sync --continue`.

### Protect main

On GitHub, open the repository settings, then Branches, and add a rule for `main`:

- Require a pull request before merging.
- Require status checks to pass, and pick the `kb` check from `.github/workflows/keel.yml`.
- Require branches to be up to date before merging.

Then nothing reaches `main` without review and a passing `keel lint`.

See [Organize your KB](organize-your-kb.md) for the layout, the reasons behind it, and how to pick domains.

## What keel init makes

| File | What it is | Who changes it |
|---|---|---|
| `keel.yaml` | Name, mode, agents, repos, domains, masking, search settings | You |
| `kb/glossary.md` | Your terms and their aliases | You and your agent |
| `evals/golden.jsonl` | Questions that check search | You |
| `README.md` | What this folder is and how to use it | You |
| `AGENTS.local.md` | Your own rules for the agent | You |
| `AGENTS.md`, `.agents/skills/`, and each agent's files | How agents use the KB, and the guard that blocks writes to `raw/` | keel, on `keel upgrade` |
| `.github/workflows/keel.yml` (git mode) | Checks on every pull request | keel, on `keel upgrade` |
| `.gitignore`, `.gitattributes` | Keeps caches out of git. Keeps the rows of both people in `raw/MANIFEST.csv` on a merge | keel adds its lines, never removes yours |

In a terminal, `keel init` asks for the mode and the agents. Keep all 3 agents for a team, because teammates use different ones. To skip the questions, pass `--mode` and `--agents`. See [Choose your agents](agents.md).

If the folder already has an `AGENTS.md`, `CLAUDE.md`, or `.claude/settings.json`, `keel init` stops and lists them, and changes nothing. Move your rules into `AGENTS.local.md`, delete the old files, then run it again.

## Check that search finds the right notes

When you have a few notes, add 5 real questions to `evals/golden.jsonl`, one per line:

```json
{"q": "my bread ratio", "expect_ids": ["cooking-sourdough-ratio"]}
```

Then run `keel eval`. It shows how many questions find the right note.

## One KB per audience

Git has no per-file read permission. Anyone who can read the repository can read every note in it.

- Make one KB per audience: one for you, one per team, one per client. Never mix personal notes and client work.
- Set `max_classification` in `keel.yaml` to the highest level that audience can read. Lint fails on any doc above it.
- Keep a `git` mode repository private if it holds anything personal or confidential.

## Next

- [Organize your KB](organize-your-kb.md): the team layout, and how to pick domains.
- [Add knowledge](add-knowledge.md): tell the agent what you know, or give it files.
- [Upgrade](upgrade.md): get new keel versions without touching your notes.
