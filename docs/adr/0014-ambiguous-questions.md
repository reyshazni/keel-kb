# 14. Ambiguous questions: search first, test readings for conflict, ask at most once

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
  - DiscoBench, arXiv 2606.27669 (June 2026): searching again and again instead of asking does worse than a direct guess.
  - ClariEdge, arXiv 2610.28686 (October 2026): many questions look ambiguous but resolve from the retrieved documents. Detection needs the documents.
  - Tree of Clarifications, arXiv 2310.14696 (EMNLP 2023): retrieve first, then build the readings from the documents.
  - Diversity is Not Ambiguity, arXiv 2608.03177 (August 2026): "a query is ambiguous when its valid answers cannot all be true under a single interpretation". Answers that differ are not enough.
  - Knowing but Not Showing, arXiv 2605.25284 (May 2026): models recognize ambiguity when asked, but in question answering they almost always answer directly. Retrieved context makes them ask even less.

## Decision
- The agent searches first, then decides. It asks before it searches only when the question names nothing it can search for.
- After it reads the evidence, the agent lists the readings that the evidence supports, each with its answer. The protocol makes this an explicit step, because models skip it when it is left to them.
- A question is ambiguous only when those answers conflict: they cannot all be true under one reading. If they agree, the agent answers and does not ask.
- If they conflict, the agent infers the most plausible reading from the question's words, the KB's definitions, and the conversation. It answers that reading first, names its assumption, and gives each other reading in one line with its citation. If a missing detail decides the answer, it answers each case.
- The agent asks at most one short question, and only when no reading is clearly more plausible or a wrong guess is costly. It never asks about a difference the KB does not make, and it does not search again and again to avoid the choice.
- No list of ambiguity types: the conflict test is the same for words, notes, scopes, dates, and missing details.
- `keel metric` lists the readings of a number with their values, so the conflict test for numbers needs no arithmetic by the model.
- The answer eval has an `ambiguous` question type, and the judge records whether each reply asked. The bench reports how often each setup asks on questions that are not ambiguous.

## Consequences
- An ambiguous question costs one more line per reading, not one more turn.
- The agent asks less often than an agent that asks on every unclear word, and never about a difference the KB cannot show.
- The rule lives in the `AGENTS.md` that `keel upgrade` writes, under "Ambiguous questions".
