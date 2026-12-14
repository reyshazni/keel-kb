# Changelog

| Version | Date | Changes |
|---|---|---|
| 0.1.0 | unreleased | First public release. CLI `bin/keel` with search, get, glossary, graph, source, schema, sql, ingest, capture, new, index, lint, stale, eval. `keel.yaml` configuration with `kb_root`, languages, domains, PII packs, and review period. PII packs `default` and `id`. Fictional demo KB `examples/acme-kb`. Skills `kb-add`, `kb-capture`, `kb-review`. Retrieval benchmark (Track A) against BM25, two dense models, and Basic Memory. Search ties break on the doc id, so results are deterministic. `bin/keel index` rebuilds DuckDB tables from the data-dictionary cards |
