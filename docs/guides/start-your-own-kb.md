# Start your own KB

1. Make a new private repository and copy keel-kb into it.
2. Edit `keel.yaml`:
   ```yaml
   name: My KB
   kb_root: .
   languages: [en]
   domains: [notes, projects, howto]
   pii_packs: [default]
   review_months: 6
   ```
3. Make the folders:
   ```sh
   mkdir -p kb/docs raw evals inbox && touch inbox/.gitkeep
   cp examples/acme-kb/kb/glossary.md kb/glossary.md
   ```
4. Replace the glossary rows with your own terms.
5. Run `bin/setup`. The last line is `SETUP OK`.
6. Open your agent and tell it what you know, or give it your files. See [Add knowledge](add-knowledge.md).
7. When you have a few notes, add 5 real questions to `evals/golden.jsonl`. Then `bin/keel eval` tells you if search finds the right notes.
8. Delete `examples/` and `bench/` when you no longer need them.

Domains are folders for your notes. Pick names that fit you: `health, reading, travel` for personal notes, or `onboarding, runbooks, decisions` for a team.

Keep the repository private if it holds anything personal. Git has no per-file read permission, so use one repository per audience.
