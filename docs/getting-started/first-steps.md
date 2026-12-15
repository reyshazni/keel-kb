# First steps

Ask the Acme Bikes demo 5 kinds of question in 10 minutes. Start your agent in the demo folder from [Installation](installation.md):

```sh
cd acme-demo
claude          # or codex, or agy
```

| You type | The agent |
|---|---|
| `Who approves a refund of 500 USD?` | Answers "the store manager" and cites `finance-approval-limits`. Open the note to check it. |
| `¿Quién aprueba un reembolso?` | Finds the English note through the glossary alias `reembolso`, and answers in Spanish. |
| `How many orders were refunded?` | Queries the orders table and answers "3", citing `data-orders`. |
| `Do we ship internationally?` | Answers "Not in the KB" and asks if you know. It never guesses. |
| `From January, staff discount is 25%, not 20%.` | Saves your words, finds the note that says 20%, and shows the change. Say yes to save it. |

Each step is a `keel` command that you can also run yourself:

```sh
keel search "who approves a refund of 500 USD"
keel get finance-approval-limits
keel sql "select count(*) from orders where refunded"
```

Next: [Create or join a KB](../guides/start-your-own-kb.md), [Ask questions](../guides/ask-questions.md), or [Add knowledge](../guides/add-knowledge.md).
