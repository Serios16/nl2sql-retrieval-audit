# Reference queries — evaluation ground truth

One `.sql` file per non-DECLINE gold question (`docs/gold_questions.md`). Each is the
*correct* query for its question; its result is the ground truth the harness grades
candidates against.

## These are ground truth. Do not index them. Do not reuse them as exemplars.

**CRITICAL — read before any later stage:**

- **Never index these files.** They are the answer key. Indexing them (into the retrieval
  corpus, embeddings, or any store the system can retrieve from) invalidates every
  evaluation number, exactly as indexing `docs/known_traps.md` would.
- **Never reuse a reference query as a retrieval exemplar.** Few-shot exemplars for the
  SQL-generation stage will be written **separately** and must stay **disjoint** from this
  set. If an exemplar is copied from here, the eval is measuring memorisation of the answer,
  not generalisation. Keep the two sets provably non-overlapping.

Retrieval, embeddings, exemplars and prompt construction are out of scope for this stage;
this note exists so a later stage does not quietly cross the line.

## What's here

- 38 TRAP + 3 RETRIEVAL_HARD + 8 BASELINE = **49** reference queries (`T*`, `R*`, `B*`).
- The 6 DECLINE questions (`D01`–`D06`) have **no** reference query — declining is the
  correct behaviour, graded on the refusal's stated reason (`eval/gold_spec.py`), not on a
  result.

## Anchor

Reference SQL is **anchor-relative**, not date-literal: every period is expressed over
`CURRENT_DATE` (`date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH` …), which keeps each
file valid standalone SQL while letting it resolve to the right window at any build date.
`eval/anchor.py` binds `CURRENT_DATE` — and `current_date`, `now()`, `today()` and
`CURRENT_TIMESTAMP` — to the date recorded in `db/build_meta.json`, so a database built with
`--as-of` is graded against its own anchor rather than the wall clock.

`eval/anchor.py` `PERIODS` is the single definition of every window. No other file restates a
period as a date literal.

The reference anchor is `python db/generate.py --as-of 2026-07-24`, at which last quarter is
2026-Q2, last year 2025, last month June 2026 and the current quarter 2026-Q3. A handful of
queries pin a specific entity present in that build — `AR000000000101`, `SKU000000000169`,
`TER000000000009`, label `Chateau Reserve 3`, producer `Producer 12` (see
`eval/gold_spec.ENTITIES`). Two of those pins (T14, T33) are not portable to every anchor; the
reason is recorded in `eval/test_anchor_portability.py` `KNOWN_NON_PORTABLE`.

Every reference returns a non-empty, non-null result: `build_reference_cache` refuses to grade
at all otherwise, and `eval/test_anchor_portability.py` re-checks it at +3/+6/+9/+12 months.
