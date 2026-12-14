# 3. A fresh repository over a history rewrite

Date: 2026-12-14. Status: accepted.

## Context
keel-kb was extracted from a private repository. That history holds private data in almost every commit. GitHub documents that a history rewrite does not reach existing clones or forks, and that an old clone can push the data back.

## Decision
keel-kb starts from a new `git init`. Only generic files were copied and then changed. No commit from the private repo is in this history. The demo KB is fictional.

## Consequences
- No old commit can leak private data.
- The history of the early design is not public. The ADRs record the decisions that matter.
