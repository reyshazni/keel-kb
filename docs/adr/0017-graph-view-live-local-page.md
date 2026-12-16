# 17. Graph view: a live local page with a vendored graph library

Date: 2026-12-16. Status: accepted.

## Context
- People add knowledge more often when they can see the KB grow and see what is missing.
- `keel graph export` prints Mermaid, DOT, or JSON. None of them shows a graph of hundreds of notes that a person can explore.
- `keel/` is stdlib-only in Python. A KB can live on a laptop with no network, and its notes can be internal.

## Decision
- `keel graph view` serves the page from a stdlib HTTP server on `127.0.0.1`, port 17072 or the next free one. The page asks for a short version hash every 2 seconds. When the notes change, it loads the new data and keeps the place of every note it already drew.
- The server binds to `127.0.0.1` only, so no other machine can read the notes.
- `keel graph view --save` writes `.index/graph.html`: one HTML file with the page, the data, and the graph library inline. It loads nothing from the network.
- The graph library is force-graph 1.52.1 (MIT), vendored as `keel/assets/vendor/force-graph.min.js` with its license. It draws on a canvas, which stays fast with thousands of nodes.
- Python reads the docs, the graph, and the date git first saw each note, and writes them into the page as JSON. Every `<` in the JSON is escaped, so no note can close the script tag.
- The page shows only what the KB already holds: missing link targets, notes with no links, notes past `review_by`, aliases, and dates. Each gap has a prompt for a `kb-*` skill to copy to the agent.
- The page shows one health number: the share of notes that are linked and reviewed on time. It has no levels, streaks, or notifications, so it reports the state of the KB and does not push people.

## Consequences
- The page works offline and can be sent as one file. It holds the titles, summaries, owners, and source paths of every note, so share it only with people who can read the KB.
- The wheel grows by about 225 KB.
- To update force-graph, replace the vendored file and its license, and record the version here.
