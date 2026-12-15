# 10. An offline, redacted doctor report

Date: 2026-12-15. Status: accepted.

## Context
- keel has no server and no telemetry. When a user has a problem, the maintainer sees nothing.
- `npm doctor`, `brew doctor`, and `flutter doctor` check the setup and show a fix per problem. Homebrew asks users to paste `brew config` and `brew doctor` output into issues, and to remove credentials and private URLs by hand first.
- `vault debug` makes one consistent output to share, with a sanitized config, and records an error in a check instead of stopping.
- A KB holds client and company knowledge. Folder names, KB names, and remote URLs can name a client.

## Decision
- `keel doctor` runs every check locally. It makes no network call: git state comes from local refs, and the report says when the last fetch was.
- Checks: install and `PATH`, the KB config, managed files, each agent's hook (run exactly as the agent runs it, on a test write to `raw/`), the team folder, the search index and DuckDB, lint, eval, and git state.
- Each check is ✓, !, ✗, or a note, with the command that fixes it. A check that crashes becomes one ✗ line, and the other checks still run.
- The report removes what identifies a person or a client: the home folder, the KB path, the KB name, the user and host names, and the remote URL except its host. Lint messages keep their rule and drop the note, path, and value. Last, every PII rule keel has masks what is left.
- `keel doctor --copy` also copies the report with `pbcopy`, `wl-copy`, `xclip`, or `xsel`. Exit 1 if a check is ✗.

## Consequences
- A user can send the report as it is. The maintainer gets versions, setup, and which checks fail, without note content.
- The report cannot show what was redacted, so a problem that depends on a name needs a follow-up question.
- New features add their check here.
