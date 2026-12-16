# Create or join a KB

| | Personal | Team |
|---|---|---|
| Mode | `local`: the agent saves, then reports | `git`: the agent commits after your yes |
| Needs | keel and an agent | Also git and a private repository |
| Start the agent in | The KB folder | The team folder |

For a folder that already holds code or a wiki, see [Set up in a folder you already use](organize-your-kb.md#set-up-in-a-folder-you-already-use).

## Create: personal

```sh
keel init my-notes --mode local
cd my-notes
claude          # or codex, or agy
```

Set `name` and `domains` in `keel.yaml`. Then [add knowledge](add-knowledge.md).

## Create: team

The KB owner does this once.

1. If git does not know your name, set it. keel uses it as the owner of what you add.

    ```sh
    git config --global user.name "Your Name"
    git config --global user.email "you@example.com"
    ```

2. Make the team folder and the KB.

    ```sh
    mkdir payments-team && cd payments-team
    keel init team-kb --mode git
    ```

3. Set `name`, `domains`, and `repos` in `team-kb/keel.yaml`.

    ```yaml
    domains: [payments, platform, oncall]
    repos: [git@github.com:org/payments-service.git]
    ```

4. Create an empty private repository. Push the KB to it.

    ```sh
    cd team-kb
    git init -b main && git add -A && git commit -m "first commit"
    git remote add origin git@github.com:org/payments-team-kb.git
    git push -u origin main
    cd ..
    ```

5. Set up the team folder, then start your agent.

    ```sh
    keel workspace
    claude
    ```

6. Protect `main`. Require a pull request, the `kb` status check, and an up-to-date branch.
7. Send teammates the repository URL and a link to [Join](#join).

## Join

Install keel, an agent, and git, see [Installation](../getting-started/installation.md). Set your git name as in [Create: team](#create-team).

```sh
mkdir payments-team && cd payments-team
git clone git@github.com:org/payments-team-kb.git team-kb
keel workspace
claude
```

`keel workspace` clones each repository in `repos:` next to `team-kb`. Then do the [one-time trust step](agents.md#trust-the-hook-once).

## Every day, in a team

The agent runs these steps. You can run them too.

| When | Command |
|---|---|
| Session start | `keel sync`: merges the team's latest KB. After a merged proposal, it switches to `main` |
| After a knowledge change, `publish: pr` | `keel propose --branch kb/<topic> --summary "<change>, source: <source>"`, then `git -C team-kb push -u origin kb/<topic>` and `gh pr create --fill` in `team-kb` |
| After a knowledge change, `publish: push` | `keel propose --summary "<change>, source: <source>"`: commits, merges the team's changes, and pushes to the default branch |
| Conflict | `keel sync` shows both versions. Pick one, then `keel sync --continue`. With `publish: push`, run `keel propose` again |
| New entry in `repos:` | `keel sync`, then `keel workspace` |

`keel sync` needs a remote named `origin` and no uncommitted KB changes.

### When keel sync finds a conflict

- keel rebuilds generated files, such as `kb/index.md`.
- `raw/MANIFEST.csv` keeps both rows. If `keel lint` warns about a duplicate, delete one.
- A note both people changed holds both versions between `<<<<<<<` and `>>>>>>>`. Keep one with its owner, then run `keel sync --continue`.
- For a binary or deleted file, run `git checkout --ours -- <path>` or `--theirs`, then `git add <path>`. To delete the file, run `git rm <path>`. Then run `keel sync --continue`.

Run `keel sync --abort` to undo a stopped sync.

## Switch mode

```sh
keel mode              # prints the mode
keel mode git
keel mode local
```

`keel mode` sets `mode:` in `keel.yaml` and runs `keel upgrade`. Notes, `raw/`, and git history stay.

- To git: keel adds the CI workflow. In a folder with no repository, it runs `git init -b main` and commits. It then reports lint errors for fields git mode needs. To share the KB, follow [Create: team](#create-team) from step 4.
- To local: keel stops if commits exist only on this computer. `--force` skips this. keel removes the workflow and stops running git.
- The mode is one setting for the whole team, because `keel.yaml` is committed.
- Only you switch it. The guard blocks the agent from `keel.yaml`.

Run `keel doctor` to check the result.

## What keel init makes

| File | Who changes it |
|---|---|
| `keel.yaml`, `README.md`, `AGENTS.local.md` | You |
| `kb/glossary.md` | You and the agent |
| `AGENTS.md`, skills, hooks, CI workflow | keel, on `keel upgrade` |
| `.gitignore`, `.gitattributes` | keel adds lines, keeps yours |

`keel init` stops, and changes nothing, if the folder has an `AGENTS.md`, `CLAUDE.md`, or `.claude/settings.json` that keel did not write. Move your rules into `AGENTS.local.md` first.

## Check search

Ask your agent 3 or 4 real questions. If it misses a note you know exists, add the words people use to that note's `aliases` and to `kb/glossary.md`.

## One KB per audience

Anyone who can read the repository can read every note.

- Make one KB per audience: you, a team, or a client.
- Set `max_classification` to the highest level that audience can read. Lint fails on a doc above it.
- Keep `git` mode repositories private.
