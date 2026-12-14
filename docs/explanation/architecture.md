# Architecture

```mermaid
flowchart LR
  subgraph In[What people give]
    F[Files: PDF, DOCX, XLSX, CSV]
    T[Chat: the user's exact words]
  end
  F -->|bin/keel ingest| RAW[(raw/ immutable originals + MANIFEST sha256)]
  T -->|bin/keel capture| RAW
  RAW -->|converted| INBOX[inbox/ drafts]
  INBOX -->|agent or person rewrites, human approves| KB[(kb/ docs: source of truth)]
  RAW -->|tables| DATA[(data/kb.duckdb)]
  KB -->|bin/keel index| IDX[kb/index.md + INDEX.md per domain]
  KB -->|bin/keel index| REG[registry.yaml from pointer cards]
  KB -->|bin/keel index| SI[.index/ ids.json + graph.json]
  KB -->|data-dictionary cards| DATA
```

| Layer | Path | Written by | In git |
|---|---|---|---|
| Originals | `raw/` | `ingest`, `capture` only | yes |
| Drafts | `inbox/` | `ingest` | no, `inbox/*.md` is ignored |
| Docs | `kb/` | people and agents, after approval | yes |
| Indexes | `kb/index.md`, `kb/docs/*/INDEX.md`, `registry.yaml` | `bin/keel index` | yes, CI checks they are current |
| Search and graph cache | `.index/` | `bin/keel index` | no |
| Tables | `data/kb.duckdb` | `bin/keel index`, `ingest` | no |

## Read path

```mermaid
sequenceDiagram
  participant A as Agent
  participant K as bin/keel
  participant R as ripgrep
  A->>K: search "question terms"
  K->>K: drop stopwords, expand glossary aliases
  K->>R: files that contain any term
  R-->>K: candidate files
  K->>K: score title, aliases, summary, id, body
  K-->>A: top 5: id, summary, 2 snippets
  A->>K: get id --section "Steps"
  K-->>A: one section
```

Without ripgrep, search reads every doc. The result is the same, only slower.

## Write path

```mermaid
flowchart LR
  U[User statement] --> C[bin/keel capture]
  C --> S[bin/keel search existing]
  S --> D{update, new, or conflict}
  D -->|conflict| ASK[Ask the user]
  D -->|update or new| W[Write the doc]
  W --> I[bin/keel index]
  I --> L[bin/keel lint]
  L --> DF[git diff]
  DF --> H{Human approval}
  H -->|approved| CM[git commit]
```

## One configuration point

`keel/cli.py` reads `keel.yaml` once in `load_config()`. All paths derive from `kb_root`. This lets the demo KB live in `examples/acme-kb` and your own KB at the repo root with the same code.
