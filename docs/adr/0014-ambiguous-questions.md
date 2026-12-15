# 14. Ambiguous questions: resolve with the KB, answer, ask at most once

Date: 2026-12-15. Status: accepted.

## Context
- In the answer eval, keel's agent lost questions that had two fair readings. "store sales total" can mean the store channel or the whole shop. "which bike sold the most units" can count refunded orders or not. Search found the right note and table each time. The agent picked one reading and did not show the other.
- An agent that asks back on every unclear word is slow. An agent that always guesses answers the wrong question.
- Sources:
  - Claude's Constitution (Anthropic, January 2026): identify "the most plausible interpretation", consider "multiple interpretations when the request is ambiguous", and "ask for clarification in cases of genuine ambiguity". It also names as a fault an agent that "checks in or asks clarifying questions more than necessary".
  - Claude Sonnet 5 system prompt (Anthropic, November 2026): pick the most reasonable interpretation, state the assumption briefly, and answer. Ask "at most one question while still attempting what it can".
  - AIR, arXiv 2610.24248 (October 2026): build the competing interpretations, run each one, and treat a question as ambiguous only when the results differ. Ground the clarifying question in that difference.
  - RAC, arXiv 2601.11722 (January 2026): a clarifying question must come from the retrieved documents, not from the model's own knowledge.
  - MuddleBench, arXiv 2612.05041 (December 2026): unclear wording and missing information are separate problems. Agents tend to act anyway when information is missing.
  - Uncertainty-aware clarification, arXiv 2606.03135 (ICML 2026): ask only when the answer reduces uncertainty about the goal. It gave 3.7% more success for 0.3 more steps.
  - AmbigQA, arXiv 2004.10645 (EMNLP 2020): answer each plausible reading.

## Decision
- A question is ambiguous only when the KB supports two or more readings that give different answers. The agent checks this with keel, not from memory: the glossary, the strong hits of `keel search`, each matching metric, the dates and `superseded_by`, and the conditions in a note.
- If every reading gives the same answer, the agent answers and does not ask.
- If the readings differ, the agent answers the most plausible reading first and names its assumption. A word that names a value in the KB, such as a channel, decides the reading. It then gives each other reading in one line, with its citation.
- If a missing detail decides the answer, such as an amount, the agent answers each case.
- The agent ends with at most one short question about the difference. It never asks about a difference the KB does not make.
- `keel metric` supports this. A word that names a value of a metric's dimension becomes a filter, and keel prints each reading with its number and says whether they differ.
- The answer eval gets an `ambiguous` question type: one question per kind of ambiguity, with all readings as the expected answer.

## Consequences
- An ambiguous question costs one more line per reading, not one more turn.
- The agent asks less often than an agent that asks on every unclear word, and never about a difference the KB cannot show.
- The rule lives in the `AGENTS.md` that `keel upgrade` writes, under "Ambiguous questions".
