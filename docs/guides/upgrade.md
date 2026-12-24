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

It rewrites `AGENTS.md`, the `kb-*` skills, each agent's hook file, `CLAUDE.md`, and `.github/workflows/keel.yml` in git mode. It adds missing lines to `.gitignore` and `.gitattributes`, and replaces the lines an older keel wrote there. If `keel workspace` set up the team folder, it refreshes those files too. See [The team folder](#the-team-folder).

It never changes `kb/`, `raw/`, `evals/`, `keel.yaml`, or `.claude/settings.local.json`. It writes `AGENTS.local.md` and `README.md` only when they are missing.

- In the KB, it deletes the files it wrote for an agent no longer in `agents:`, and prints each as `removed:`. The team folder differs, see below.
- In local mode, it deletes the workflow.
- It replaces your edits to a managed file in the KB. Put rules in `AGENTS.local.md`, see [Your own settings](agents.md#your-own-settings).
- It stops, and changes nothing, if a managed path holds a file keel did not write. The shared team folder files below are the exception.

In git mode, commit the upgrade. CI fails when `keel upgrade --check` finds a difference. This includes missing keel lines in `.gitignore` and `.gitattributes`, and a deleted `README.md` or `AGENTS.local.md`.

## The team folder

The team folder shares `AGENTS.md`, `CLAUDE.md`, and the agent settings files with you. keel never replaces them. It adds only its own part.

- In `AGENTS.md` and `CLAUDE.md`, your text stays byte for byte.
- In a settings file, every entry of yours stays, but the layout can change.

- keel owns one block in `AGENTS.md` and in `CLAUDE.md`. The block sits between `<!-- BEGIN:keel -->` and `<!-- END:keel -->`.
- A marker counts only when it is alone on its line, indented 0 to 3 columns, and outside a fenced code block. An example of the markers in a fence, or indented 4 columns or more, is your text.
- If a file has markers but not exactly one `BEGIN` line followed by one `END` line, keel stops and tells you to fix them.
- If keel must add a block and a code fence never closes, keel stops and changes nothing. Close the fence, then run keel again.
- keel merges each settings file by entry. It writes the file again as formatted JSON, so the layout can change.
- If the settings file of an agent in `agents:` has invalid JSON or bytes that are not UTF-8, keel stops before it writes any file.
- If that file belongs to an agent you removed from `agents:`, keel prints a note, leaves the file as it is, and goes on.
- When keel first adds its block to an `AGENTS.md` or `CLAUDE.md` that holds your text, it saves a copy as `AGENTS.md.keel-backup-20260115`. The date is the day of the run. A second copy on the same day ends in `-2`, then `-3`.
- When keel first changes a settings file that holds your entries, it saves a copy in the same way.
- keel makes one backup per file, and none for a file that holds only keel's text.
- When keel writes its block again, it makes no backup. Text outside the block stays. An edit inside the block is replaced and is lost.
- `.keel/workspace.json` records what keel added. If keel cannot read it, keel stops and tells you to delete it.

If you remove an agent from `agents:`, keel takes out only its own part:

- keel deletes a file only when nothing of yours is left, and prints `removed:`. This includes its `kb-*` skill files.
- A file that holds your text or entries keeps them, and shows as `change:`.
- A link inside the workspace stays, and its target loses keel's part.
- A link to a file outside the workspace does not change. keel prints a note. Remove keel's part from that file by hand if no other workspace uses it.

If two workspaces link `AGENTS.md` or `CLAUDE.md` to one outside file, each run replaces the block of the other workspace. keel prints a note and does not stop. A settings file that two workspaces share holds the entries of both.

To see the result first, run `keel workspace --check` or `keel upgrade --check`. The list shows `new:`, `change:`, `change (backup would be made):`, `emptied:`, and `removed:`. `keel upgrade --check` prints the backup line before the diff. `--check --diff` does not mark the backup.

`keel doctor` warns when the block is missing or changed, and when `disableAllHooks` is set. When `codex` is in `agents:`, it also warns about `AGENTS.override.md` and an `AGENTS.md` over 32 KiB.

### From keel 1.4.0

keel 1.4.0 wrote `AGENTS.md` and `CLAUDE.md` in the team folder as whole files. The next `keel workspace` or `keel upgrade` converts them, also when you renamed the KB folder. keel keeps every line you added. It makes a backup of a file when text or entries of yours remain after it takes out the lines that keel 1.4.0 wrote.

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
- Unknown frontmatter keeps its value as `x_<key>`. Sources keel cannot pin go in `x_unresolved_sources`, relations that name no page in `x_unresolved_<relation>`, and lines keel cannot read in `x_unread_frontmatter`.

To read the report, see [Move an earlier wiki in](organize-your-kb.md#move-an-earlier-wiki-in).

## Move from a copy of the keel-kb repository

1. Run `uv tool install keel-kb`.
2. Run `keel init my-kb`.
3. Copy `kb/`, `raw/`, and `evals/` from the old `kb_root` folder.
4. Copy `domains`, the masking keys, and `review_months` into the new `keel.yaml`.
5. Move your rules from the old `AGENTS.md` into `AGENTS.local.md`.
6. Run `keel migrate`, then `keel index && keel lint`.

To retire the old KB, you delete its folder yourself, in a terminal. The old KB's guard blocks an agent from deleting it, on purpose. Until you do, `keel workspace` asks which KB to use: run `keel -C new-kb workspace`.
