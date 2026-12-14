---
id: data-orders
title: Orders export, October and November 2026 (table)
summary: One row per order from the POS export. Answers sales totals by channel, category and month, and refund counts.
type: data-dictionary
domain: sales
owner: finance-lead
status: active
classification: internal
sources: [raw/sales/orders.csv]
table: orders
sheet:
last_reviewed: 2026-12-01
review_by: 2027-06-01
aliases: [sales data, orders table, ventas, pedidos]
uses: [sales-pos-system]
---

# orders : data dictionary

Loaded from `raw/sales/orders.csv` (30 rows). Query with `bin/keel sql "select ... from orders"`.

| column | type | meaning |
|---|---|---|
| order_id | VARCHAR | POS order id |
| order_date | DATE | Date of the sale |
| channel | VARCHAR | store or web |
| category | VARCHAR | bike, parts, or service |
| item | VARCHAR | Product or service name |
| qty | BIGINT | Units sold |
| unit_price_usd | DOUBLE | Price per unit in USD |
| total_usd | DOUBLE | qty times unit_price_usd |
| refunded | BOOLEAN | true if the order was refunded |

## Verified example questions

- Web sales in November 2026: `select sum(total_usd) from orders where channel='web' and order_date >= '2026-11-01'`
- Refunded orders: `select count(*) from orders where refunded`
