# Upgrade

keel is the tool. Your KB is a folder. You upgrade the tool, then refresh the few files keel manages in the folder. Your notes never change.

```mermaid
flowchart LR
  U["uv tool upgrade keel-kb"] --> C["keel upgrade --check"]
  C -->|shows the diff| A["keel upgrade"]
  A --> L["keel lint"]
```

## Upgrade keel

```sh
uv tool upgrade keel-kb      # the newest keel, inside the range you installed
keel --version
```

To stay on bug fixes only, install with a range: `uv tool install "keel-kb>=0.2,<0.3"`. `uv tool upgrade` then stays inside it.

## Refresh the files keel manages

```sh
cd my-kb
keel upgrade --check         # shows the diff, changes nothing
keel upgrade                 # writes the new versions
keel lint
```

| keel upgrade changes | keel upgrade never changes |
|---|---|
| `AGENTS.md`, `CLAUDE.md` | `kb/`, `raw/`, `evals/` |
| `.claude/skills/kb-*/SKILL.md`, `.claude/settings.json` | `keel.yaml` |
| `.github/workflows/keel.yml` (git mode) | `AGENTS.local.md`, `.claude/settings.local.json` |

Put your own agent rules in `AGENTS.local.md`, and your own Claude Code settings in `.claude/settings.local.json`. Claude Code merges it with `settings.json`. If you edit `AGENTS.md`, the next `keel upgrade` replaces your edit. In `git` mode, commit the upgrade like any other change. CI runs `keel upgrade --check` and fails when the files are out of date.

## Versions

keel uses [SemVer](https://semver.org): `MAJOR.MINOR.PATCH`.

| Version change | What it means for you |
|---|---|
| Patch, 0.2.0 to 0.2.1 | Bug fixes. Upgrade any time |
| Minor, 0.2 to 0.3 | New features. Before 1.0, it can also change the note format. The [changelog](https://github.com/reyshazni/keel-kb/blob/main/CHANGELOG.md) lists the upgrade steps first |
| Major, 1.x to 2.0 | Breaking changes, after 1.0 |

Each KB also has `format: 1` in `keel.yaml`. It changes only when the note format changes. If your KB has a newer format than your keel, keel stops and tells you to run `uv tool upgrade keel-kb`.

## Move from a copy of the keel-kb repository

Before 0.2, a KB lived inside a copy or fork of the keel-kb repository. To move to the package:

1. Install keel: `uv tool install keel-kb`.
2. Make a new folder with `keel init my-kb --mode git` (or `local`).
3. Copy `kb/`, `raw/`, and `evals/` from your old `kb_root` folder into it. Copy your `languages`, `domains`, `pii_packs`, and `review_months` into the new `keel.yaml`.
4. Move your own rules from the old `AGENTS.md` into `AGENTS.local.md`.
5. Run `keel index && keel lint && keel eval`.
6. In `git` mode, push the new folder to a new private repository. Archive the old copy.
