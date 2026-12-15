# 9. Team sync by merge, generated files rebuilt

Date: 2026-12-15. Status: accepted.

## Context
- In git mode, several people change one KB. Nothing told them to pull, and nothing handled a conflict.
- `kb/index.md`, `kb/docs/*/INDEX*.md`, and `registry.yaml` are generated and committed. Two branches that add notes always conflict in them, and git can also merge them line by line into a wrong index without a conflict.
- `raw/MANIFEST.csv` only gets new rows. Two people who add a file both append a row at the end.
- Most users are not engineers. A rebase replays each commit and can stop once per commit.

## Decision
- `keel sync` fetches `origin` and merges the team branch (`origin/HEAD`, else `origin/main` or `origin/master`) into the current branch. It merges, it does not rebase, so a conflict stops once.
- After a merge, keel runs `keel index` and puts the rebuilt generated files into the merge commit. A conflict only in generated files resolves itself. This follows the npm advice for lockfiles: run the generator again, never merge its output by hand.
- `.gitattributes` marks `raw/MANIFEST.csv` as `merge=union`, a built-in git driver, so it works in every clone and on GitHub with no setup.
- A conflict in a note stops the sync with both versions in the file. The user picks one, then `keel sync --continue`, or goes back with `--abort`. keel never picks a version.
- When the current proposal branch is merged, also by squash, or its pushed copy is gone, sync switches to the team branch first.
- keel never pushes. The agent asks the user before any push.

## Consequences
- One command for the whole lifecycle: sync at the start, propose at the end.
- `union` can leave manifest rows in any order. keel reads rows by path, so the order does not matter.
- Sync refuses to run with tracked changes that are not committed, so a merge never mixes with half-done work.
- Sources: git-scm `git pull` and `gitattributes`, GitHub flow and protected branches, npm lockfile conflicts.
