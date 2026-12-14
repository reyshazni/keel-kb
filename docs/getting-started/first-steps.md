# First steps

This takes 10 minutes. You use the demo KB of Acme Bikes, a fictional bike shop, from step 4 of [Installation](installation.md). If you skipped it, run `keel init acme-demo --demo` first.

Start your agent inside the demo folder:

```sh
cd acme-demo
claude          # or codex, or agy
```

## 1. Ask a question

Ask:

```text
Who approves a refund of 500 USD?
```

The agent searches, reads one section, and answers: "The store manager approves refunds from 200.01 to 1,000 USD. (finance-approval-limits)". The id at the end links to the note, `kb/docs/finance/finance-approval-limits.md`. Open it to check the answer.

## 2. Ask in another language

```text
¿Quién aprueba un reembolso?
```

The glossary maps `reembolso` to `refund`, so a Spanish question finds an English note.

## 3. Ask for a number

```text
How many orders were refunded?
```

The agent runs a query on the orders spreadsheet and answers "3 (data-orders)". It does not read the number from text.

## 4. Ask something the KB does not hold

```text
Do we ship internationally?
```

Search finds no match, so the agent answers "Not in the KB" and asks if you know the answer. When search finds only loose matches, it marks them `[weak]`, and the agent still answers "Not in the KB" unless a match holds the answer.

## 5. Tell it something new

```text
From January, staff discount is 25%, not 20%.
```

The agent saves your exact words as a source, finds the note that says 20%, and asks you to confirm. Then it shows the change. Say yes to save it, or no to stop.

## The same without an agent

Every step above is a `keel` command. You can run them yourself in the `acme-demo` folder:

```sh
keel search "who approves a refund of 500 USD"
keel get finance-approval-limits
keel sql "select count(*) from orders where refunded"
```

## Next

- [Create or join a KB](../guides/start-your-own-kb.md)
- [Why keel-kb works this way](../concepts/why-keel-kb.md)
