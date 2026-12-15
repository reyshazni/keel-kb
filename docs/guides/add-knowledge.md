# Add knowledge

Tell your agent a fact, or give it a file. The agent runs the `kb-add` skill and shows you the change before it saves.

## From chat

Say the fact plainly, for example "Refunds above 1,000 USD need the owner." The agent then:

1. Saves your exact words in `raw/` with `keel capture`.
2. Searches for a note on the topic, and updates it or makes a new one.
3. Stops and asks you if the fact conflicts with a note.
4. Runs `keel index && keel lint`.
5. In `git` mode, shows the diff and saves only after you say yes. In `local` mode, saves and tells you what changed.

## From a file

Say "Keep this: ~/Downloads/returns-policy.pdf", or run:

```sh
keel ingest ~/Downloads/returns-policy.pdf --domain sales
```

keel keeps the original in `raw/`. A PDF, Word, PowerPoint, or text file becomes a draft in `inbox/`, and the agent turns it into notes. A CSV or Excel file becomes a table you can query with `keel sql`. PDF, Word, and PowerPoint need `uv tool install "keel-kb[ingest]"`.

If a file holds a secret or a card number, ingest blocks it and stores nothing. To change what keel blocks or masks, see [Customize](customize.md#mask-more-kinds-of-data).

If a table of that name already exists, ingest stops. Add `--table <name>` to use another name.

Each note holds one topic and lists its sources. A note id never changes. Nobody edits the originals in `raw/`.
