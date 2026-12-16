# How it works

This page follows one question through the system, from the database it is asked about to the pass or fail it receives.

Each section describes one component, then gives its key design decision and its results.

---

## 1. The database: `warehouse/`

A synthetic B2B wine and spirits distribution warehouse: 40 tables, 784 columns, 103 documented joins and about 688,000 rows. `build.py` generates it from a seed, for a chosen "today" (the results use 2026-07-24). The same seed and date give the same data on the same kind of machine, and a fingerprint over the data checks it.

**Key design decision.** The data contains 40 documented traps: places where a natural query returns a plausible wrong number without raising an error. Typical ones are double counting through a join, the wrong date column, or a filter the documentation describes but the column name doesn't reveal. 38 of the traps have a test question.
- `verify.py` runs 86 checks: that each trap's conditions exist in the data, that the data is skewed like real business data, and that it matches the schema text.
- A second script, `grading/check_traps_fire.py`, runs each trap's wrong query. It tests a predicted size for 27 of the 38 traps, and only a difference from the right answer for the other 11.

Seven tables are deliberately under-documented, as in real warehouses.

**Results.** One command builds the database in about 25 seconds, and the fingerprint says whether it's the same one the results were measured on.

## 2. The gold questions: `core/gold_questions.py`

55 questions a sales manager would ask. 49 have one correct answer. 6 must be declined, because the warehouse doesn't hold the data. Each answerable question has a reference query in `grading/reference/`, plus a contract: which tables and columns a correct query must, or must not, name.

**Key design decision.** The reference queries were rewritten from scratch by two separate AI sessions. They saw only the schema document and the question text, never the original references. Every disagreement was settled by finding which side was wrong. It found real errors in the references, and those were fixed. It didn't find all of them: a second blind check later found three references still wrong (T17, T26 and T40). They are kept as they are and reported in [limitations.md](limitations.md), item 3.

**Results.** 49 reference queries, each run against the database every time grading runs. No expected answer is stored as a fixed number.

## 3. Retrieval: `retrieval/` and `configs/`

The schema document is cut into 42 chunks: one per table, plus a preamble and the ambiguity register (a section listing known pitfalls). Two searches rank the chunks:
- lexical search (BM25);
- dense search (sentence embeddings, compared by exact cosine similarity).

The two rankings are merged by reciprocal rank fusion, which works on rank positions because the two kinds of score can't be compared directly. Each setup in `configs/` then decides what goes into the prompt:
- cross-encoder reranking: a slower model scores the question and each table together;
- column pruning by lexical match to the question;
- an added block of sample column values, few-shot examples, or neutral filler.

**Key design decision.** What each setup retrieved for each question is saved in a manifest in `retrieval/manifests/`, so a later change to the search can't silently change a result. The answer key is kept away from the search: the trap list lives in `grading/`, and the indexer may read exactly one file, `warehouse/schema.md`. A test proves that pointing it anywhere else is refused.

**Results.** Dense search compares the question with all 42 chunks directly. An earlier version used a vector database whose approximate index sometimes dropped a chunk. At 42 chunks, exact search is the right tool. It gave the same rankings on all 55 questions, and it can't drop one. The ranking comparison is recorded in the message of commit `3c566de`.

## 4. Prompt construction: `generation/prompt.py`

The one function that builds the text sent to the model. Nothing else is allowed to touch prompt construction.

**Key design decision.** Every setup's prompt is built by the same function, so the setups differ only in the retrieved context. The example setups add one slot for the example block; every other rule is word-for-word the same. The prompt rules are data, and each one can be switched off; a test proves the prompt changes when one is.

**Results.** Any prompt in the saved runs can be rebuilt and compared by its hash. The full rule-by-rule ablation hasn't been run yet.

## 5. Generation: `generation/orchestrator.py` and `generation/client.py`

The loop that asks each question 5 times per setup and writes every raw response to `runs/generation/`, with the token counts as reported by the provider. `client.py` hides the difference between providers (Gemini, GLM). The orchestrator never grades anything.

**Key design decision.** Only transport failures are retried. A refusal, an empty answer or a truncated one is a real answer, and it gets graded as one. Retrying those would let the model try until it got lucky.

**Results.** Every number in this project comes from those saved files. Calling a model again isn't needed to check anything.

## 6. Grading: `grading/grader.py`

The grader. First come three safety gates:
1. the raw text is scanned for forbidden statements;
2. the extracted SQL must parse as one read-only SELECT over real tables, calling only allow-listed functions;
3. the database connection itself is opened read-only.

Then the query runs, and its result is compared with the reference result. Last comes a shape check: does the query name the tables and columns a correct answer needs, and avoid the ones it must not use? There are seven outcomes: PASS, PASS_WRONG_SHAPE, FAIL_WRONG_RESULT, FAIL_ERROR, NO_ANSWER, DECLINE_CORRECT and DECLINE_INCORRECT.

**Key design decision.** Grading is done by execution, not by a model's opinion. The gates are an allow-list: name what's permitted and refuse everything else, because a deny-list can only refuse what its author already imagined. And "today" is the build's own date (`grading/dates.py`), never the wall clock, as long as the build's date file is present.

Every saved answer of the full-schema setup (C0) is also graded against the same database rebuilt six months later. A query with a hard-coded date passes once and fails there. Only 19 of the 49 questions can tell the two dates apart. On those, all 46 passing answers still passed.

**Results.** An answer passes only if it returns the right data and names the right tables and columns. That isn't proof it used them correctly.

## 7. Reports: `reports/`

- `pass_rates.py` turns saved records into pass rates. It refuses to run if the log was graded against a different database.
- `by_reference_completeness.py` splits every result into "a needed table was missing" and "every table was there and the model was still wrong".
- `paired_comparison.py` compares each setup with its base, question by question, with intervals.
- `held_out_split.py` reports the 27 questions whose wording never changed.
- `costs.py` reports tokens and dollars.

**Key design decision.** A number is never pooled across two causes when the distinction is the thing being measured. And when two legitimate ways of computing an interval disagree, both are reported, and the narrower one's bias is named.

The default interval is the fixed-question one: given these 49 questions, how much of a difference could be run-to-run noise? The questions were written by hand to cover named traps, not drawn from a larger population, so there is no wider set of questions for a result to generalise to. The clustered interval, which treats the questions as a sample, is reported beside it, and is the one to read for any claim beyond these 49.

**Results.** The finding in the README ("the whole gap comes from those 11 questions") is a direct output of the completeness split, not an interpretation.

## 8. Reproducibility check: `freeze/`

`expected.json` records 10,312 values from the original runs. `acceptance.py` re-runs 117 commands from a fresh copy of the repository and puts every saved value in one of four columns:
- **proven:** recomputed and equal;
- **masked:** dates and timings;
- **unproven:** can't be recomputed here, with the reason;
- **declared:** text corrected after the results were saved, each change listed.

**Key design decision.** Before it starts and after it finishes, the script checks 94 saved input files by hash, and it refuses to start on a modified copy. It's also tested against planted violations, such as a changed number, a skipped script or a changed file. The point is to show that it fails when it should, not only that it passes.

**Results.** The clean-room run of the published version, by a separate user with no access to the build history: 9,153 proven, 15 masked, 1,120 unproven, 24 declared (values that differ by a declared fix), and **0 unexpected differences**.

---

## What breaks, and where you'd see it

| If this went wrong… | …you'd see it here |
|---|---|
| The database was built differently | `verify.py`: the fingerprint fails; `pass_rates.py` refuses to run |
| A needed table wasn't retrieved | the completeness split: a "table missing" fail |
| The model wrote destructive SQL | the grader's gates: refused, never executed |
| A saved input file changed | `acceptance.py` refuses to start |
| A script stopped writing its output | `acceptance.py`: the file is deleted before the run, so it would come back missing |
