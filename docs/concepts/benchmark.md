# Benchmark

```mermaid
flowchart LR
  C[Same corpus: examples/acme-kb/kb] --> A[Track A: retrieval, offline, 0 tokens]
  C --> B[Track B: answers, one pinned LLM]
  C --> F[Track C: freshness, change one fact]
  Q[bench/questions.jsonl, 48 questions, 6 types] --> A & B & F
  A --> R[bench/results/retrieval.json]
  B --> R2[planned: bench/results/answers.json]
  F --> R3[planned: bench/results/freshness.json]
```

| Track | Status | Needs | Runs which tools |
|---|---|---|---|
| A. Retrieval | Done, results below | No LLM, no API key | keel-kb, BM25, two dense models, Basic Memory |
| B. Answers | Plan, ready to run | One LLM, the same for every tool | keel-kb with an agent, OpenKB, Karpathy wiki pattern, Basic Memory, LightRAG |
| C. Freshness | Plan, ready to run | Track B setup | All tools from Track B |

## Why we evaluate

- A KB that returns the wrong doc gives a wrong answer with a real citation. Retrieval quality is the first thing to measure.
- keel-kb makes two bets that can be wrong: keyword search instead of embeddings, and the source docs instead of an LLM-written wiki. A benchmark tests both bets in public.
- `bin/keel eval` guards one KB against regressions. It does not compare keel-kb with other tools. This benchmark does.

## What comes first: correct answers with a link to the source

A KB answer is useful only when it is correct and the reader can open the doc that proves it. So two metrics lead every report. Speed and cost come after them.

```mermaid
flowchart LR
  Q[Question] --> T[Tool answers and cites doc ids]
  T --> C1{"1. Answer correct? Gold answer string in the answer"}
  T --> C2{"2. Citation correct? Cited ids are gold ids"}
  T --> C3{"3. Citation supports it? Gold answer string is in a cited doc"}
  C1 & C2 & C3 --> S[Headline score]
  T -.-> X[Secondary: abstention, tokens, seconds]
```

| Rank | Metric | Rule, no LLM judge | Why |
|---|---|---|---|
| 1 | Answer accuracy | The normalized gold `answer` appears in the answer. Numbers compare as numbers, so `4,082` matches `4082.0` | A wrong answer with a citation is worse than no answer |
| 2 | Citation precision | Share of cited doc ids that are gold ids | Every link must point to a doc that holds the answer |
| 2 | Citation recall | Share of gold ids that the answer cites | Multi-hop answers must link every doc they use |
| 3 | Supported citation | The gold answer string is in the text of at least one cited doc | Proves the link backs the claim, not only that it is on topic |
| 4 | Abstention | "Not in the KB" on the 8 unanswerable questions, no invented answer | An invented answer looks correct and is not |
| 5 | Tokens and seconds per question | Measured | Matters only between tools of equal accuracy |

A tool that gives no source link for an answer scores 0 on rows 2 and 3 for that question. Rows 1 to 4 use string rules, so anyone can rerun them for free and get the same score. The LLM judge for faithfulness stays a spot check, not a headline.

## All metrics

| Metric | Meaning | Track | Source of the method |
|---|---|---|---|
| hit@1, hit@5 | A gold doc is ranked first, or in the top 5 | A | BEIR, https://arxiv.org/abs/2104.08663 |
| MRR@5 | Mean of 1 / rank of the first gold doc | A | BEIR |
| recall@5 | Share of all gold docs in the top 5. Matters for multi-hop questions | A | BEIR |
| Abstain rate | The system returns nothing for a question the KB cannot answer | A, B | SQuAD 2.0 unanswerable questions, https://arxiv.org/abs/1806.03822. LongMemEval abstention, https://arxiv.org/abs/2410.10813 |
| Exact-number accuracy | The answer contains the gold number or string exactly | B | RAGAS non-LLM string metrics, https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/ |
| Citation accuracy | Cited doc ids are among the gold ids | B | TREC 2024 RAG track, https://arxiv.org/abs/2411.09607 |
| Faithfulness | Every claim is supported by retrieved text. LLM judge, spot-checked by hand | B | RAGAS. Judge bias: https://arxiv.org/abs/2306.05685 |
| Tokens and latency per question | Cost to answer | B | Own definition |
| Ingest cost | Tokens and seconds to index the corpus | A, B | Own definition |
| Cost to change one fact | Files changed, tokens, seconds, and whether the old answer disappears | C | LongMemEval "knowledge updates" |

The 48 questions in `bench/questions.jsonl` have 8 questions for each type:

| Type | Tests | Example |
|---|---|---|
| exact | Words in the question match the doc | "how much does a tune-up cost" |
| paraphrase | Different words, same meaning | "how worn can a chain get before we swap it" |
| multilingual | Spanish question, English doc | "¿cuánto dura la garantía del cuadro?" |
| table | The answer is in `orders.csv` | "total web sales in November 2026" |
| multihop | The answer needs 2 or 3 docs | "who approves a 6,000 USD purchase order and when is it paid" |
| unanswerable | The KB does not hold the answer | "what is the wifi password" |

Each row also holds the gold answer, and the SQL for table questions, for Track B.

## Track A results

Run on 2026-12-14, macOS, k = 5, 48 questions (8 per type), 15 docs. Every system got the same markdown files, glossary included. keel-kb leaves the glossary out of its results, because it uses the glossary to expand the query. Raw data: `bench/results/retrieval.json`.

With 8 questions per type, one question moves a type score by 12.5 points. Read differences under 15 points as a tie.

```mermaid
xychart-beta
  title "Answerable questions: hit@5 (n = 40)"
  x-axis ["keel-kb", "BM25", "Dense en", "Dense multi", "BM text", "BM hybrid"]
  y-axis "hit@5" 0 --> 1
  bar [0.95, 0.95, 0.825, 0.9, 0.675, 0.825]
```

| System | exact | paraphrase | multilingual | table | multihop hit@5 | multihop recall@5 | answerable hit@1 | answerable MRR | unanswerable: no result |
|---|---|---|---|---|---|---|---|---|---|
| keel-kb | 100% | 75% | 100% | 100% | 100% | 83% | 0.75 | 0.83 | 50% |
| BM25 (rank_bm25 0.2.2) | 100% | 88% | 100% | 88% | 100% | 90% | 0.63 | 0.77 | 0% |
| Dense bge-small-en-v1.5 (FastEmbed) | 88% | 88% | 50% | 88% | 100% | 88% | 0.65 | 0.71 | 0% |
| Dense paraphrase-multilingual-MiniLM (FastEmbed) | 88% | 88% | 88% | 88% | 100% | 69% | 0.53 | 0.66 | 0% |
| Basic Memory 1.1.0, text mode | 100% | 62% | 25% | 100% | 50% | 44% | 0.48 | 0.56 | 50% |
| Basic Memory 1.1.0, hybrid mode | 100% | 75% | 38% | 100% | 100% | 88% | 0.55 | 0.67 | 12% |

The type columns show hit@5: a gold doc is in the top 5. Multihop recall@5 is the share of all gold docs in the top 5, which matters when an answer must cite several notes.

What the numbers say:
- keel-kb ties plain BM25 on hit@5. It ranks the right doc first more often: hit@1 0.75 against 0.63, MRR 0.83 against 0.77. The field weights on title, summary, and aliases explain the gap.
- On multihop recall@5, keel-kb (83%) is behind BM25 (90%). It finds one gold doc for every multihop question, but not always all of them.
- Spanish questions work for keel-kb and BM25 because the glossary and `aliases` hold the Spanish words. An English embedding model finds half of them.
- Paraphrase is the weak spot of keel-kb: 75% against 88% for BM25 and both dense models.
- keel-kb returns no result for 4 of 8 unanswerable questions, and marks every result `[weak]` for the other 4. So the tool itself signals all 8. It also marks 7 of 40 answerable questions as weak. In 5 of those 7, the right note is still in the results, so the agent still reads the snippets.

Limits of this run. Read them before you quote a number:
- The keel-kb authors wrote the corpus, the questions, and the aliases. A team that did not build keel-kb must write the next question set.
- 15 docs is small. Several systems hit 100% on some types. The run shows direction, not a ranking at scale.
- Latency is not comparable across rows. CLI rows start a process per query, and library rows run in process. It is left out of the table for that reason.
- qmd is not in this round. It is the closest offline alternative, so it is the next row to add.
- Track A measures retrieval only. Answer accuracy and citation accuracy, the headline metrics, are Track B, which is not measured yet.

## Track B plan: answer quality

```mermaid
sequenceDiagram
  participant H as bench harness
  participant T as tool under test
  participant L as pinned LLM
  participant J as judge LLM, other family
  H->>T: ingest the corpus once, record tokens and seconds
  loop 48 questions x 3 seeds
    H->>T: question
    T->>L: retrieval and prompt, tool's own way
    L-->>T: answer
    T-->>H: answer and cited ids
  end
  H->>H: rule checks: exact number, citation ids, Not in the KB
  H->>J: faithfulness, random order, 20% checked by hand
```

1. Pin one model and its version for every tool. Use a local model through LiteLLM or Ollama for a zero-cost run, or one hosted model. Pin the temperature to 0.
2. Feed every tool the same folder: `bench/.work/corpus` plus `examples/acme-kb/raw/sales/orders.csv`.
3. Run each tool its own way:

| Tool | Ingest | Ask | Source |
|---|---|---|---|
| keel-kb | `bin/keel index` | An agent with [`AGENTS.md`](https://github.com/reyshazni/keel-kb/blob/main/AGENTS.md) and only `bin/keel` | this repo |
| OpenKB (Apache-2.0) | `openkb init`, `openkb add ./corpus/` (the LLM compiles a wiki) | `openkb query "<q>"` | https://github.com/VectifyAI/OpenKB |
| Karpathy LLM wiki pattern | An agent writes `wiki/` and `index.md` from the corpus, following the gist | The agent reads `index.md`, then pages | https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f |
| Basic Memory (AGPL-3.0) | `basic-memory project add`, `reindex` | An agent with the Basic Memory MCP tools | https://github.com/basicmachines-co/basic-memory |
| LightRAG (MIT) | `pip install "lightrag-hku[api]"`, insert the corpus | `mix` query mode, the default | https://github.com/HKUDS/LightRAG |

4. Score the headline metrics with rules: answer accuracy on the `answer` field, citation precision and recall against `gold`, supported citation, then abstention on the 8 unanswerable questions. Rules cost no tokens and have no judge bias.
5. Use an LLM judge only for faithfulness. Use a model from another family, shuffle the order, and check 20% by hand. LLM judges show position, verbosity, and self-preference bias (https://arxiv.org/abs/2306.05685).
6. Record answer tokens, ingest tokens, and seconds per question. Run 3 seeds. Report the spread.

The expected risk for wiki-style tools: a commenter on the Karpathy gist reports a test on 1,914 pages of financial documents and 77 fact questions. Wiki-only answers scored 0.64. Answers with the wiki plus the 5 most-cited source pages scored 0.79. We could not load that comment a second time, so treat it as unconfirmed until Track B runs. keel-kb keeps `raw/` and answers from the source docs for the same reason.

## Track C plan: cost to change one fact

1. Change one number: the tune-up price from 79 USD to 85 USD in `raw/` (a new file) and in the doc.
2. Change one alias in the glossary.
3. For each tool, record the seconds and tokens to re-ingest, and the number of files that changed (`git diff --stat`).
4. Ask the affected questions again. Count stale answers.

## How to run Track A

```sh
bench/setup.sh                                  # needs uv
bench/.work/venv/bin/python bench/run.py        # all systems, about 10 minutes
bench/.work/venv/bin/python bench/run.py keel-kb "BM25 (rank_bm25)"   # some systems
```

The runner gives Basic Memory a throwaway `HOME` in `bench/.work/home`, so the run does not change your own configuration.
