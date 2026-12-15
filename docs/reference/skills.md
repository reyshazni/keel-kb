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

Skills live in `.agents/skills/<name>/SKILL.md`, where Codex and Antigravity load them. Claude Code loads the same files from `.claude/skills/<name>/SKILL.md`. Each agent picks a skill by its `description`. Other agents read the file and follow its steps.

| Skill | Starts when | Steps | Ends with |
|---|---|---|---|
| `kb-add` | The user states a rule, step, approver, number, deadline, or decision, shares a file, corrects the KB, or answers a "Not in the KB" gap | capture or ingest the source, search, decide update or new or conflict, write, index, lint, orphans, eval | `git` mode: the diff, then a commit, or `keel propose` when the KB has a remote, after approval. `local` mode: saved, with a one-line note |
| `kb-capture` | A discussion reached decisions, or agreed a list of open questions or blockers, or the user wraps up | list only what the user stated, ask, capture the approved bullets, continue with `kb-add` | As `kb-add` |
| `kb-connect` | Before the first use of a connector with no card, when a card is stale, when the user installs or changes a connector, or "connect this tool" | find or start the card, probe the tool read-only (identity, inventory, detail, examples, limits), write the card | A connector card that passes lint |
| `kb-review` | The user asks whether the KB is current, or lint, eval, or stale output fails | lint, stale, eval misses, uncited raw files, duplicates, contradictions on request | A report, and edits only through `kb-add` rules |

## Trigger phrases in other languages

The `kb-add`, `kb-capture`, and `kb-review` descriptions list example triggers in Spanish and Indonesian. Do not edit the skills, because `keel upgrade` replaces them. Add phrases for your languages to `AGENTS.local.md`. See [Customize](../guides/customize.md).
