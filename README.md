# Measuring a text-to-SQL RAG pipeline: when does retrieval pay off?

I built a pipeline that turns a business question into SQL, with retrieval (RAG) over the schema of a 40-table sales data warehouse. Around it I built an **evaluation harness** that grades every answer by running its SQL. Then I used the harness to compare retrieval with the simplest alternative: putting the whole schema in the prompt.

**What it measured, on this warehouse:**

- **Cost.** Retrieval used a prompt 2.5 to 5.6 times smaller than the full schema.
- **Accuracy, measured twice.** In the first run the full schema passed 48.6% of the attempts and the best retrieval setup 39.6%. Run again about four months later, the same two setups passed 41.6% and 40.4%, and retrieval with a doubled budget passed 43.3%. The full schema was still ahead of Rerank, by 3 answers of 245 where it had been 22. By the rule set before the run that counts as replicated; the size of the lead did not reproduce.
- **Coverage.** Retrieval's limit is finding the tables. The best setup put every table the answer needs in the prompt for 38 of 49 questions, and for 42 with a doubled budget. Almost no answer passed with a needed table missing: 13 of 255 attempts in the second run.

So here retrieval paid off in cost. On accuracy the two runs disagree: the full schema led Rerank by 22 answers of 245 in the first and by 3, within noise, on the one day of the second. The runs can't say which is typical.

**Scope.** One synthetic warehouse, one retriever, one small model and 49 questions. This is a measurement of this pipeline, not a general claim about retrieval. The schema fits in the model's context, so the case where retrieval is unavoidable was not tested.

**Stack.** Python, DuckDB, sqlglot, BM25 (`rank-bm25`), sentence-transformers (a dense embedder and a cross-encoder), the Gemini and GLM APIs, GitHub Actions.

**My role.** I designed the experiment, the controls and the rules for what counts as evidence. The code was written by AI coding sessions (Claude Code) that I directed, under a split I set up: one session builds, a separate read-only session verifies, and a separate system user re-runs the full check from a fresh clone.

## What I built

```mermaid
flowchart LR
  subgraph P["Pipeline under test"]
    Q["Question"] --> R["Retrieval<br/>BM25 + dense search, fused<br/>optional cross-encoder rerank"]
    S["Schema document<br/>40 tables"] --> R
    R --> PR["Prompt construction"]
    PR --> M["LLM writes SQL"]
  end
  subgraph H["Evaluation harness"]
    M --> A[("Saved answers")]
    A --> G["Grader<br/>runs the SQL, compares with<br/>the reference result"]
    DB[("Sales warehouse<br/>synthetic")] --> G
    G --> REP["Reports<br/>pass rates, comparisons"]
  end
```

- **The pipeline under test.** Retrieval picks the tables that look relevant from the schema document. A prompt is built from them, and a language model writes the SQL.
- **The evaluation harness.** Every model answer is saved. A grader runs each answer's SQL against the database and compares the result with the result of a reference query. Reports turn the grades into pass rates and comparisons.

Generation and grading are separate: answers are saved once, and every number is recomputed from the saved answers, with no model call.

## The data: a sales warehouse with real-world problems

The database is the commercial data warehouse of a fictional wine and spirits distributor. It is synthetic: 40 tables, 784 columns and about 688,000 rows, generated from a seed. It is built around a sales force of two field teams, with their territories, visits, targets, orders and invoices.

Its problems are modelled on ones I met in real commercial warehouses:

- **Business rules that the table structure doesn't show.**
- **Load mechanics that are not written down as business rules.**
- **Uneven documentation:** seven tables carry only terse technical descriptions.
- **Documentation that contradicts the data.** The schema document is wrong in 34 places. I didn't plant these: they are mistakes made while writing it, found later by checking its claims against the data, which is how they arise in real warehouses too. They are listed in [warehouse/documentation_errors.md](warehouse/documentation_errors.md).

The first two are recorded as 40 **traps**: places where a natural query returns a plausible wrong number and no error. The database and its problems are described in [warehouse/README.md](warehouse/README.md).

## The questions and the grading

- **55 questions** a sales manager would ask. 49 have one correct answer, each with a reference SQL query. 6 must be declined, because the warehouse doesn't hold the data.
- **A question's id starts with a letter** for its kind: T for a question built on a trap (38 questions), B for a plain baseline question (8), R for a question written to be hard to retrieve for (3), D for a question that must be declined (6). The number after T is the trap's number, which is why ids go up to T40.
- **An answer passes** when its query returns the same data as the reference query, names the tables and columns a correct answer needs, and avoids the ones it must not use. The six decline questions are graded differently, by keywords in the model's reply.
- **The pass rate** is the share of passes over the 49 answerable questions and 5 runs, so 245 attempts. The model's temperature was left at the provider's default.
- **49 questions is a small set.** The smallest difference it can reliably detect is about 20 percentage points between two question-by-question results. Smaller gaps are reported as directions, not findings.

## The retrieval that was tested

- **Hybrid search.** Two searches rank the tables of the schema document: a lexical search (BM25) and a dense search (by meaning, with sentence embeddings). Their rankings are merged by reciprocal rank fusion.
- **Cross-encoder rerank.** A second, slower model scores each candidate table against the question and re-sorts the candidates.
- **Token budget.** Whole tables are added in ranked order until the prompt reaches the budget: 6,500 tokens, or 13,000 in one setup. The fill stops at the first table that doesn't fit.

The setup called **Rerank** uses all three. The **full schema** setup uses none: the whole schema document, about 32,000 tokens, goes in the prompt.

The model is `gemini-3.5-flash-lite`, a small, low-cost model that spends no reasoning tokens. The aim was a pipeline that works with a cheap model, and the low cost let every setup run 5 times.

## The result

There were two runs. The first compared the full schema with eight retrieval setups. The second, on 16 December 2026, repeated the two main setups on one day and added three new ones. Its plan and predictions were committed before any call: [docs/predictions/second_run.md](docs/predictions/second_run.md).

| Setup | First run | Second run | Prompt size | Cost of 5 runs, second run |
|---|---|---|---|---|
| Full schema | 119 of 245 (48.6%) | 102 (41.6%) | about 32,000 tokens | $2.71 |
| Rerank at 6,500 tokens | 97 (39.6%) | 99 (40.4%) | about 5,900 | $0.54 |
| Rerank at 13,000 tokens | | 106 (43.3%) | about 12,600 | $1.09 |
| Dense search alone, 6,500 | | 94 (38.4%) | about 5,900 | $0.54 |
| Lexical search alone, 6,500 | | 83 (33.9%) | about 5,700 | $0.53 |

**The full schema was still ahead of Rerank, by 3 answers of 245 where it had been 22.** By the rule set before the run that counts as replicated; the size of the lead did not reproduce. In the first run the full schema passed 22 more answers than Rerank. On the same day in the second run it passed 3 more, a difference the run can't tell from zero, and it was behind Rerank at 13,000 by 4 answers, within noise. The lead shrank because the full schema's score fell by 17 answers while Rerank's didn't move.

**I can't say why it fell.** The prompts are identical to the first run's and the provider reports the same model name. The fall is concentrated: four questions lost 14 answers between them, and the net fall is 17 (24 lost on 11 questions, 7 gained on 5). The run can't separate a change behind the model's name from other causes.

**Rerank at 13,000 scored level with the full schema** on the same day, with a prompt 2.5 times smaller. The second run can't detect a difference smaller than about 10 answers under the fixed-question interval, which counts run-to-run noise only; about 25 to 30 when the questions are treated as a sample.

## Where retrieval loses answers

For each question I checked whether the prompt held every table the reference query reads.

| | First run, Rerank | Second run, four retrieval setups |
|---|---|---|
| Passes with a needed table missing | 0 of 55 | 13 of 255 |
| Full schema on the same attempts | 22 of 55 | 91 of 255 |

- **A missing table almost always costs the answer.** The 13 passes are all on two questions. In each, the missing table was named elsewhere in the prompt, in the schema's list of tables or in another table's join description, and the model guessed column names that exist. No answer passed when a missing table wasn't named anywhere in the prompt (0 of 90).
- **With every needed table, retrieval matched the full schema.** In the first run Rerank and the full schema passed 97 of 190 each on those questions. In the second run three of the four retrieval setups passed 14 to 16 more than the full schema did that day. That reflects the full schema's lower score that day: against its first-run score, the same setups are level.

**Coverage measured on its own.** Finding the tables needs no model call, so I measured it at more budgets: [reports/retrieval_recall.md](reports/retrieval_recall.md).

| Budget (tokens) | Questions with every needed table, of 49 |
|---|---|
| 6,500 | 38 |
| 13,000 | 42 |
| 16,000 | 44 |
| no budget (about 19,000) | 46 |

Three tables are never candidates for their question at any budget. The dense search reads only the first 256 word pieces (sub-word tokens) of a table; a variant that embeds the whole table did no better at 6,500 tokens (37 questions against 38).

## What else the runs showed

- **My prediction rule was too simple.** Before the second run I predicted each new setup's score from its coverage alone. It held for two setups and failed for dense search, and its "no passes without the table" half was contradicted in all three.
- **Repair helps a little.** Sending the database's error message back for one retry added 5 answers on the full schema and 2 on Rerank.
- **Three reference queries were wrong.** With them corrected, the first run's full schema passes 118 and Rerank 92 (Rerank + values becomes the best retrieval setup, with 94); the second run gives 101 for the full schema, 96 for Rerank and 101 for Rerank at 13,000. Both answer keys are reported side by side: [reports/corrected_grading.md](reports/corrected_grading.md).
- **The lead was already thin on the questions I never reworded.** I reworded 22 of the 49 questions while building the system, after seeing the full schema's answers. On the other 27, the first run's lead was 6 answers of 135, and in the second run Rerank is ahead, 64 to 59.
- **Additions to the prompt didn't help in the first run.** Few-shot examples, the schema's own list of ambiguities, and sample column values each scored at or below Rerank alone. The eight first-run setups are in [docs/how_it_works.md](docs/how_it_works.md).
- **A stronger model made no visible difference on one run each** to the first run's full-schema score: two reasoning models scored 49.0% and 51.0% against the small model's 48.6%.

## Why you can trust the numbers

- **Plans and stopping rules were committed before the measurements ran.** They are in [docs/predictions/](docs/predictions/), next to their results, including the predictions that failed.
- **Answers are graded by execution,** not by a model's opinion, except the six decline questions.
- **The known defects are listed.** Thirteen of the 49 questions have a defect, or a reference answer that depends on a false sentence in the schema document.
- **The first run's results can be recomputed.** One script recomputes the saved values from a fresh clone: 9,153 of 10,312 come out identical and none differs unexpectedly. The others are listed, each with the reason. Details: [docs/reproduce.md](docs/reproduce.md).
- **Every model answer of both runs is in the repository,** so the second run can be re-graded too.

## Repository layout

| Folder | What lives there |
|---|---|
| `warehouse/` | the database: generator, schema document, data checks, documentation errors |
| `core/` | the 55 questions |
| `grading/` | the grader, the reference queries and their corrections, the list of traps |
| `generation/` | prompt construction, model calls, Repair |
| `retrieval/` | the hybrid search, and what each setup retrieved for each question |
| `configs/` | one file family per setup |
| `declined/` | a setup that was dropped before any model call. Not related to the decline questions |
| `reports/` | pass rates, comparisons, retrieval coverage, costs |
| `runs/` | every saved model answer, first and second run |
| `freeze/` | the first run's saved results and the script that recomputes them |
| `tests/` | the test suite |

How each component works: [docs/how_it_works.md](docs/how_it_works.md).

## Reproduce it

Build the database and verify it, in about a minute, with no API key:

```bash
python3 warehouse/build.py --as-of 2026-07-24
python3 warehouse/verify.py
```

Recomputing the saved results takes about 25 minutes: [docs/reproduce.md](docs/reproduce.md).

## Limitations, in short

- One synthetic schema, one domain, 49 answerable questions, one author.
- The full schema's score fell between the two runs, for a reason the runs can't identify.
- The second run is five runs on one day.
- Thirteen of the 49 questions have a known defect.

The full list, most serious first: [docs/limitations.md](docs/limitations.md).

## Licence

The code and the documentation are under the MIT licence: see [LICENSE](LICENSE). The saved model answers in `runs/` are outputs of third-party models, included as research data: see [runs/NOTICE.md](runs/NOTICE.md).
