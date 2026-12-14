# Start your own KB

## 1. Pick a mode

| | `local` | `git` |
|---|---|---|
| Best for | Personal notes on your own device | A team, or a KB you share |
| Saving | The agent saves directly and tells you what changed | The agent shows a diff, you approve, it commits |
| Needs git | No. Any folder works, even one in iCloud or Dropbox | Yes, in a private repository |
| Required note fields | `id`, `title`, `summary`, `type`, `status` | All fields, including owner and review dates |

Both modes keep originals unchanged, stop on conflicts, and cite sources in answers.

## 2. Make the folder

```sh
keel init my-kb --mode local     # or --mode git
cd my-kb
```

Pick any folder name. keel does not depend on it. If the folder already has an `AGENTS.md`, `CLAUDE.md`, or `.claude/settings.json`, `keel init` stops and lists them. Move your rules into `AGENTS.local.md` and your Claude Code settings into `.claude/settings.local.json`, delete the old files, then run it again. In a terminal, `keel init` asks for the mode and the agents you use: Claude Code, Codex, Antigravity. For a shared KB, keep all 3 agents, because teammates use different agents (see [Shared KB](agents.md#shared-kb-support-every-agent)). To skip the questions, pass `--mode` and `--agents claude,codex` (see [Choose your agents](agents.md)). `keel init` writes these files:

| File | What it is | Who changes it |
|---|---|---|
| `keel.yaml` | Name, mode, agents, languages, domains, PII packs | You |
| `kb/glossary.md` | Your terms and their aliases | You and your agent |
| `evals/golden.jsonl` | Questions that check search | You |
| `README.md` | What this folder is and how to use it, with a link to keel-kb | You |
| `AGENTS.local.md` | Rules for this KB only | You |
| `AGENTS.md`, `.agents/skills/`, and the files of each agent in `agents` (see [Choose your agents](agents.md)) | How agents use the KB, and the hook that blocks writes to `raw/` and generated files | keel, on `keel upgrade` |
| `.github/workflows/keel.yml` (git mode) | Checks on every pull request | keel, on `keel upgrade` |

For `git` mode, make the folder a new private repository: `git init`, then add a remote and push. For a team, changes go through review: `keel propose --branch kb/<topic>` commits only KB files on a new branch, then you open a pull request. The KB is its own repository. It is not a fork of keel-kb, so your notes never go to the keel-kb repository.

## 3. Set it up

1. Edit `keel.yaml`:
   ```yaml
   name: My KB
   mode: local          # or git
   languages: [en]
   domains: [cooking, reading, travel]
   ```
2. Add your terms to `kb/glossary.md`, or leave it empty for now.
3. Run `keel lint`. It prints `0 errors`.

Domains are folders for your notes. Pick names that fit you: `cooking, reading, travel` for personal notes, or `onboarding, runbooks, decisions` for a team.

## 4. Fill it

Open your agent in the folder. Tell it what you know, or give it your files. See [Add knowledge](add-knowledge.md).

When you have a few notes, add 5 real questions to `evals/golden.jsonl`, one JSON object per line: `{"q": "my bread ratio", "expect_ids": ["cooking-sourdough-ratio"]}`. Then `keel eval` tells you if search finds the right notes.

## One KB per audience

Git has no per-file read permission. Anyone who can read the repository can read every note in it. So:

- Make one KB per audience: one for you, one per team, one per client. Never mix personal notes and client work in one KB.
- Set `max_classification` in `keel.yaml` to the highest level that audience may read. Lint fails on any doc above it.
- In `git` mode, keep the repository private if it holds anything personal or confidential.

## Next

- [Organize your KB](organize-your-kb.md): where the KB lives, how many you need, and folder layouts for engineering and business teams.
- [Upgrade](upgrade.md): get new keel versions without touching your notes.
