# Skills

```mermaid
flowchart LR
  M[User message] --> A[kb-add]
  M --> C[kb-capture]
  M --> R[kb-review]
  M --> K[kb-connect]
  C -->|approved bullets| A
  A --> D[diff]
  R --> D
  D --> H{Human approves}
  H -->|yes| G[commit or keel propose]
  K --> CARD[connector card]
```

keel writes each skill to `.agents/skills/<name>/SKILL.md`, where Codex and Antigravity load it. Claude Code loads a copy from `.claude/skills/<name>/SKILL.md`. An agent picks a skill by its `description`. Any other agent reads the file and follows its steps.

| Skill | Starts when | Steps | Ends with |
|---|---|---|---|
| `kb-add` | The user states a rule, step, approver, number, deadline, or decision, shares a file, corrects the KB, or answers a "Not in the KB" gap | Capture or ingest the source, search, decide update, new, or conflict, write, index, lint, connect orphans, eval | `git` mode: the diff, then after approval a commit, or `keel propose` when the KB has a remote. `local` mode: saved, with a one-line note |
| `kb-capture` | A discussion reached decisions, agreed open questions or blockers, or the user wraps up | List only what the user stated, ask, capture the approved bullets, continue with `kb-add` | As `kb-add` |
| `kb-connect` | A connector has no card, a card is not verified for 90 days, the user installs or changes a connector, or "connect this tool" | Find or start the card, probe the tool read-only (identity, inventory, detail, examples, limits), write the card, index, lint | A connector card that passes lint |
| `kb-review` | The user asks whether the KB is current, or lint, eval, or stale output shows problems | Lint, stale, eval misses, duplicates, contradictions on request, uncited raw files | A report. Edits follow the `kb-add` rules |

`keel upgrade` replaces the skills, so do not edit them. The `kb-add`, `kb-capture`, and `kb-review` descriptions list example triggers in Spanish and Indonesian. Add phrases for your languages to `AGENTS.local.md`, see [Customize](../guides/customize.md).
