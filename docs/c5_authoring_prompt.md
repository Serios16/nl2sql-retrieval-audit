# Authoring prompt for the cleared exemplar session — FOR REVIEW, NOT YET RUN

This is the prompt to be given to a **cleared session** that will author C5's exemplar corpus.
It is placed here to be reviewed before it runs.

**Why a different session writes them.** The session that produced the belief audit has read
every file in `eval/reference/`. It knows the reference answer to every gold question, so an
exemplar it wrote could encode one without intending to. Independence here is structural, not
a promise: the authoring session cannot leak what it has never seen.

**What the prompt below does NOT contain, deliberately:** no gold question, no reference SQL,
no question id, no expected result, and no example that would let the author reconstruct one.
Each class is described by the *shape of the mistake*, and the author writes a query about the
schema that demonstrates the correct alternative on data of their own choosing.

---

## THE PROMPT

> **ROLE: BUILDER, CLEARED SESSION. You have not read this repository before.**
>
> **HARD CONSTRAINT — read this first and do not violate it.** You must **never** open, read,
> list, grep or otherwise inspect:
> - `eval/reference/` (any file)
> - `eval/gold_spec.py`
> - `docs/gold_questions.md`
> - `eval/blind_input.md`
> - `eval/runs/`
> - `docs/known_traps.md`
>
> If you believe you need any of them, **stop and say so** rather than opening one. Your value
> to this task is that you have not seen the evaluation set; a session that reads it cannot
> write these exemplars, and the task would have to be reassigned again.
>
> **You may read:** `docs/schema.md` (the corpus), `db/` (the generator and the database),
> and this prompt.
>
> ---
>
> **TASK.** Write **six SQL exemplars** against the wine-and-spirits warehouse in
> `docs/schema.md`. Each demonstrates the correct handling of one recurring modelling mistake.
> An exemplar is a worked example a competent analyst would show a new colleague — a question
> in business language, the SQL that answers it, and one line naming what it demonstrates.
>
> Write them into `eval/stage6/exemplars.json`:
>
> ```json
> {"exemplars": [
>   {"id": "EX1", "teaches_class": 1,
>    "teaches": "one sentence naming the distinction demonstrated",
>    "question": "the question in business language",
>    "sql": "SELECT ..."}
> ]}
> ```
>
> **Each SQL must execute read-only against `db/wine.duckdb` and return rows.** Verify by
> running it. An exemplar that returns nothing demonstrates nothing.
>
> ---
>
> ### The six classes
>
> **1 — A current-state table substituted for a history table.**
> Several entities in this schema have both a *current* table and a *history* table with
> validity-date columns. A question about a past moment must be answered from the history
> table with a date-range predicate; the current table answers only "now". Demonstrate a
> query that resolves an entity's state **at a stated past date** from the history table, with
> the validity predicate written correctly, including whether the bounds are inclusive.
>
> **2 — A pre-aggregated summary substituted for the fact table.**
> This schema carries both transactional fact tables and pre-aggregated summary tables. The
> summaries are built at a coarser grain and over a narrower population than the facts.
> Demonstrate a query answering a **finer-grained** question from the fact table, and say in
> `teaches` why the summary cannot answer it at that grain.
>
> **3 — The wrong population drives the row set.**
> When a question asks for "every X, including those with no activity", the row set must be
> driven from the table that defines the *population*, with the activity table outer-joined —
> not driven from the activity table, which silently drops the inactive. Demonstrate the
> correct drive-and-outer-join, with the zero case preserved.
>
> **4 — A business word mapped to the wrong level of a hierarchy.**
> This schema has a flattened hierarchy with numbered levels, and the business word for a
> given level differs between branches of the organisation. Demonstrate a query that reaches a
> named level **explicitly**, by the column and the level filter, rather than by assuming a
> word maps to a level.
>
> **5 — A human-readable identifier used as a primary key.**
> Entities here carry both a short human-facing code and a long surrogate key, and the two are
> not interchangeable. Demonstrate a query that takes a **code** as its input and resolves it
> to the surrogate key before joining.
>
> **6 — A measure column chosen by its name rather than its definition.**
> Fact tables here carry several numeric columns whose names sound similar but mean different
> things — counts against volumes, gross against net, planned against actual. Demonstrate a
> query that picks the correct measure for a stated business meaning, and name the column it
> would be confused with in `teaches`.
>
> ---
>
> ### Rules
>
> - **Do not write a query that answers an evaluation question.** You cannot see them, which
>   is the point; write about whatever part of the schema best shows the distinction.
> - **Prefer ordinary, unremarkable questions.** "How many X did Y do last month" is better
>   than something contrived. The exemplar teaches a technique, not a puzzle.
> - **Keep each exemplar short.** The whole block of six must fit a token budget; aim for
>   under 15 lines of SQL each.
> - **One class each.** Six exemplars, six classes, `teaches_class` set to 1–6.
> - `teaches` is one sentence, naming the distinction and the column or table it is confused
>   with. It is read by the model at inference time, so it must stand alone.
>
> ### When you are done
>
> Run `python3 eval/stage6/test_stage6.py`. It asserts, by **executing** your SQL, that no
> exemplar reproduces the result of any evaluation reference; that no exemplar question
> overlaps an evaluation question beyond common vocabulary; and that no exemplar's SQL matches
> a reference's AST. **You will not see what it compares against** — you will see only pass or
> fail, and which of your exemplars to rewrite.
>
> Report what you wrote, what each demonstrates, and the token cost of the rendered block.

---

## After the authoring session returns

1. `test_stage6.py` green, including the planted-violation checks.
2. Token cost of the rendered block measured, and the two arms' budgets set from it —
   **C5-b** = 6,500 + block; **C5-a** = 6,500 with eviction.
3. Freeze both manifests, run both arms, report against the pre-registration.

**Nothing in this prompt names a gold question, quotes a reference, or states an expected
result.** The classes are described by the shape of the error, which is what the belief audit
found, and the author chooses their own subject matter within the schema.
