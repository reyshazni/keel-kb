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
  U & N --> C[Checks pass] --> DIFF[Show the change] --> OK{You approve?} -->|yes| SAVE[Commit or propose]
```

## From chat

Say it plainly: "Refunds above 1,000 USD need the owner." The agent:

1. Saves your exact words: `keel capture --title "refund approval"`.
2. Searches for a note on the topic.
3. Updates it, or makes a new one with `keel new`.
4. Stops and asks if the new fact conflicts with an old one.
5. Runs `keel index && keel lint`.
6. In `git` mode, shows the diff. After you say yes, it runs `keel propose` when the KB has a remote, or makes a plain commit when it has none. In `local` mode, it saves and tells you in one line what changed.

In `git` mode, the agent runs `keel sync` at the start of the session, so it works on the team's latest notes.

## From a file

Say "Keep this: ~/Downloads/returns-policy.pdf", or run:

```sh
keel ingest ~/Downloads/returns-policy.pdf --domain sales
```

| File type | What happens |
|---|---|
| PDF, Word, PowerPoint (needs `uv tool install "keel-kb[ingest]"`), text | Original kept in `raw/`. A markdown draft goes to `inbox/`, then becomes notes |
| CSV, Excel | Original kept in `raw/`. Loaded as a table you can query. A card describes its columns |

If the file holds a secret or a card number, ingest blocks it and stores nothing. Other PII rules give a warning. Ingest scans every row and the header of a table. It also scans the original of a text file (HTML, Markdown, CSV, JSON, XML, YAML, and any file that reads as UTF-8), so a comment the converter drops still counts. A binary file such as PDF or Word is scanned only through its converted text.

If a table of the same name already holds another file, ingest stops. Pass `--table <name>` to load the file under another name. A blocked file never changes the table that is already there. See [Customize](customize.md).

## Rules the agent follows

- One topic per note, under about 800 words.
- Each note lists its sources.
- A note id never changes.
- Originals in `raw/` are never edited. A new version is a new file.
