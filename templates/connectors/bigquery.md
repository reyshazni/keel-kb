# Probe hints: BigQuery (also Snowflake and other warehouses)

- Identity: project, default dataset, and the service account. Confirm it has read access only.
- Inventory: datasets, then tables per dataset with `INFORMATION_SCHEMA.TABLES`. Mark which are curated marts.
- Detail: for key tables, columns, partition column, and freshness (last load time).
- Cost: note that queries bill by bytes scanned. Rule: always filter on the partition column.
- If a semantic layer exists (dbt, Looker, Cube), record its metric names and prefer it over raw SQL.
