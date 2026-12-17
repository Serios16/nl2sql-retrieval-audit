# How it works

This page walks through the components in the order a question passes through them: the database it is asked about, the retrieval that picks tables for it, the prompt, the model call, the grade, and the reports.

Each section describes one component, then gives its key design decision and its results. Question ids start with a letter: T for a question built on a trap, B for a baseline question, R for a question written to be hard to retrieve for, D for a question that must be declined.

---

## The setups

A setup is one way of deciding what goes into the prompt. Each has a code, used in file names and reports. Two terms: the **ambiguity register** is the last section of the schema document, which lists the known kinds of ambiguity in the warehouse; the **few-shot examples** are six solved question-and-SQL pairs.

| Code | Setup | What goes in the prompt | First run | Second run |
|---|---|---|---|---|
| C0 | Full schema | The whole schema document. No retrieval | 48.6% | 41.6% |
| C0R | Full schema − register | The whole schema, without its ambiguity register | 51.8% | |
| C1 | Top-5 | Hybrid search; the top 5 tables | 33.1% | |
| C2 | Top-10 Narrow ¹ | The top 10 tables, with columns pruned by word match to the question | 34.7% | |
| C3 | Linked tables | Top-5, plus tables reached through foreign-key joins | dropped ² | |
| C4 | Rerank | Hybrid search, then rerank; whole tables up to 6,500 tokens | 39.6% | 40.4% |
| C4R | Rerank + register | Rerank, with the ambiguity register always included, in the same budget | 33.9% | |
| C5a | Rerank + examples (squeezed) | Rerank, plus the six examples, in the same budget | 33.9% | |
| C5b | Rerank + examples | Rerank, plus the examples, with the budget enlarged by their size | 32.7% | |
| C5n | Rerank + filler | The control for C5b: the same enlarged budget, filled with neutral prose | 35.9% | |
| C6 | Rerank + values | Rerank, plus the values of each text column with at most 12 distinct values | 38.0% | |
| C7 | Rerank at 13,000 | Rerank with a budget of 13,000 tokens | | 43.3% |
| C8 | Lexical alone | The lexical search's ranking only; whole tables up to 6,500 tokens | | 33.9% |
| C9 | Dense alone | The dense search's ranking only; whole tables up to 6,500 tokens | | 38.4% |

¹ One of this setup's rules never fired. It is reported as it ran.
² Tested without model calls against a rule set in advance: continue only if at least 3 more questions got every needed table. It gained 1, so it was dropped.

The first-run retrieval setups are close to each other: Rerank's lead over Rerank + values is 4 answers out of 245. Top-5 to Rerank changes two things at once, the ranking and how the prompt is filled, so the reranker's own effect is not isolated. Each addition (register, examples, values) is compared with Rerank without it.

Repair is not a setup: it is a second step applied after the full schema and after Rerank in the second run. When an answer's SQL fails to execute, the database's error message is sent back once, and the second answer is graded.

---

## 1. The database: `warehouse/`

A synthetic B2B wine and spirits distribution warehouse: 40 tables, 784 columns and about 688,000 rows. `build.py` generates it from a seed, for a chosen "today" (the results use 2026-07-24). The same seed and date give the same data on the same kind of machine, and a fingerprint over the data checks it.

The business it models and the problems it reproduces are described in [warehouse/README.md](../warehouse/README.md). The schema document also contradicts the data in 34 places; those are listed in `warehouse/documentation_errors.md` and left as they are.

**Key design decision.** The data contains 40 documented traps: places where a natural query returns a plausible wrong number without raising an error. Typical ones:

- double counting through a join;
- the wrong date column;
- a filter the documentation describes but the column name doesn't reveal.

38 of the traps have a test question. Two scripts check the traps:

- `verify.py` runs 86 checks on the data: that each trap's conditions exist, and that the data is skewed like real business data. A separate script, `check_schema_docs.py`, checks that every table, column and join in the schema document exists in the database.
- `grading/check_traps_fire.py` runs each trap's wrong query. It tests a predicted size for 27 of the 38 traps, and only a difference from the right answer for the other 11.

**Results.** One command builds the database in about 25 seconds, and the fingerprint says whether it's the same one the results were measured on.

## 2. The gold questions: `core/gold_questions.py`

55 questions a sales manager would ask. 49 have one correct answer. 6 must be declined, because the warehouse doesn't hold the data. Each answerable question has a reference query in `grading/reference/`, plus a contract: which tables and columns a correct query must, or must not, name.

These 55 questions are the gold set: every result in this project is measured on them. 49 answerable questions is a small set. The smallest difference it can reliably detect is about 20 percentage points, so smaller gaps are reported as directions, not findings (see "Scale" in [limitations.md](limitations.md)).

**Key design decision.** The reference queries were rewritten from scratch by two separate AI sessions. They saw only the schema document and the question text, never the original references. Every disagreement was settled by finding which side was wrong. It found real errors in the references, and those were fixed. It didn't find all of them: a second blind check later found three references still wrong (T17, T26 and T40). And no blind check can find an error that comes from the schema document itself, because the rewriting sessions read the same document. The original queries are kept, and corrected versions sit beside them in `grading/reference_corrected/`. Every result is reported under both.

**Results.** 49 reference queries, each run against the database every time grading runs. No expected answer is stored as a fixed number.

## 3. Retrieval: `retrieval/` and `configs/`

The schema document is cut into 42 chunks: one per table, plus a preamble and the ambiguity register (the section that lists the known kinds of ambiguity). Two searches rank the chunks:
- lexical search (BM25);
- dense search, which ranks by meaning (sentence embeddings, compared by exact cosine similarity).

The two rankings are merged by reciprocal rank fusion, which works on rank positions because the two kinds of score can't be compared directly.

A retrieval setup then fills the prompt with whole table chunks, best first, until the **token budget** is reached: 6,500 tokens, or 13,000 in Rerank at 13,000. The fill stops at the first chunk that doesn't fit. The budget is an estimate made before the call: tokens are counted with the `cl100k_base` encoding and scaled by a fixed factor of about 1.13 to approximate the model's own count. The sizes in the README are the counts the provider reported afterwards. Two more setups have a larger budget by design: Rerank + examples and its filler control add a block of text and enlarge the budget by exactly its size. Rerank + values fills to 6,500 and adds the values afterwards, so its prompts are larger too.

Each setup in `configs/` decides what goes into the prompt:
- cross-encoder reranking: a slower model scores the question and each table together;
- column pruning by lexical match to the question;
- an added block of sample column values, few-shot examples, or neutral filler.

**Key design decision.** What each setup retrieved for each question is saved in a manifest in `retrieval/manifests/`, so a later change to the search can't silently change a result. The answer key is kept away from the search: the trap list lives in `grading/`, and the indexer may read exactly one file, `warehouse/schema.md`. A test proves that pointing it anywhere else is refused.

**Results.** `reports/retrieval_recall.py` measures retrieval on its own, with no model call: for how many questions does the prompt hold every table the reference query reads?

- Rerank, the best setup, reaches 38 of 49 questions at 6,500 tokens, 44 at 16,000 and 46 with no budget.
- Of the 22 tables it misses at 6,500, 3 were never candidates, 10 were ranked too low for the budget, and 9 would have fitted in the space left when the fill stopped.
- The embedding model (`all-MiniLM-L6-v2`) reads only the first 256 word pieces of a chunk, and 39 of the 42 chunks are longer. A variant that embeds each chunk in windows was measured and did no better: at 6,500 tokens it reaches 37 questions against 38, and it is within one question either way at the other budgets. The cross-encoder already scores long chunks in windows, and the lexical search reads the whole chunk.

Before it reports anything, the script must rebuild the saved Rerank result for all 55 questions exactly.

Dense search compares the question with all 42 chunks directly. An earlier version used a vector database with an approximate index, which can leave a chunk out. At 42 chunks, exact search is the right tool: it reproduced the saved rankings on all 55 questions, and it can't leave one out.

## 4. Prompt construction: `generation/prompt.py`

The one function that builds the text sent to the model. Nothing else is allowed to touch prompt construction.

**Key design decision.** Every setup's prompt is built by the same function, so the setups differ only in the retrieved context. The example setups add one place for the example block; every other rule is word-for-word the same. The prompt rules are data, and each one can be switched off; a test proves the prompt changes when one is.

**Results.** Any prompt in the saved runs can be rebuilt and compared by its hash. The full rule-by-rule ablation hasn't been run yet.

## 5. Generation: `generation/orchestrator.py` and `generation/client.py`

The loop that asks each question 5 times per setup and writes every raw response to `runs/generation/`, with the token counts as reported by the provider. `client.py` hides the difference between providers (Gemini, GLM). Sampling settings such as temperature are not set, so the provider's defaults apply; that is where the run-to-run variation comes from. The orchestrator never grades anything.

**Key design decision.** Only transport failures are retried. A refusal, an empty answer or a truncated one is a real answer, and it gets graded as one. Retrying those would let the model try until it got lucky.

The second run has its own runner, `generation/second_run.py`. It runs the setups in interleaved rounds, so that no setup is measured earlier in the day than another, and it stops at a spending cap. `generation/repair.py` is the Repair step: it sees the failed answer and the database's error message, never the reference result or the grade.

**Results.** Every number in this project comes from those saved files, in `runs/`. Calling a model again isn't needed to check anything.

## 6. Grading: `grading/grader.py`

The grader. First come three safety gates:
1. the raw text is scanned for forbidden statements;
2. the extracted SQL must parse as one read-only SELECT over real tables, calling only allow-listed functions;
3. the database connection itself is opened read-only.

Then the query runs, and its result is compared with the reference result. Last comes a shape check: does the query name the tables and columns a correct answer needs, and avoid the ones it must not use? The six decline questions have no query to run; they are graded by keywords in the model's reply. There are seven outcomes: PASS, PASS_WRONG_SHAPE, FAIL_WRONG_RESULT, FAIL_ERROR, NO_ANSWER, DECLINE_CORRECT and DECLINE_INCORRECT.

Only PASS counts in a pass rate. PASS_WRONG_SHAPE, a right result from the wrong tables or columns, is recorded and not counted. How two results are compared, and where that comparison is loose, is under "How answers are compared" in [limitations.md](limitations.md). For the decline questions a second, fairer keyword rule is reported beside the original one.

**Key design decision.** Grading is done by execution, not by a model's opinion. The gates are an allow-list: name what's permitted and refuse everything else, because a deny-list can only refuse what its author already imagined. And "today" is the build's own date (`grading/dates.py`), never the wall clock, as long as the build's date file is present.

Every saved answer of the full-schema setup (C0) is also graded against the same database rebuilt six months later. A query with a hard-coded date passes once and fails there. Only 19 of the 49 questions can tell the two dates apart. On those, all 46 passing answers still passed.

**Results.** An answer passes only if it returns the right data and names the right tables and columns. That isn't proof it used them correctly.

## 7. Reports: `reports/`

- `pass_rates.py` turns saved records into pass rates. It refuses to run if the log was graded against a different database.
- `by_reference_completeness.py` splits every result into "a needed table was missing" and "every table was there and the model was still wrong".
- `paired_comparison.py` compares each retrieval setup with Rerank, question by question, with intervals.
- `retrieval_recall.py` measures retrieval on its own, at several budgets.
- `corrected_grading.py` reports every first-run result under the original and the corrected answer key.
- `second_run_result.py` reports the second run: whether the two repeated setups moved, each prediction against its result, and Repair before and after.
- `held_out_split.py` reports the 27 questions whose wording never changed, next to the 22 that were reworded. The script's name is historical: these questions were not set aside in advance.
- `costs.py` reports tokens and dollars.

**Key design decision.** A number is never pooled across two causes when the distinction is the thing being measured. And when two legitimate ways of computing an interval disagree, both are reported, and the narrower one's bias is named.

Two intervals are reported. The default is the fixed-question interval: given these 49 questions, how much of a difference could be run-to-run noise? The questions were written by hand to cover named traps, not drawn from a larger population, so there is no wider set of questions for a result to generalise to. The clustered interval, which treats the questions as a sample, is reported beside it, and is the one to read for any claim beyond these 49.

**Results.** The table "Where retrieval loses answers" in the README is a direct output of the completeness split. "Needed table" means a table the reference query reads, so the split depends on the reference queries being right.

## 8. Reproducibility check: `freeze/`

`expected.json` records 10,312 values from the original runs. `acceptance.py` re-runs 117 commands from a fresh copy of the repository and puts every saved value in one of four columns:
- **proven:** recomputed and identical;
- **masked:** dates and timings, which can never match;
- **unproven:** can't be recomputed here, with the reason;
- **declared:** differs because of a fix made after the results were saved, each change listed.

**Key design decision.** Before it starts and after it finishes, the script checks the saved input files by hash, and it refuses to start on a modified copy. It's also tested against planted violations, such as a changed number, a skipped script or a changed file. The point is to show that it fails when it should, not only that it passes.

**Results.** The counts of the published run are in [reproduce.md](reproduce.md).

---

## What breaks, and where you'd see it

| If this went wrong… | …you'd see it here |
|---|---|
| The database was built differently | `verify.py`: the fingerprint fails; `pass_rates.py` refuses to run |
| A needed table wasn't retrieved | the completeness split: a "table missing" fail |
| The model wrote destructive SQL | the grader's gates: refused, never executed |
| A saved input file changed | `acceptance.py` refuses to start |
| A script stopped writing its output | `acceptance.py`: the file is deleted before the run, so it would come back missing |
