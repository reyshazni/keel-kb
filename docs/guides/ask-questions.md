# Ask questions

Ask your agent in plain words, in any language listed in `keel.yaml`. The agent follows the answer protocol in [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md). This page shows what it runs, so you can run the same commands yourself.

```mermaid
flowchart LR
  Q[Question] --> S[search] --> G[get a section] --> A[Answer + doc id]
  S -->|process question| GR[graph]
  S -->|number question| SQL[sql]
  S -->|data in another system| SRC[source]
  S -->|no match| N[Not in the KB]
```

## Find and read

```sh
bin/keel search "refund approval"
bin/keel get finance-approval-limits --section "Approval"
```

`search` shows the top 5 notes with their path, a summary, and the matching lines. Low scores are marked `[weak]`. `get` prints one note, or one section of it, with the path and the original sources it came from.

## Follow a process

```sh
bin/keel graph neighbors operations-receive-a-bike-for-service
```

This shows what comes before and after a step, and what it depends on.

## Get a number

A number like "sales" can mean several things. A metric note fixes the meaning, so the answer is the same every time:

```sh
bin/keel metric sales
```

```text
More than one metric matches. Ask the user which one they mean:
  sales-gross-sales  : Total value of all orders in a period, by order date, refunds not subtracted.
  sales-net-sales  : Total value of orders in a period, by order date, minus refunded orders. The figure the owner reports.
```

```sh
bin/keel metric sales-net-sales --from 2026-11-01 --to 2026-12-01
```

```text
value   orders
4171.0  14
```

When no metric fits, query the table directly, and say which definition you used:

```sh
bin/keel schema
bin/keel sql "select channel, sum(total_usd) from orders group by 1"
```

Only one read-only `select` is allowed. To define a new metric, tell your agent the definition. See [Doc format](../reference/doc-format.md#metrics).

## Find data that lives elsewhere

Some data belongs in another system, such as contacts or live figures. The KB holds a pointer card instead:

```sh
bin/keel source
```

## When nothing matches

`search` prints `No match in the KB`, or marks every result `[weak]`. Then the agent answers "Not in the KB" instead of guessing.
