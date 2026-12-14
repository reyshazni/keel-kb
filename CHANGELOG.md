# Changelog

## 0.1.0 (unreleased)

- CLI `bin/keel`: search, get, glossary, graph, source, schema, sql, ingest, capture, new, index, lint, stale, eval. `bin/keel --version`.
- `keel.yaml` configuration: `kb_root`, languages, domains, PII packs, review period.
- Search: glossary aliases in every configured language, deterministic ranking, `[weak]` marks on low scores, repo-relative paths. The glossary is no longer a search result.
- `get` prints the sources a note came from.
- Safety: `sql` runs one read-only SELECT with no file, URL, or extension access. `get` and `source` refuse paths outside the KB.
- PII packs `default` and `id`. Card numbers pass a Luhn check, so ISBNs and order numbers do not block.
- `bin/setup` never uses sudo. PDF, Word, and PowerPoint import is opt-in: `bin/setup --with-ingest`.
- Demo KB `examples/acme-kb`. Skills `kb-add`, `kb-capture`, `kb-review`. A generic `note` template.
- Docs site: Getting started, Guides, Concepts, Reference. Retrieval benchmark (Track A).
