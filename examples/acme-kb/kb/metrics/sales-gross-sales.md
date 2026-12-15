---
id: sales-gross-sales
title: Gross sales
summary: Total value of all orders in a period, by order date, refunds not subtracted.
type: metric
domain: sales
owner: finance-lead
status: active
classification: internal
sources: [raw/sales/orders.csv]
last_reviewed: 2026-12-14
review_by: 2027-06-14
aliases: [sales, revenue, total sales, ventas brutas, ventas]
unit: USD
dimensions: [channel, category]
engine: keel-sql
uses: [data-orders]
related: [sales-net-sales]
---

# Gross sales

## Definition
The sum of `total_usd` for every order placed in the period, by order date.

## Includes and excludes
- Includes: bikes, parts, service, store and web.
- Excludes: nothing. Refunded orders still count. Use [[sales-net-sales]] to subtract them.

## Query
```sql
select sum(total_usd) as value, count(*) as orders
from orders
where order_date >= {start} and order_date < {end}
```
