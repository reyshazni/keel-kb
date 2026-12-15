# Ask questions

Ask your agent in plain words, in any language. It answers from the KB and cites a note id for each fact. If no note holds the answer, it says "Not in the KB". This page shows the commands the agent runs, so you can run them too. The full protocol is in [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/keel/assets/AGENTS.md).

## Find and read

```sh
keel search "who approves a refund" --also "refund approval limit" --also "sign-off manager"
keel get finance-approval-limits
```

`search` shows the top 5 notes and marks a low score `[weak]`. A note can use other words than your question. So the agent adds 2 or 3 `--also` keyword sets, and keel merges the results. A question in another language matches through the glossary aliases.

`get` prints a note with its sources. The agent reads a short note whole and opens at most 3 notes.

To see the steps before and after a process step, run `keel graph neighbors <id>`.

## Get a number

A metric note fixes what a word such as "sales" means.

```sh
keel metric sales --from 2026-11-01 --to 2026-12-01
```

It prints a total, then one row per channel, category, or other dimension. `--to` is exclusive. If several metrics match, such as gross and net sales, keel runs each one. A word that is not a metric name but a value of a dimension, such as `store` in `keel metric store sales`, is read as a filter. keel then lists each reading with its number. If the readings differ, the agent answers the one that matches your words first, lists the others, and asks one short question to confirm.

If no metric fits, the agent queries the table and says which definition it used:

```sh
keel schema
keel sql "select channel, sum(total_usd) from orders group by 1"
```

To define a new metric, tell your agent the definition. See [Doc format](../reference/doc-format.md#metrics).

## Data in another system

`keel source` lists cards that point to data the KB does not hold, such as contacts or live figures.

## When nothing matches

Before it answers "Not in the KB", the agent reads `kb/index.md` and the closest domain index. For a count or a total, it also tries `keel sql`. Then it asks if you know the answer. If you do, it [adds it](add-knowledge.md).
