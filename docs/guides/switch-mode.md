# Switch between local and git

A KB has one mode, set in `keel.yaml`. `keel mode` switches it and does the setup that the new mode needs. Your notes, `raw/`, and the history stay.

| | `local` | `git` |
|---|---|---|
| For | One person, personal notes | A team, or anyone who wants history and review |
| Saving | The agent saves and tells you what changed | The agent shows the change, then commits or proposes it after your yes |
| Required note fields | 5 | 11: also owner, sources, classification, and review dates |

## See the mode

```sh
keel mode
```

It prints `mode: local` or `mode: git`.

## From local to git

```sh
keel mode git
```

keel then:

1. Sets `mode: git` in `keel.yaml`. Every other line stays.
2. Adds the checks for pull requests, `.github/workflows/keel.yml`.
3. If the folder is not a git repository yet, runs `git init -b main` and makes a first commit.
4. If it is one already, lists the files that changed in local mode and are not committed yet.
5. Runs `keel lint`. Notes from local mode often miss fields that git mode needs. keel says how many errors it found, so you can ask your agent to fill them.

Before it starts, keel checks that git knows your name. If not, it stops, changes nothing, and shows the two `git config` commands.

To share the KB, create an empty private repository on GitHub or GitLab, then run in the KB folder:

```sh
git remote add origin git@github.com:org/my-kb.git
git push -u origin main
```

Then follow [Create: team](start-your-own-kb.md#create-team) from step 3.

## From git to local

```sh
keel mode local
```

keel first checks for work that exists only on your computer:

- Commits that are not pushed.
- A proposal branch from `keel propose` that is not pushed.

If it finds one, it stops and changes nothing. Push the work, or let it land through its pull request, then run `keel mode local` again. To switch anyway, run `keel mode local --force`. The commits stay in git, keel only stops using them.

When the check passes, keel:

1. Switches back to `main` if you are on a proposal branch, unless that branch has changes that are not committed.
2. Sets `mode: local` in `keel.yaml`.
3. Removes `.github/workflows/keel.yml`, if keel wrote it.

From then on, keel and your agent never run git in this folder. New changes stay in the folder, not committed. The git history and the `.git` folder stay, so you can switch back at any time.

## In a team

`mode` is part of `keel.yaml`, and `keel.yaml` is committed. So the mode is one setting for the whole team, not one per person.

- If you commit `mode: local`, your teammates get it on their next `keel sync`, and their agents stop proposing changes.
- To keep personal notes next to a team KB, make a second KB in local mode instead. See [One KB per audience](start-your-own-kb.md#one-kb-per-audience).

## Check the result

```sh
keel doctor
```

In git mode, doctor warns when files in the KB are changed but not committed or proposed. In local mode inside a git repository, it notes that keel does not run git there.

## Who can switch

Only you. Your agent never runs `keel mode` unless you ask, and it cannot edit `keel.yaml`.
