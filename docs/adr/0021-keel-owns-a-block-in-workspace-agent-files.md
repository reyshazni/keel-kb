# 21. keel owns a block in the workspace agent files

Date: 2026-12-24. Status: accepted. Amends [ADR 0007](0007-package-and-kb-folder.md) for the workspace folder.

## Context
- Before 1.5.0, `keel workspace` and `keel upgrade` owned the whole workspace `CLAUDE.md` and `AGENTS.md`. A rule that a user added there was lost on the next run, with no backup.
- People already have their own `CLAUDE.md` and `AGENTS.md`, often with no git history, and the files keep changing as they work.
- Codex reads one `AGENTS.md` per folder, so keel cannot put its text in a second file next to the user's.

## Decision
- keel owns only the text between `<!-- BEGIN:keel -->` and `<!-- END:keel -->`. Each marker counts only alone on its own line, indented 0 to 3 columns, outside a fenced code block. Every other byte is user text.
- One marker missing, two blocks, or the markers in the wrong order: keel stops, changes no workspace file, and names the file.
- keel adds its block at the end of the file, so the user's title and first lines stay first. A block at the top always fits the Codex limit, but it pushes keel's text ahead of the user's. If the file has a code fence that never closes, keel stops instead, because a block after the fence sits inside it.
- When keel first adds its block to a file that holds user text, it copies the file to `<name>.keel-backup-YYYYMMDD`, with `-2`, `-3` when the name is taken. It never overwrites a backup and makes no second backup of the same file. keel's own files get no backup.
- When keel writes its block again, it makes no backup. Text outside the block stays. An edit inside the block is replaced and is lost.
- keel also backs up a settings file when it first changes one that holds user entries. A 1.4.0 conversion backs up a file when user text or entries remain.
- Agents can edit the workspace `CLAUDE.md` and `AGENTS.md`. The write guard still blocks keel's record of the workspace, the workspace settings and hook files, `.mcp.json`, the `kb-*` skills, and everything it guards in the KB folder.
- A link to a file outside the workspace: on a normal run, keel writes its block through the link and prints a note. When an agent is removed, keel leaves that file as it is and prints a note, because another workspace can use it. A link inside the workspace stays, and its target loses keel's part.
- keel decides once whether Claude Code loads the workspace `AGENTS.md`, from the state before it adds its block, and records the decision (ADR 0022). Later runs keep it.
- The KB folder is unchanged: keel owns its `AGENTS.md` and `CLAUDE.md` in full, as ADR 0007 says. Rules for one KB go in `AGENTS.local.md`.

## Rejected
- keel owns the whole file and the user's rules go in a separate file. The files keep evolving, and Codex reads one file per folder.
- Overwrite the file and keep one `.bak` with a fixed name. Replacing the user's file is the problem. A fixed name also lets a stale backup overwrite a newer one.
- Keep the files blocked for agents. The user wants rules to change through the agent.

## Consequences
- An agent can edit or delete the block. `keel doctor` reports it and the next `keel workspace` or `keel upgrade` restores it.
- A user rule can conflict with a keel rule. The block tells the agent to ask the user before it follows either one.
- Two workspaces that link `AGENTS.md` or `CLAUDE.md` to one outside file replace each other's block on each run. keel prints a note and does not refuse.
- Codex reads 32 KiB in total. When `codex` is in `agents:`, keel warns when `AGENTS.md` is larger, and when an `AGENTS.override.md` hides it.
