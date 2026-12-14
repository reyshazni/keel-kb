# How to query tables with SQL

```mermaid
flowchart LR
  CSV[raw/sales/orders.csv] -->|bin/keel index| DB[(data/kb.duckdb)]
  Card[kb/data-dictionary/orders.md] -->|table: orders| DB
  Q[bin/keel sql] -->|read-only select| DB
```

1. List tables and columns:
   ```sh
   bin/keel schema
   ```
2. Run one read-only query:
   ```sh
   bin/keel sql "select channel, sum(total_usd) as total from orders where order_date >= '2026-11-01' group by 1 order by 1"
   ```
   Expected output:
   ```text
   channel	total
   store	2288.0
   web	4082.0
   ```
3. To add a table, ingest the file: `bin/keel ingest sales.xlsx --domain sales --sheet Q4 --table q4_sales`.
4. Fill the column meanings in the new `kb/data-dictionary/<table>.md` card. Set `status: active` when the owner confirms it.

Rules:
- `sql` accepts one `select` or `with` statement. Other statements fail with `read-only: only SELECT / WITH queries are allowed`.
- `data/` is generated. `bin/keel index` rebuilds it from the files named in the data-dictionary cards, so a fresh clone gets the same tables.
- Do not copy rows into markdown. Write the question and the SQL in the card under "Verified example questions".
