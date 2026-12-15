# Upgrade

Upgrade the keel tool, then refresh the files keel manages in each KB. Your notes never change.

```sh
uv tool upgrade keel-kb
cd my-kb
keel upgrade --check         # shows the diff, changes nothing
keel upgrade
keel lint
```

To stay on one minor version, install with a range: `uv tool install "keel-kb>=0.0,<0.1"`.

## What keel upgrade changes

It rewrites `AGENTS.md`, the `kb-*` skills, each agent's hook file, `CLAUDE.md`, and `.github/workflows/keel.yml` in git mode. It adds missing lines to `.gitignore` and `.gitattributes`, and replaces the lines an older keel wrote there. If `keel workspace` set up the team folder, it refreshes those files too.

It never changes `kb/`, `raw/`, `evals/`, `keel.yaml`, or `.claude/settings.local.json`. It writes `AGENTS.local.md` and `README.md` only when they are missing.

- It deletes its files for an agent no longer in `agents:`, also in the team folder, and prints each as `removed:`.
- In local mode, it deletes the workflow.
- It replaces your edits to a managed file. Put rules in `AGENTS.local.md`, see [Your own settings](agents.md#your-own-settings).
- It stops, and changes nothing, if a managed path holds a file keel did not write.

In git mode, commit the upgrade. CI fails when `keel upgrade --check` finds a difference.

## Migrate from keel 0.0.x

`keel lint` warns when `keel.yaml` uses old keys. keel still reads them. Run `keel migrate` once per KB, then commit:

- `pii_*` keys become a `masking:` block, for example `pii_mask` becomes `masking.style`.
- The `languages` key goes away. Search needs no language configuration.
- The `pii/` folder moves to `masking/`.

Then check these by hand:

- `owner:`: keel 0.0.x could write your login name there. Replace it with the team or person who owns the doc.
- In git mode, run `keel lint`. It names each note or original that git ignores, for example through a global `*.log` rule. An ignored file is never committed.

## Versions

keel uses [SemVer](https://semver.org). Read the [changelog](https://github.com/reyshazni/keel-kb/blob/main/CHANGELOG.md) before you upgrade.

- A patch holds bug fixes only. A minor version adds features and keeps your KB working.
- A major version can change the KB layout. The changelog marks it with "Breaking:" and gives the `keel migrate` step.
- `apiVersion: keel/v1` in `keel.yaml` changes only with the KB layout. keel stops on a KB with a newer one and tells you to upgrade.
- If teammates share a KB, everyone upgrades keel first. Then one person runs `keel migrate` and commits the result.

## Move from an LLM wiki

`keel import` moves a Karpathy-style LLM wiki into a KB. It never changes the old wiki, and never overwrites a doc that someone edited.

```sh
keel import ~/path/to/old-wiki            # dry run: report only
keel import ~/path/to/old-wiki --apply
keel index && keel lint
```

- Pages go to `kb/docs/<folder>/<id>.md`. `--domain <name>` puts them all in one domain.
- `raw/`, `index.md`, and `log.md` go to `raw/import/<wiki>/`, each with a sha256 in `raw/MANIFEST.csv`.
- `[[page]]` links become `[[id]]`. Claim tags become footnotes.
- Unknown frontmatter keeps its value as `x_<key>`. Sources keel cannot pin go in `x_unresolved_sources`.

To read the report, see [Move an earlier wiki in](organize-your-kb.md#move-an-earlier-wiki-in).

## Move from a copy of the keel-kb repository

1. Run `uv tool install keel-kb`.
2. Run `keel init my-kb`.
3. Copy `kb/`, `raw/`, and `evals/` from the old `kb_root` folder.
4. Copy `domains`, the masking keys, and `review_months` into the new `keel.yaml`.
5. Move your rules from the old `AGENTS.md` into `AGENTS.local.md`.
6. Run `keel migrate`, then `keel index && keel lint && keel eval`.

To retire the old KB, you delete its folder yourself, in a terminal. The old KB's guard blocks an agent from deleting it, on purpose. Until you do, `keel workspace` asks which KB to use: run `keel -C new-kb workspace`.
