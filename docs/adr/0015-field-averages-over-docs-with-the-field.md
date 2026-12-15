# 15. Field length averages over the docs that have the field

Date: 2026-12-15. Status: accepted. Amends ADR 0013.

## Context
- ADR 0013 normalizes each field by its average length. keel took that average over every doc, also the docs where the field is empty.
- In a team KB of 130 notes, most notes had no aliases. The average alias length was 0.83 words. A note with 6 aliases looked 7 times too long, and `alias_b` 0.75 cut its alias score by about 6 times. An exact alias match then ranked `[weak]`, below sibling notes.
- Lucene computes the average length of a field as `sumTotalTermFreq / docCount`. `docCount` is "the total number of documents that have at least one term for this field" (Lucene 10 `CollectionStatistics`, https://lucene.apache.org/core/10_0_0/core/org/apache/lucene/search/CollectionStatistics.html). Elasticsearch and OpenSearch use the same statistics.

## Decision
- `keel index` averages each field over the docs where the field is not empty. A field that no doc has keeps an average of 0, and keel skips its normalization, as before.
- The index layout version goes from 4 to 5, so every index rebuilds with the new averages.
- No parameter changes. k1, every b, and the field weights stay as in ADR 0013.

## Consequences
- An exact alias match scores as an alias match again, whatever share of notes has aliases.
- The public benchmarks keep their numbers: their docs have no aliases, and every doc has a title and a body.
- A field that only a few docs fill, such as aliases or summary, is compared with those docs, not with empty ones.
