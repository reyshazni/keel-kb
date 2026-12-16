# 16. Publish by pull request or by push

Date: 2026-12-16. Status: accepted. Amends ADR 0009.

## Context
- ADR 0009 says keel never pushes. A team that works on the default branch had no keel route: its agent wrote its own `git add -A && git push` rule into `AGENTS.local.md` and stopped using `keel propose`. That route skips lint, the KB-only commit, and the merge that rebuilds generated files.
- Teams review KB changes in two ways: pull or merge requests into a protected default branch, or direct pushes by trusted editors.

## Decision
- `keel.yaml` has a `publish` key, `pr` or `push`, default `pr`. `keel init` asks for it in a terminal, or takes `--publish`.
- `pr`: `keel propose` works as before. It commits on a new branch, and the agent asks the user before it pushes and opens the request.
- `push`: `keel propose` commits the KB paths on the default branch, runs the same merge as `keel sync`, then pushes to the default branch. The user's approval of the change covers the push. A note conflict stops it like a sync, and `keel propose` pushes after `keel sync --continue`.
- A rejected push, for example to a protected branch, stops with git's message and points to `publish: pr`.

## Consequences
- Both routes keep index, lint, the KB-only commit, and the generated-file merge.
- An agent never needs its own push rule. `kb-add` tells it to change the route only through `publish`.
