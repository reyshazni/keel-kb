# Why git and markdown

```mermaid
flowchart LR
  G[git + markdown] --> D[Diff and review before a change lands]
  G --> B[Blame: who changed a rule, and when]
  G --> O[Works offline, on any machine]
  G --> A[Any agent can read files and run a CLI]
  G --> N[No server, no vendor]
```

| Need | git and markdown | A wiki or database |
|---|---|---|
| Review a rule change before it is live | Pull request or diff | Often edit in place |
| Know why a rule changed | `git log`, `sources`, decision docs | Page history, if kept |
| Agent access | Files and a CLI, no API keys | An API or MCP server |
| Offline use | Yes | Usually no |
| Fine-grained read permission | No, per repo only | Yes |
| Non-technical editors | Need an agent or a helper | A web editor |
| Live data | Pointer cards to the real system | Sometimes built in |

The company rules change slowly and need review. Live data changes fast and needs permissions. keel-kb keeps the first kind in git and points to the second kind with pointer cards in `kb/sources/`.

See [Git and markdown over a database](../adr/0001-git-and-markdown-over-a-database.md).
