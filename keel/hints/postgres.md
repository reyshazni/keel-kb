# Probe hints: PostgreSQL (also MySQL and other SQL databases)

- Identity: `select current_database(), current_user, version();` and whether the role is read-only (`show transaction_read_only;`).
- Inventory: schemas and tables with row estimates: `select schemaname, relname, n_live_tup from pg_stat_user_tables order by n_live_tup desc limit 30;`
- Detail: for the 3 to 5 tables people ask about, list columns and the date column used for periods.
- Prefer curated views (for example an `analytics` schema) over raw transaction tables. Say so in Rules.
- Rules to check: replica or primary, statement timeout, tables that must never be queried.
