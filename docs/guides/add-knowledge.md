# Add knowledge

Tell your agent a fact, or give it a file. It runs the `kb-add` skill and shows you the change before it saves anything.

```mermaid
flowchart LR
  I[Your words or a file] --> R[Saved unchanged in raw/]
  R --> S[Search existing notes]
  S --> D{Already covered?}
  D -->|yes| U[Update the note]
  D -->|no| N[New note]
  D -->|conflict| ASK[Ask you which is right]
  U & N --> C[Checks pass] --> DIFF[Show the change] --> OK{You approve?} -->|yes| SAVE[Commit]
```

## From chat

Say it plainly: "Refunds above 1,000 USD need the owner." The agent:

1. Saves your exact words: `bin/keel capture --title "refund approval"`.
2. Searches for a note on the topic.
3. Updates it, or makes a new one with `bin/keel new`.
4. Stops and asks if the new fact conflicts with an old one.
5. Runs `bin/keel index && bin/keel lint`.
6. Shows the diff, and commits only after you say yes.

## From a file

Say "Keep this: ~/Downloads/returns-policy.pdf", or run:

```sh
bin/keel ingest ~/Downloads/returns-policy.pdf --domain sales
```

| File type | What happens |
|---|---|
| PDF, Word, PowerPoint (needs `bin/setup --with-ingest`), text | Original kept in `raw/`. A markdown draft goes to `inbox/`, then becomes notes |
| CSV, Excel | Original kept in `raw/`. Loaded as a table you can query. A card describes its columns |

If the file holds personal data or a password, ingest blocks it and stores nothing.

## Rules the agent follows

- One topic per note, under about 800 words.
- Each note lists its sources.
- A note id never changes.
- Originals in `raw/` are never edited. A new version is a new file.
