# 5. Scope: the knowledge base only

Date: 2026-12-14. Status: accepted.

## Context
The private project that keel-kb came from also had analysis and slide-deck skills. Those skills need company-specific judgment and a third-party deck renderer.

## Decision
keel-kb ships only the knowledge base: the CLI, the templates, the PII packs, and the `kb-add`, `kb-capture`, and `kb-review` skills. No consulting, strategy, or deck skills.

## Consequences
- The repo has one purpose and no third-party code to vendor.
- Teams that want analysis skills add them in their own repo, on top of [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) and `bin/keel`.
