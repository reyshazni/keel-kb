---
id: {{id}}
title: TODO metric name, for example Net sales
summary: TODO one line: what it counts, and what it leaves out
type: metric
domain: {{domain}}
owner: TODO who decides the definition
status: draft
classification: internal
sources: []
last_reviewed: {{today}}
review_by: {{review_by}}
aliases: []
unit: TODO for example USD, orders, or customers
engine: keel-sql
uses: []
related: []
---

# TODO metric name

## Definition
TODO in one or two sentences.

## Includes and excludes
- Includes: TODO
- Excludes: TODO

## Query
<!-- engine keel-sql: one SELECT over a loaded table, filtered on {start} and {end} (end exclusive).
     engine semantic-layer, sql-view, or external: the metric name or SQL to run in that system,
     and a pointer card in `uses`. -->
```sql
select sum(TODO) as value
from TODO
where TODO_date >= {start} and TODO_date < {end}
```
