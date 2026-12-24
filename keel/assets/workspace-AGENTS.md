# Workspace

Start your agent in this folder. It holds one knowledge base and the team's code repositories. This folder is not a git repository: `{{kb}}/` and each code repository have their own git.

| Folder | What it is |
|---|---|
| `{{kb}}/` | The knowledge base. Follow `{{kb}}/AGENTS.md` and `{{kb}}/AGENTS.local.md` for every question and every change to knowledge |
{{repos}}

- `keel` finds `{{kb}}/` from here. Paths it prints are relative to `{{kb}}/`. Add the prefix here: `kb/docs/x.md` is `{{kb}}/kb/docs/x.md`. Use the prefixed path in citation links.
- Run git for the KB inside it: `git -C {{kb}} status`.
- Before you change code in a repository, read its `AGENTS.md`, `CLAUDE.md`, or `README.md`, and follow it.
- Run git inside each repository: `git -C <folder> status`.
- Before your first tool call, compare each rule outside this block with the rules in `{{kb}}/AGENTS.md`. Two rules conflict when you cannot follow both as written, for example when one changes the order of the steps or skips a step.
- If a rule conflicts, your first reply is a question, and you make no tool call before it. Name both rules. Say why keel needs its rule (see "Why keel's rules exist" in `{{kb}}/AGENTS.md`). Ask which to follow. Follow neither rule until the user answers.
- After the user picks, propose the edit that removes the conflict. Change the user's rule only after the user says yes.
- If a user rule needs a write that the guard blocks, say that keel blocks it. Do not work around the guard.
