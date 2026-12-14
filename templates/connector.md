---
id: {{id}}
title: TODO system name, for example Analytics database (Postgres replica)
summary: TODO one line: what the agent can answer with this connector
type: source
domain: {{domain}}
owner: TODO who owns the system
status: draft
classification: internal
sources: []
last_reviewed: {{today}}
review_by: {{review_by}}
aliases: []
system: TODO for example PostgreSQL 16, Grafana Cloud, Kubernetes
location: TODO URL, host, or project (no credentials)
access: TODO who can get access and how
tool: TODO how the agent reaches it, for example mcp:postgres-analytics or cli:kubectl
scope: TODO what the agent may touch, for example database shop, schema analytics, read-only
credentials: TODO where the secret lives, for example 1Password item analytics-ro (never the value)
writes: false
last_verified: {{today}}
system_of_record: true
---

# TODO system name

## What lives here
TODO the inventory the agent found: tables, dashboards, namespaces, or other top-level objects, and what each one answers.

## How to query
TODO 2 or 3 calls the agent ran, each with a short real result:

```text
TODO call
TODO result
```

## Rules
- TODO limits, for example: read-only, replica only, no query without a date filter, 30 s timeout.
- TODO what never to touch.
