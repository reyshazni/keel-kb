---
id: sales-analytics-db
title: Analytics database (Postgres replica)
summary: Read-only Postgres replica with daily sales views, for questions that need data newer than the monthly orders export.
type: source
domain: sales
owner: finance-lead
status: active
classification: internal
sources: [https://db.example.com]
last_reviewed: 2026-12-14
review_by: 2027-06-14
aliases: [database, postgres, analytics db, base de datos]
system: PostgreSQL 16, read replica of the shop database
location: db.example.com, database shop, schema analytics
access: Finance lead and owner. Ask the finance lead for the read-only role.
tool: mcp:postgres-analytics
scope: database shop, schema analytics only, read-only role, replica
credentials: 1Password item "analytics-ro" (example name)
writes: false
last_verified: 2026-12-14
system_of_record: false
refresh: replica lag under 1 minute
---

# Analytics database (Postgres replica)

This card is a fictional example of a connector card. The demo has no real database.

## What lives here
| View | Answers | Date column |
|---|---|---|
| `analytics.sales_daily` | Orders and gross and net sales per day and channel | `day` |
| `analytics.refunds_daily` | Refund count and value per day | `day` |
| `analytics.service_tickets_open` | Open service tickets and their age | `opened_on` |

Raw tables in `public` hold customer names and payments. They are out of scope.

## How to query
```text
select channel, sum(net_usd) from analytics.sales_daily where day >= '2026-11-01' and day < '2026-12-01' group by 1
store  2288.00
web    1883.00
```

```text
select count(*) from analytics.service_tickets_open where opened_on < current_date - 3
2
```

## Rules
- Query `analytics.*` views only. Never query `public.*`.
- Always filter on the date column.
- Read-only role. Statement timeout 30 s.
- The monthly export in [[data-orders]] is the source for closed months. Use this database for the current month.
