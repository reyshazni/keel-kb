# 22. keel records what it owns in the workspace

Date: 2026-12-24. Status: accepted.

## Context
- keel merges its entries into the user's workspace settings files and must later remove only its own. JSON has no comments, and an agent can reject a key it does not know.
- In 1.4.0 the workspace's KB was known only from the text of `AGENTS.md`, and keel found its own files by marker text anywhere in a file. A deleted line made the workspace look not set up, and a user's text with the same words made a file look like keel's.

## Decision
- keel keeps one record per workspace in `.keel/workspace.json`, in the workspace folder. It holds the KB folder name, the Claude Code loading decision (ADR 0021), the files keel backed up, and each settings entry keel added. It has a `version`, and keel refuses a newer one. keel also stops with an error when it cannot read the record, and the error says to delete the file.
- The record describes one workspace on one computer. It is never in the KB folder, so the KB's git never shares it.
- The write guard blocks the record file `.keel/workspace.json`. The `deny` rule of Claude Code covers the whole `.keel/` folder (`Edit(/.keel/**)`). So an agent cannot edit the record.
- Settings merge: keel always adds its guard hook and `deny` rules back. It adds its `allow` rules next to the user's. It sets `viewMode` and `outputStyle` only when the file has no value.
- keel removes an entry only when the record lists it and the file still holds the same value. An entry that was there before keel came is never in the record. A value that the user changed stays.
- keel removes recorded entries when a template drops them, and when the user takes an agent out of `agents:`. A settings file that holds only keel's entries is deleted. A file with other content stays, and a link inside the workspace stays with an empty JSON object. A file with no recorded entries is not changed.
- If the settings file of a removed agent is a link to a file outside the workspace, keel leaves the file as it is and prints a note. The record keeps the entries of that file, so that a later run can remove them. The record drops them once the file no longer holds them.
- The record names one KB folder. If that folder has no `keel.yaml` any more, the record is stale. Another KB can then set up the workspace. keel changes the name in the record and replaces the hook entries of the old KB. If the old KB folder still exists, keel refuses.
- A workspace from 1.4.0 or older has no record. keel reads its KB from the old first line of `AGENTS.md`, also when the KB folder was renamed since. It treats the entries it generated as its own, under the current KB name and the names in the old first line and the old hooks, removes the two retired `deny` rules on `AGENTS.md` and `CLAUDE.md` once, and writes the record. The record marks a conversion that is not complete, so a crashed one resumes. A user file with other content gets a backup first.
- In a settings file that is a link to a file outside the workspace, the conversion does not use the names in the hooks of that file. It also does not use the names in an `AGENTS.md` or `CLAUDE.md` that links outside, because they can belong to another workspace. It still uses the name in the old first line of an `AGENTS.md` or `CLAUDE.md` that is a real file in the workspace.

## Rejected
- A marker key or value inside the JSON. An agent can reject unknown keys, and the user can delete it.
- A hash of the whole file. Any user edit would break it.
- Deciding by file content on each run. This is the 1.4.0 failure.
- Storing the record in the KB folder. Git would share a fact about one computer with the whole team.

## Consequences
- Deleting `.keel/workspace.json` makes the next run treat each settings file as the user's. keel adds the entries that are missing and removes none. An entry that is already in the file counts as the user's, so it stays when an agent is removed.
- After the record is deleted, keel has no list of backups. At its next change it makes a new backup of a settings file that holds user entries, and of a `CLAUDE.md` or `AGENTS.md` that holds user text and no block. A file that already holds keel's block gets none.
- A workspace with no record names no KB, so any KB can claim it. The first `keel workspace` of that KB writes a new record. The hook of the old KB stays in the settings files as an entry of the user. keel reads the loading decision from the block in `CLAUDE.md` when it still imports `AGENTS.md`, and decides again if not.
- A crash between writing files and writing the record leaves keel's entries in the file and unrecorded. keel then keeps them on agent removal. This is the safe direction.
