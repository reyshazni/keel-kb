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
- If a rule in this file outside this block conflicts with a rule in this block, ask the user before you follow either one.
