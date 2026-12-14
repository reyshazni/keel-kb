---
name: kb-review
description: Maintenance pass on the KB: stale docs, lint problems, retrieval misses, duplicates, contradictions. Use without being asked when lint, eval or stale output shows problems, when the user asks whether the KB is up to date, complete or consistent ("check the KB", "anything stale?"), or on /kb-review. Example triggers in other languages: Spanish "revisa la KB"; Indonesian "cek KB", "ada yang basi?".
---

# kb-review

1. `bin/keel lint` and `bin/keel stale --within 30`. Summarize by owner.
2. `bin/keel eval`. For each MISS: improve the target doc's title, summary or aliases, or add a glossary row. Never change evals to make them pass.
3. Duplicates: for each domain, read `kb/docs/<domain>/INDEX.md under the kb_root folder` and flag docs with overlapping titles or summaries.
4. Contradictions (only if asked, costs tokens): for one domain at a time, compare docs that share terms and list conflicting numbers or rules with ids. Report; do not fix silently.
5. Output a short report: errors, stale docs per owner, misses fixed, suspected duplicates/conflicts needing a human decision.
6. Any edits follow the kb-add rules, including how to save for the `mode` in `keel.yaml`.
