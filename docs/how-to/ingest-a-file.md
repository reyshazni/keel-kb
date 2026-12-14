# How to ingest a file

```mermaid
flowchart LR
  F[file] --> P{PII gate}
  P -->|error pattern| B[Blocked, nothing stored]
  P -->|clean| R[raw/domain/file + MANIFEST sha256]
  R -->|PDF, DOCX, PPTX, MD, TXT| I[inbox/draft.md]
  R -->|CSV, XLSX| T[DuckDB table + data-dictionary card]
  I --> W[Rewrite into kb/docs, then delete the draft]
```

1. Run `bin/setup` once. Ingest of PDF, DOCX, PPTX, and Excel needs the `.venv`.
2. Ingest the file:
   ```sh
   bin/keel ingest ~/Downloads/returns-policy.pdf --domain sales
   ```
   Expected output: `stored original: raw/sales/returns-policy.pdf` and `draft (N words, via markitdown): inbox/returns-policy.md`.
3. Read the draft in parts: `bin/keel get inbox/returns-policy.md --lines 1:200`.
4. Write one doc per topic in `kb/docs/sales/` with `bin/keel new`. Put `raw/sales/returns-policy.pdf` in `sources`.
5. Delete the draft from `inbox/` when every topic has a doc.
6. Run `bin/keel index && bin/keel lint`.

If the output says `blocked: ... contains possible ...`, the file holds personal data or a credential. Do not store it. Write a pointer card to the system that holds it: `bin/keel new source --domain sales --slug <name>`.

To change an original, ingest the new version. `raw/` files never change. Lint fails if a sha256 in `raw/MANIFEST.csv` does not match.
