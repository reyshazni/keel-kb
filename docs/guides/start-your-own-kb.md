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

1. Copy keel-kb into a new folder. For `git` mode, make it a new private repository.
2. Make the KB folders:
   ```sh
   mkdir -p kb/docs raw inbox
   cp examples/acme-kb/kb/glossary.md kb/glossary.md
   ```
3. Replace the glossary rows with your own terms, or delete them.
4. Edit `keel.yaml`:
   ```yaml
   name: My KB
   kb_root: .
   mode: local          # or git
   languages: [en]
   domains: [cooking, reading, travel]
   pii_packs: [default]
   review_months: 6
   ```
5. Run `bin/setup`. The last line is `SETUP OK`.
6. Delete `examples/` and `bench/`.

Domains are folders for your notes. Pick names that fit you: `cooking, reading, travel` for personal notes, or `onboarding, runbooks, decisions` for a team.

## 3. Fill it

Open your agent in the folder. Tell it what you know, or give it your files. See [Add knowledge](add-knowledge.md).

When you have a few notes, add 5 real questions to `evals/golden.jsonl`, one JSON object per line: `{"q": "my bread ratio", "expect_ids": ["cooking-sourdough-ratio"]}`. Then `bin/keel eval` tells you if search finds the right notes.

In `git` mode, keep the repository private if it holds anything personal. Git has no per-file read permission, so use one repository per audience.
