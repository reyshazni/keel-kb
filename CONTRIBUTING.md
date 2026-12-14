# Contributing

```mermaid
flowchart LR
  I[Issue] --> B[Branch] --> C[Change + test] --> K[Checks pass] --> P[Pull request] --> R[Review] --> M[Merge]
```

1. Open an issue first for a new feature. Bug fixes can go straight to a pull request.
2. Make a branch from `main`.
3. Keep `keel/cli.py` stdlib-only. A new dependency needs a reason in the pull request.
4. Run the checks:
   ```sh
   bin/keel index && bin/keel lint && bin/keel eval
   python3 -m unittest discover -s tests
   ```
5. If you change search scoring, run the benchmark and commit the new `bench/results/retrieval.json`:
   ```sh
   bench/setup.sh && bench/.work/venv/bin/python bench/run.py
   ```
6. Commit messages use `<prefix>: <short summary>` with `feat`, `fix`, `docs`, `chore`, or `ci`.
7. Never add real organization data, real names, or real personal data. The demo KB is fictional and uses `example.com`.

Preview the docs site at http://127.0.0.1:8000 with `uvx zensical serve`. The site deploys to GitHub Pages on every push to `main`.

Docs have four sections: Getting started (install and a first run), Guides (one task per page), Concepts (why and how), and Reference (every command, field, and setting). Keep pages short. Put the answer first.

New benchmark questions from people who did not write keel-kb are welcome. Add them to `bench/questions.jsonl` with the gold doc ids.
