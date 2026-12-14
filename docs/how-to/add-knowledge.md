# How to add knowledge

```mermaid
flowchart TD
  U[User states a rule] --> C[bin/keel capture: exact words to raw/chat]
  C --> S[bin/keel search: does a doc exist?]
  S --> D{Decide}
  D -->|same topic| UP[Update the doc, keep its id]
  D -->|new topic| N[bin/keel new type --domain --slug]
  D -->|conflict| X[Stop. Show both. Ask the user]
  UP --> W[Write]
  N --> W
  W --> I[bin/keel index]
  I --> L[bin/keel lint]
  L --> G[git diff]
  G --> H{Human approves?}
  H -->|yes| CM[git commit]
  H -->|no| W
```

With an agent, say the rule in plain words, for example "Refunds above 1,000 USD need the owner". The agent runs the `kb-add` skill. To do the same steps by hand:

1. Save the exact words as a source:
   ```sh
   bin/keel capture --title "refund approval" <<'TXT'
   Refunds above 1,000 USD need the owner.
   TXT
   ```
   Expected output: `captured: raw/chat/<date>-refund-approval.md`.
2. Search for an existing doc: `bin/keel search "refund approval"`.
3. If a doc covers the topic, edit it. Keep its `id`. Add the `raw/chat/...` path to `sources`. Set `last_reviewed` to today.
4. If no doc covers it, make one: `bin/keel new policy --domain sales --slug refund-approval`.
5. If the new rule conflicts with a doc, stop and ask which one is correct.
6. Fill relations with existing ids: `part_of`, `depends_on`, `next`, `uses`, `related`.
7. Add new words and their translations to `kb/glossary.md`.
8. Run `bin/keel index && bin/keel lint`. Expected last line: `lint: N docs, 0 errors, ...`.
9. Run `git diff` and read it.
10. Commit only after a human approves: `git commit -m "docs: update finance-approval-limits"`.
