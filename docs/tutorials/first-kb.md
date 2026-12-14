# Tutorial: your first answered question in 10 minutes

```mermaid
flowchart LR
  A[1. Clone] --> B[2. bin/setup] --> C[3. Search] --> D[4. Read a section] --> E[5. Follow the graph] --> F[6. Query a table] --> G[7. Ask an agent]
```

You use the fictional demo company Acme Bikes in `examples/acme-kb`. You need git 2.42 or newer and Python 3.9 or newer.

## 1. Clone

```sh
git clone https://github.com/reyshazni/keel-kb.git
cd keel-kb
```

## 2. Set up

```sh
bin/setup
```

The last line is `SETUP OK`. If a line starts with `SETUP FAILED`, do what it says, then run `bin/setup` again.

## 3. Search

The question is: "Who approves a refund of 500 USD?"

```sh
bin/keel search "who approves a refund of 500 USD"
```

The first two results are `finance-approval-limits` and `sales-process-a-refund`. Each result shows a summary and the lines that matched. Most questions stop here or at the next step.

Now ask in Spanish. The glossary maps `reembolso` to `refund`:

```sh
bin/keel search "¿quién aprueba un reembolso?"
```

## 4. Read only the section you need

```sh
bin/keel get finance-approval-limits
```

The table says: store manager, 200.01 to 1,000 USD. That is the answer, with its citation `(finance-approval-limits)`.

## 5. Follow the graph

What comes before a refund, and what does it depend on?

```sh
bin/keel graph neighbors sales-process-a-refund
```

You see `sales-handle-a-return --next-->` the refund, a `depends_on` or `related` link to the approval limits, and `uses` links to the POS card and the orders table.

## 6. Query a table

```sh
bin/keel schema orders
bin/keel sql "select count(*) as refunded from orders where refunded"
```

The result is `3`. Agents query numbers. They never copy them from a spreadsheet.

## 7. Ask an agent

Open your coding agent in the repo folder. Claude Code reads `CLAUDE.md`, which points to [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md). Other agents read [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) directly. Ask:

```text
A customer returns a 1,299 USD bike after 10 days, unridden. Who must approve the refund?
```

The agent follows the answer protocol in [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md). It answers "the owner, because the amount is above 1,000 USD" and cites `(sales-process-a-refund)` and `(finance-approval-limits)`.

Then ask something the KB does not hold:

```text
What is the parental leave policy?
```

The agent answers "Not in the KB" and asks whether you know the answer.

## Next

- Add a rule: [How to add knowledge](../how-to/add-knowledge.md).
- Use keel-kb for your own company: [How to start your own KB](../how-to/start-your-own-kb.md).
