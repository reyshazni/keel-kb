---
id: sales-net-sales
title: Net sales
summary: Total value of orders in a period, by order date, minus refunded orders. The figure the owner reports.
type: metric
domain: sales
owner: finance-lead
status: active
classification: internal
sources: [raw/sales/orders.csv]
last_reviewed: 2026-12-14
review_by: 2027-06-14
aliases: [sales, revenue, net revenue, ventas netas, ventas]
unit: USD
dimensions: [channel, category]
engine: keel-sql
uses: [data-orders]
related: [sales-gross-sales]
---

# Net sales

## Definition
The sum of `total_usd` for orders placed in the period, by order date, leaving out orders marked as refunded.

## Includes and excludes
- Includes: bikes, parts, service, store and web.
- Excludes: refunded orders. A refund counts against the month of the original order.

## Query
```sql
select sum(total_usd) as value, count(*) as orders
from orders
where order_date >= {start} and order_date < {end} and not refunded
```
