# Wine & Spirits NL2SQL

A natural-language-to-SQL system over a synthetic B2B wine and spirits distribution
warehouse — 40 tables, 784 columns — built to study a question that most text-to-SQL
demos avoid: **not whether the query runs, but whether the number it returns is right.**

The schema is deliberately adversarial. It contains 40 documented traps where a
reasonable-looking query returns a plausible, wrong answer without raising an error:
fan-out joins that inflate counts, four competing definitions of "how much did we sell",
snapshot tables that multiply by the number of months in range, aggregate tables whose
population silently differs from the fact tables beneath them. Every one of them fails
quietly. That is what makes text-to-SQL hard in practice, and it is what this system is
evaluated against.

> **How this was built, and how the review process was itself measured:**
> [`docs/HOW_THIS_WAS_BUILT.md`](docs/HOW_THIS_WAS_BUILT.md) — which review methods found
> defects, which did not, and the rules that came out of the failures.
>
> **Exemplar independence is structural and demonstrated.** The SQL exemplars were written by
> a session that never read `eval/reference/` or the gold questions, and `eval/stage6/test_stage6.py`
> asserts disjointness by **executing** every exemplar and comparing results — not text. Two of
> six were caught by that gate on the first run and rewritten **blind**, without the author
> seeing what they had collided with.

## Status

The corpus, the warehouse and the evaluation harness are in place, and the no-retrieval
baseline has been measured.

> ### The headline, on questions that were never tuned
>
> **22 of the 49 questions were edited during baseline tuning, and 90% of the baseline's
> v1→v3 rise (+37 of +41 records) falls on those 22.** The number that carries no such history
> is the held-out one:
>
> **On the 27 questions never edited: C0 — the whole schema in the prompt, no retrieval —
> scores 51.9%, and every retrieval and exemplar configuration scores between 37.0% and 47.4%.**
> **The project's central negative result survives on held-out questions.**
> (`docs/audits/audit-statistics-and-grader-2026-08-25.md` §3.)

**On all 49 answerable questions C0 scores 48.6%** — `gemini-3.5-flash-lite`, five runs, on the
`aarch64`/`ASIMD` build. That figure is not withdrawn; it is the full-set number, and the 27
held-out questions are the subset of it that no tuning touched. Every retrieval component is
measured against the baseline rather than against zero.

**Retrieval is measured and closed.** Four configurations scored 33.1% / 34.7% / not-run /
39.6% against C0's 48.6% — all cheaper, **none better, and none measurably worse either.** At
n=49 this harness cannot resolve a difference smaller than **10–12 questions — 20 to 24
percentage points — at 80% power**, and the largest gap here is 15.5 points. **These
comparisons sit below the resolution of the instrument: that is a limit on what was measured,
not a finding that retrieval is equivalent.** The result is the conditioned one: on the
38 questions where retrieval delivered every table the reference query uses, C4 and C0 both
score **97 of 190 records, 51.1%**, at five times less cost. That is an **exact count
identity, not a demonstration of equivalence** — the paired 95% CI is **[−10.7, +10.7]** — a
**paired** interval on the 190-record base, and **it has no committed producer**
(`docs/parked_items.md` D66) — and **17 of the 38 questions moved, in both directions**,
netting to zero. **What is measured is
that table-level recall buys nothing further on hub-adjacent questions at a resolution of
20–24 points**; whether a smaller real effect exists is not something this design can say. Two things retrieval could still move were
never tested and are not claimed either way: the seven deliberately under-documented tables,
which no configuration has yet reached, and how the corpus is written rather than which tables
it returns.

**The complete-retrieval stratum, per configuration.** Each configuration is scored on **its
own** set of reference-complete questions, so the `n` column is part of the number and not a
footnote to it:

| cfg | complete-stratum | n | comparable with? |
|---|---|---|---|
| C1 | 49.1% | **33** | ✗ — different question set |
| C2 | 47.2% | **36** | ✗ — different question set |
| C4R | 47.6% | **34** | ✗ — different question set |
| C5a | 47.6% | **34** | ✗ — different question set |
| **C4** | **51.1%** | **38** | ✓ with C5b, C5n, C6 |
| **C5b** | **41.6%** | **38** | ✓ with C4, C5n, C6 |
| **C5n** | **46.3%** | **38** | ✓ with C4, C5b, C6 |
| **C6** | **48.9%** | **38** | ✓ with C4, C5b, C5n |
| ⚠ | **ONLY THE FOUR ROWS AT n=38 MAY BE COMPARED WITH EACH OTHER.** C1's 49.1% and C4's 51.1% are computed over **different questions** and their difference means nothing. | | |
| ⚠ | **There is no C0 row** — the audit's table does not contain one, and none is inferred here. | | |

**C4 51.1% against C5b 41.6% is a raw count difference — 97/190 against 79/190 on the identical
38 questions.** It therefore holds under **either** inferential target and does not depend on
the fixed-question/clustered choice described in `STATUS.md`.

**Retrieval's measured benefit here is cost, not accuracy.** The whole schema is **31,755
tokens** per question (real tokeniser); the retrieval budget is **6,500**. C0 cost **$2.707**
against C4's **$0.545** — about a fivefold reduction, for accuracy that this design cannot
distinguish.

**Three of the 49 questions — T04, T40 and B04 — have a committed reference answer whose
correctness is not decidable from the corpus**, because the reference SQL filters on a schema
description that is false against the data (`docs/eval_limitations.md` **24**, **30**, **31**).
The committed answers stand and are unchanged. **This affects every configuration identically —
all of them are graded against the same references — so comparisons between configurations are
unaffected; only the absolute level carries the uncertainty.**

**The score is an upper bound relative to how questions are naturally asked.** **17 of the 38
trap questions name the discriminating word in the question text** (re-counted 2026-08-28 from
`docs/eval_limitations.md` §7's own enumeration — that entry's *title* says 18 and its prose
names 17; the discrepancy is recorded, not silently resolved). A user asks *"how many visits
last month"*, not *"how many visits actually happened last month"*, and the elided-adverb variant
is exactly where the trap bites. **No such variant is in the set.**

**The corpus contains false descriptions, and they were found after the fact, not designed in.**
Two independent sweeps measured them: a claim-first pass found **19 contradictions among 122
hand-extracted schema claims**, and a query-first pass found **11 further false descriptions
among the 114 columns that reference queries actually depend on**
(`docs/eval_limitations.md` **19** and **29**). **The residual is 670 of 784 column descriptions
outside the depended-on population — no reference query depends on any of them, so by
construction they cannot move a published number.** **These defects were discovered by audit and
are booked as discovered; they were not authored deliberately, and this repository does not claim
they were** (`docs/validator_adjudications.md`).

The build qualifier is not decoration: the generator produces different data under different
numpy SIMD dispatch paths, so two scores are comparable only if measured on the same build.
Four of the 49 are also unanswerable from the corpus as supplied, putting the realistic
ceiling at 45. Both conditions are in
[`docs/eval_limitations.md`](docs/eval_limitations.md), entries 8 and 11 — read before
quoting any number from this repository.

How the stages map to the evaluation matrix, and what the baseline predicts about
retrieval before any retrieval code exists: [`docs/build_map.md`](docs/build_map.md).

| Component | State |
|---|---|
| Schema documentation (retrieval corpus) | Complete — 40 tables, 784 columns, 103 **documented join edges** (a different object from `db/README.md`'s 99 declared FK constraints — see `db/README.md`) |
| Trap register (evaluation ground truth) | Complete — 40 entries |
| DDL + synthetic data | Complete — `db/generate.py`, verified by `db/verify.py` |
| Gold question set | Complete — 55 questions (38 TRAP, 3 RETRIEVAL_HARD, 8 BASELINE, 6 DECLINE) |
| Reference queries | Complete — 49, blind-written and diffed question by question |
| Evaluation harness | Complete — `eval/harness.py`, 17 self-checks in `eval/test_harness.py` |
| No-retrieval baseline (C0) | Complete — 48.6%, `eval/stage4/`, cold-reviewed |
| Retrieval (BM25 + vector + RRF + rerank) | Complete — C1 33.1%, C2 34.7%, C3 not run, C4 39.6%, cold-reviewed |
| SQL exemplars (C5) | Complete — measured both arms, 32.7% / 33.9%; none of the eleven moved |
| Streamlit app | Not started |

> **How to read a null or an interval in this file:** the rule governing both — which sentences
> carry a minimum detectable effect, which are excluded and why, and what inferential target each
> interval declares — is published once at `STATUS.md`, §"How to read an interval or a null in
> this repository", and **governs this file too**.

### What a score from this harness means

`PASS` means **the result matches the reference and the query names the required objects.**
It does not mean the query is right for the right reason: the shape assertions are a
name-presence test over the candidate's syntax tree and cannot establish that the number was
derived from the objects it names. What discriminates a right answer from a wrong one is the
result comparison — all 38 documented wrong queries are caught by result, not by shape, and
`db/trap_firing_check.py` checks each gap — but **not all of them against a predicted
magnitude**. **27 of the 38** carry a predicted magnitude band and are checked against it. The
other **11 carry none: T02, T03, T20, T21, T22, T26, T27, T28, T30 and T38** — declared `DIFFER`,
where the check reduces to *"is there any difference"* — **and T08**, which reaches the same
place by a different route: it is declared `FEWER_ROWS` with no magnitude, so its check is
*"are there fewer rows"* and nothing more. **For all eleven, a wrong answer that differs by one
row passes the same as one that differs by a thousand.** See
[`docs/eval_limitations.md`](docs/eval_limitations.md) entry 20.

The pass rate is computed over every answerable question, so an unanswered question counts as
a failure; the decline rate is reported separately and never folded in.

**Three of the 49 questions — T04, T40 and B04 — have a committed reference answer whose
correctness is not decidable from the corpus**, because the reference SQL filters on a schema
description that is false against the data (`docs/eval_limitations.md` **24**, **30**, **31**).
The committed answers stand and are unchanged. **This affects every configuration identically —
all of them are graded against the same references — so comparisons between configurations are
unaffected; only the absolute level carries the uncertainty.** Read
[`docs/eval_limitations.md`](docs/eval_limitations.md) before quoting any number from this
repository.

## The domain

B2B distribution of wine and spirits to two very different kinds of customer.

**On-trade** — restaurants, hotels, bars. The person who chooses the wine is often not
the person who signs the order; sommeliers and beverage directors influence selection
without transacting. Volumes are small, listings are the currency.

**Off-trade** — retail chains, independent shops, wholesalers. Buyers decide, volume is
the currency, and scarce allocations get rationed across accounts.

Two field forces work these accounts on deliberately incompatible cadences. **Account
representatives** carry quarterly quotas with explicit goals and attainment. **Brand
ambassadors** work semesterly plans built around tastings and education, and have no
quota table at all — their denominator is a monthly snapshot of who was in scope. This
asymmetry is structural, not a column value, which makes any question that rolls up
across both forces genuinely unanswerable rather than merely fiddly. Several of the
hardest evaluation questions live there.

Products run producer → portfolio → label → vintage → SKU. Not everything is
vintage-dated, which breaks any query that assumes a year filter is safe.

## Architecture

```
question
  → retrieve candidate tables    (BM25 + dense vectors, fused with RRF at k=60)
  → expand along the FK graph    (pull in join partners lexical search cannot reach)
  → rerank                       (cross-encoder over the candidate set)
  → retrieve columns             (scoped to the selected tables)
  → retrieve SQL exemplars       (worked queries of similar structure)
  → generate → validate → execute → repair once
```

Deterministic by design. There is no planner and no tool-selection loop. For text-to-SQL
the failure mode that matters is a confident wrong answer, and a re-planning loop makes
that harder to test rather than easier. A thin LangGraph layer is planned over the
finished graph — the control flow is a choice, not a gap.

Every managed component is hand-built: the BM25 implementation, the reciprocal rank
fusion, the FK expansion. The point of the project is to be able to explain what each
retrieval stage contributes, with a number attached.

## Evaluation

The evaluation harness is the part of this project that matters most, and it gets built
before the pipeline is any good.

- Questions are executed, not eyeballed. A generated query is scored on what it returns
  when run, never on whether it looks correct.
- Row counts alone are not a pass. Two different readings of a question can return the
  same count for different reasons, so results are asserted on SQL shape as well —
  which tables are joined, whether the aggregation is distinct, which date column
  the period filter uses.
- Harness variance is measured empirically before any improvement is believed. Hosted
  models are not deterministic even at temperature zero, and most run-to-run variation
  comes from a small number of genuinely unstable questions rather than from every
  question being a coin flip.
- Retrieval accuracy and end-to-end accuracy are reported as separate numbers. Conflating
  them is how you end up optimising a proxy that does not track the goal.
- A no-retrieval baseline — the whole schema stuffed into the prompt — is measured first,
  so that every later component has something real to beat.

Ground truth for the hard cases lives in `docs/known_traps.md`: 40 entries, each naming
the object, the query that gets it wrong, and the specific wrong number it produces.

## Documentation quality is deliberately uneven

Real data catalogues are not uniformly documented, and a corpus where every table
retrieves equally well cannot demonstrate that retrieval is doing anything. Seven tables
carry only terse technical descriptions and a small number of columns carry none at all.
Two of them — `producer` and `portfolio` — sit at the top of the product hierarchy and
are effectively invisible to lexical search, reachable only by expanding along foreign
keys from a table that was retrieved. That is a measurable claim, and measuring it is the
point.

## Repository layout

```
docs/
  schema.md              the retrieval corpus — one block per table
  column_inventory.csv   every column, flat, for mechanical checks
  known_traps.md         evaluation ground truth (never indexed)
```

`known_traps.md` is deliberately excluded from the retrieval corpus. Indexing it would
hand the model the answer key and make every evaluation number meaningless. The indexer
whitelists `schema.md` explicitly and never globs the docs directory.

## Design constraints

- **Descriptions describe; the prompt prescribes.** Nothing imperative goes into the
  indexed corpus. Writing "not for X — use Y instead" into a description *raises* that
  document's lexical score for queries about X, and creates a rule with no test telling
  you when it goes stale.
- **Validate against the execution database, not the catalogue.** A column check that
  passes against documentation and fails at runtime is worse than no check.
- **Assert outputs, not that a step ran.** A traversal step that silently expands nothing
  will pass any test that only checks the graph was built.
- **Anything that cannot be justified by a measurement gets deleted.**

## Data

All data is synthetic and generated from the schema definition in this repository. Its
distributions are designed so that every trap is exercisable — uniform test data makes
the hardest questions pass for the wrong reason.

## Running it

```bash
make deps     # install pinned dependencies (requirements.txt)
make build    # build db/wine.duckdb at the reference anchor 2026-07-24
make all      # build, verify, test, then the portability sweep last
```

| target | what it runs |
|---|---|
| `build` | `db/generate.py --as-of 2026-07-24` |
| `verify` | `db/verify.py`, `db/test_schema_matches_docs.py` |
| `test` | `eval/test_harness.py`, `db/trap_firing_check.py` |
| `test-fast` | `verify` + `test`, skipping the rebuild sweep |
| `test-portability` | `eval/test_anchor_portability.py` |
| `all` | everything, in the order below |

**Ordering is not arbitrary.** `build` must come first — every check reads
`db/wine.duckdb`. `test-portability` runs **last** because it rebuilds the database at four
shifted anchors to prove the reference queries follow the anchor rather than a hardcoded
quarter. It restores the reference anchor on the way out, including on failure, but while it
runs the database is not at that anchor, so nothing else may run alongside it.

## Reproducibility

The build is deterministic: one seed, and every date derived from the generation anchor.
`db/README.md` records the reference anchor and the resulting **content fingerprint**, an
order-stable hash of every row. `db/verify.py` recomputes it and CI fails if it moves.

That claim only holds at pinned versions — numpy's random stream and DuckDB's semantics
decide what gets generated — so `requirements.txt` pins duckdb, numpy, pandas and sqlglot
exactly, and Python 3.10 is required. Every harness run record carries those versions plus
the git sha, so two runs can be compared honestly.

## Stack

Python · DuckDB · ChromaDB · rank_bm25 · sentence-transformers · Streamlit · Docker

## License

MIT — see [LICENSE](LICENSE).
