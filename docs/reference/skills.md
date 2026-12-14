# Skills

```mermaid
flowchart LR
  M[User message] --> A[kb-add]
  M --> C[kb-capture]
  M --> R[kb-review]
  C -->|approved bullets| A
  A --> D[diff]
  R --> D
  D --> H{Human approves}
  H -->|yes| G[git commit]
```

Skills live in `.agents/skills/<name>/SKILL.md`, where Gemini CLI, Codex, and Antigravity load them. Claude Code loads the same files from `.claude/skills/<name>/SKILL.md`. Each agent picks a skill by its `description`. Other agents read the file and follow its steps.

| Skill | Starts when | Steps | Ends with |
|---|---|---|---|
| `kb-add` | The user states a rule, step, approver, number, deadline, or decision, shares a file, corrects the KB, or answers a "Not in the KB" gap | capture or ingest the source, search, decide update or new or conflict, write, index, lint, orphans, eval | Diff, then commit after approval |
| `kb-capture` | A discussion reached decisions, or the user wraps up | list only what the user stated, ask, capture the approved bullets, continue with `kb-add` | Diff, then commit after approval |
| `kb-connect` | Before the first use of a connector with no card, when a card is stale, or "connect this tool" | find or start the card, probe the tool read-only (identity, inventory, detail, examples, limits), write the card | A connector card that passes lint |
| `kb-review` | The user asks whether the KB is current, or lint, eval, or stale output fails | lint, stale, eval misses, duplicates, contradictions on request | A report, and edits only through `kb-add` rules |

## Trigger phrases in other languages

Each `description` lists example triggers in Spanish and Indonesian. Change them for your languages. See [Customize](../guides/customize.md).
