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

To stay on one minor version, install with a range, such as `uv tool install "keel-kb>=0.0,<0.1"`. `uv tool upgrade` then stays inside it. While keel is at 0.0.x, a patch can also add features or break things, so read the changelog first.

## Refresh the files keel manages

```sh
cd my-kb
keel upgrade --check         # shows the diff, changes nothing
keel upgrade                 # writes the new versions
keel lint
```

| keel upgrade changes | keel upgrade never changes |
|---|---|
| `AGENTS.md`, `.agents/skills/kb-*/SKILL.md` | `kb/`, `raw/`, `evals/` |
| Claude Code: `CLAUDE.md`, `.claude/skills/kb-*/SKILL.md`, `.claude/settings.json` | `keel.yaml` |
| Codex: `.codex/hooks.json` | `AGENTS.local.md`, `README.md` |
| Antigravity: `.agents/hooks.json` | `.claude/settings.local.json` |
| `.github/workflows/keel.yml` (git mode) | |
| `.gitignore` and `.gitattributes`: adds keel's lines that are missing, never removes yours | |
| The team folder's agent files, if `keel workspace` set it up | |

keel writes agent files only for the agents in `agents` in `keel.yaml`. Put your own agent rules in `AGENTS.local.md`. For your own agent settings, see [Choose your agents](agents.md#your-own-settings). If you edit a file keel manages, the next `keel upgrade` replaces your edit. In `git` mode, commit the upgrade like any other change. CI runs `keel upgrade --check` and fails when the files are out of date.

## Versions

keel uses [SemVer](https://semver.org): `MAJOR.MINOR.PATCH`.

| Version change | What it means for you |
|---|---|
| Patch, 0.0.1 to 0.0.2 | While at 0.0.x: any change, also a breaking one, marked "Breaking:" in the changelog. From 0.1.0 on: bug fixes only |
| Minor, 0.1 to 0.2 | New features. Before 1.0, it can also change the note format. The [changelog](https://github.com/reyshazni/keel-kb/blob/main/CHANGELOG.md) lists the upgrade steps first |
| Major, 1.x to 2.0 | Breaking changes, after 1.0 |

Each KB also has `format: 1` in `keel.yaml`. It changes only when the note format changes. If your KB has a newer format than your keel, keel stops and tells you to run `uv tool upgrade keel-kb`.

## Move from an LLM wiki

A Karpathy-style LLM wiki (pages with `[[wikilinks]]`, a `raw/` folder, `index.md`, `log.md`) moves with `keel import`. It reads the old wiki and never changes it.

```sh
keel init my-kb --mode git
cd my-kb
keel import ~/path/to/old-wiki            # dry run: report only
keel import ~/path/to/old-wiki --apply    # write
keel index && keel lint
```

| Old wiki | keel KB |
|---|---|
| Pages in `wiki/` or at the root, by folder | `kb/docs/<folder>/<id>.md`, the id from the file name. `--domain <name>` puts every page in one domain |
| `raw/` files | `raw/import/<wiki>/`, each with a sha256 in `raw/MANIFEST.csv` |
| `index.md`, `log.md` | Kept in `raw/import/<wiki>/` as history. keel builds its own index |
| `[[page]]`, `[[page\|text]]` | `[[id]]`, `text [[id]]` |
| `![[image.png]]` | A markdown image link into `raw/import/` |
| `sources` paths in `raw/` | The new `raw/import/...` paths, also paths with spaces |
| `sources` that name a page, such as `[[page]] Q6` | `related: [id]` |
| `related`, `superseded_by`, `depends_on`, `part_of`, `next`, `uses`, `contradicts` | The same fields, with the new ids |
| `sources` paths in a local git clone | `repo:<remote>@<commit>:<path>` |
| `(conf 0.9, src: X, 2026-11-02)` claim tags | Footnotes `[^s1]` with the date kept |
| Other frontmatter (`confidence`, `tags`, ...) | Kept as `x_confidence`, `x_tags`, never dropped |
| Sources keel cannot pin (live commands, missing clones) | Kept in `x_unresolved_sources` and listed in the report |

The report lists every link with no target, every source keel cannot pin, and every page or raw file with secrets or PII, with line numbers. A blocked file stops `--apply` until you fix it in the old wiki, accept a false positive with `pii_allow`, or pass `--skip-blocked`. An import never overwrites a doc that someone edited. See [Move an earlier wiki in](organize-your-kb.md#move-an-earlier-wiki-in) for how to read the report.

## Move from a copy of the keel-kb repository

Before keel was a package, a KB lived inside a copy or fork of the keel-kb repository. To move to the package:

1. Install keel: `uv tool install keel-kb`.
2. Make a new folder with `keel init my-kb --mode git` (or `local`).
3. Copy `kb/`, `raw/`, and `evals/` from your old `kb_root` folder into it. Copy your `languages`, `domains`, `pii_packs`, and `review_months` into the new `keel.yaml`.
4. Move your own rules from the old `AGENTS.md` into `AGENTS.local.md`.
5. Run `keel index && keel lint && keel eval`.
6. In `git` mode, push the new folder to a new private repository. Archive the old copy.
