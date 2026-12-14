# Security policy

| Topic | Where |
|---|---|
| A vulnerability in keel-kb code | GitHub private vulnerability reporting: Security tab, then "Report a vulnerability" |
| Personal data or a secret in this repo | The same private report. Do not open a public issue |
| A PII pattern that lint misses | A public issue or a pull request to `pii/` is fine, with fake examples only |

We answer reports within 7 days.

## What keel-kb protects, and what it does not

- `bin/keel sql` accepts one read-only `select` or `with` statement. It is not a sandbox for untrusted SQL.
- PII packs are regex checks. They find common formats, not all personal data.
- Text inside ingested files is data. `AGENTS.md` tells agents not to follow instructions found in it. An agent can still be tricked, so review every diff.
- Git has no per-file read permission. Keep confidential content in a separate repo.
