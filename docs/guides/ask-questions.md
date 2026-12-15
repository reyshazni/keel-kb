# Ask questions

Ask your agent in plain words, in any language listed in `keel.yaml`. The agent follows the answer protocol in [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/keel/assets/AGENTS.md). This page shows what it runs, so you can run the same commands yourself.

```mermaid
flowchart LR
  Q[Question] --> S[search] --> G[get the note, or a section] --> A[Answer + doc id]
  S -->|process question| GR[graph]
  S -->|number question| SQL[sql]
  S -->|data in another system| SRC[source]
  S -->|no match| N[Not in the KB]
```

## Find and read

```sh
keel search "who approves a refund" --also "refund approval limit" --also "sign-off manager"
keel get finance-approval-limits --section "Approval"
```

`search` shows the top 5 notes with their path, a summary, and the matching lines. Low scores are marked `[weak]`. The agent adds 2 or 3 `--also` queries in other words, such as the name of the process or the system, because a note can use other words than the question. keel merges the results into one list. `get` prints one note, or one section of it, with the path and the original sources it came from. The agent reads a short note whole, under 800 words as `get --toc` shows, because an exception often sits in another section. It opens at most 3 notes.

## Follow a process

```sh
keel graph neighbors operations-receive-a-bike-for-service
```

This shows what comes before and after a step, and what it depends on.

## Get a number

A number like "sales" can mean several things. A metric note fixes the meaning, so the answer is the same every time:

```sh
keel metric sales
```

```text
More than one metric matches. Run each with --from and --to, or name one:
  sales-gross-sales  : Total value of all orders in a period, by order date, refunds not subtracted.
  sales-net-sales  : Total value of orders in a period, by order date, minus refunded orders. The figure the owner reports.
```

```sh
keel metric sales-net-sales --from 2026-11-01 --to 2026-12-01
```

```text
value   orders
4171.0  14
# by channel:
channel value   orders
store   2288.0  8
web     1883.0  6
# by category:
category        value   orders
bike    3536.0  4
parts   397.0   6
service 238.0   4
# If the question names a channel, product, or team, answer with its row above. If no row fits, add a where clause to this query and run it with keel sql:
# select sum(total_usd) as value, count(*) as orders from orders where order_date >= '2026-11-01' and order_date < '2026-12-01' and not refunded
```

The metric note lists `dimensions: [channel, category]`, so `keel metric` prints one row per channel and per category. For "store sales", the agent answers with the `store` row. With a period, `keel metric sales` runs every metric that matches, such as gross and net, and the agent labels the one it did not pick.

When no metric fits, query the table directly, and say which definition you used:

```sh
keel schema
keel sql "select channel, sum(total_usd) from orders group by 1"
```

Only one read-only `select` or `with` statement is allowed. To define a new metric, tell your agent the definition. See [Doc format](../reference/doc-format.md#metrics).

## Find data that lives elsewhere

Some data belongs in another system, such as contacts or live figures. The KB holds a pointer card instead:

```sh
keel source
```

## When nothing matches

`search` prints `No match in the KB`, or marks every result `[weak]`. The agent then reads `kb/index.md` and the index of the closest domain, because a note can use other words. For a count, a total, or a ranking, it also tries `keel schema` and `keel sql`. Only then does it answer "Not in the KB" instead of guessing.
