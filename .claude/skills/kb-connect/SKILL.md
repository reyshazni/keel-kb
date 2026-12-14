---
name: kb-connect
description: Write or refresh the connector card for an external tool (an MCP server or a CLI such as a database, warehouse, dashboard, cluster, ticket system, or file store) by probing it read-only. Use without being asked before the first use of any connector that `bin/keel source --tool <name>` reports has no card, when lint says a connector was not verified for 90+ days, when the user installs or changes a connector, or on /kb-connect, "connect this tool", "set up the postgres connector".
---

# kb-connect

Goal: one connector card that tells any agent what the tool reaches, how to query it, and what never to do. Probe the tool yourself. Never invent inventory or results.

## 1. Find or start the card
- `bin/keel source --tool <tool name>`. If a card exists, refresh it instead of making a new one.
- Otherwise: `bin/keel new connector --domain <d> --slug <system-name>`.
- If `templates/connectors/<kind>.md` matches the tool (postgres, bigquery, grafana, kubernetes), read it for probe hints. Any other tool: use the checklist below as is.

## 2. Probe, read-only
1. Identity and scope: who am I, which project, database, org, or context, and can I write? Prefer a read-only role. If the tool can write, tell the user before you go on.
2. Inventory: list the top-level objects (tables, datasets, dashboards, namespaces, projects). Keep the 10 to 30 that matter.
3. Detail: for the objects people ask about, the fields, units, and the date field for periods.
4. Examples: run 2 or 3 small calls that answer typical questions. Paste each call and a short real result.
5. Limits: timeouts, cost, rate limits, what is off limits.

## 3. Write the card
- Frontmatter: `tool`, `scope`, `credentials` (where the secret lives, never its value), `writes: false` unless the user says otherwise, `last_verified: <today>`.
- Sections: `## What lives here`, `## How to query` (the real examples), `## Rules`.
- No personal data and no secrets in examples. Aggregate or redact.
- Link metrics that use this tool: set `uses: [<card id>]` on the metric.

## 4. Validate and save
`bin/keel index && bin/keel lint`, then save the way `mode` in `keel.yaml` says (see kb-add step 6).
