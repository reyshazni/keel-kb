# How to start your own KB

```mermaid
flowchart LR
  F[Fork or copy keel-kb] --> Y[Edit keel.yaml]
  Y --> D[Make kb/, raw/, evals/]
  D --> N[bin/keel new for the first docs]
  N --> C[index, lint, eval]
  C --> P[Private repo]
```

1. Make a new private repo and copy keel-kb into it. Keep `bin/`, `keel/`, `templates/`, `pii/`, `.claude/`, `.github/`, [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md), `CLAUDE.md`, and `keel.yaml`.
2. Edit `keel.yaml`: set `name`, set `kb_root: .`, and set your `languages`, `domains`, and `pii_packs`.
3. Make the folders:
   ```sh
   mkdir -p kb/docs raw evals inbox && touch inbox/.gitkeep
   ```
4. Copy `examples/acme-kb/kb/glossary.md` to `kb/glossary.md`. Replace the rows with your own terms.
5. Make your first doc: `bin/keel new sop --domain sales --slug process-a-refund`.
6. Add 5 to 10 real questions with their expected ids to `evals/golden.jsonl`.
7. Run `bin/setup`. Expected last line: `SETUP OK`.
8. Edit `.github/CODEOWNERS` with the owner of each domain.
9. Delete `examples/` and `bench/` when you do not need them.

Keep the repo private. Git has no per-file read permission. If some content is confidential for part of the team, use a separate repo for it.
