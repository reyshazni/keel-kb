# 8. A general knowledge base, not a company-only one

Date: 2026-12-14. Status: accepted.

## Context
keel-kb started as a company knowledge base, and ADRs 1 to 5 say "company" in their context. The same design works for any knowledge that people want to keep and check: personal notes, a team's know-how, or the knowledge behind a project.

## Decision
keel-kb is a general knowledge base. Docs, the README, `AGENTS.md`, and the skills describe notes and knowledge, not company rules. The demo KB stays a small team, a fictional bike shop. The principles are in `docs/concepts/why-keel-kb.md`.

## Consequences
- The personal-data rule stays: no personal data of other people in the repo. A personal KB holds the owner's own knowledge, and personal records of others stay in their own system, linked by a pointer card.
- Required frontmatter stays as it is for now. Teams use `owner`, `classification`, and `review_by`. A lighter profile for personal KBs is future work.
- ADRs 1 to 5 keep their original wording, as records of the decisions at the time.
