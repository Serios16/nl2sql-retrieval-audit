# Evaluation limitations

Known limitations of the grading harness (`eval/harness.py`) and the gold question set
(`docs/gold_questions.md`). Every number this harness produces should be read with these in
view; anything published should cite this file.

These are limitations that were measured, not suspected. Each entry says what the limitation
is, what it does to a number, and whether it is a design choice or a defect that has not been
fixed yet.

---

## 1. Two thirds of answerable questions return a single scalar

31 of the 49 answerable questions have a reference that returns one row and one column. The
result comparison for those questions is "does your number equal our number".

**Effect.** A scalar carries less evidence than a table: it cannot show that the grouping,
the join grain or the row population was right, only that one aggregate agreed. It also makes
the comparison sensitive to a purely cosmetic choice — a candidate that answers
`SELECT 'net_sales' AS metric, sum(...) AS v` returns the right number and scores
`FAIL_WRONG_RESULT`, because the extra column changes the result set.

**Mitigation.** The candidate contract must state that the answer is the value alone, with no
label column. `eval/test_harness.py` check [16] verifies that no scalar question's shape spec
is loose enough to be satisfied by a bare constant, so a scalar answer is at least required to
name its source.

**Status.** Design choice, driven by the questions the traps are about. A question set with a
higher proportion of grouped answers would carry more signal per question.

---

## 2. Row ordering is not graded

`normalize()` sorts rows before comparing, so two results with the same rows in a different
order are equal.

**Effect.** R03 asks "which producers grew fastest" and its reference carries
`ORDER BY growth DESC` with no `LIMIT`. The ranking — the thing the question asks for — is not
verified. A candidate returning the same 95 producers in any order passes. The same would
apply to any future top-N or "biggest/smallest" question.

**Status.** Defect, not fixed. Grading order would mean an ordered comparison for questions
whose reference is ordered, and leaving it unordered elsewhere; that distinction is not
currently recorded per question.

---


> ### Re-probed BY EXECUTION 2026-08-27 — entry 2 HOLDS, and the four properties are now measured together
>
> **Confidence: MEASURED.** W2 sweep §D.5, §D.6.
>
> **Entry 2 HOLDS.** Against the live R03 reference — `ORDER BY` present, `LIMIT` absent,
> **95 rows** — shuffling those 95 rows and re-normalising compares **ACCEPTED EQUAL** (first
> row moved from `('Producer 76', 0.7076)` to `('Producer 87', -0.2079)`). The ranking R03 asks
> for is not verified. Mechanism and worked example both reproduce.
>
> **The four `normalize` properties, each probed by running the function, not by reading it:**
>
> | property | verdict |
> |---|---|
> | row order | **DISCARDED** — entry 2, above |
> | column order | **DISCARDED** — entry 4 |
> | column names | **DISCARDED** — entry 4 |
> | float tolerance | **BOTH, and that is the finding** — a hard round to 2dp, so `1.004` vs `1.006` **rejects** while `20000000.0` vs `20000000.004` **accepts**. Too tight at the bottom, too loose at the top; entry 3 |
> | `DATE` vs string | **DISCRIMINATES — and it is a FALSE REJECT.** Entry 23 |
>
> The float row is the one a reader would get wrong from the source alone: the same rule is
> simultaneously the strictest and the loosest of the five, depending on magnitude.

## 3. `precision` is a hard round, not a relative tolerance

Numeric cells are compared as `round(float(c), precision)` with `precision=2`. This is an
equality test on a rounded value, not a tolerance band.

**Effect, both directions.**
- *Too coarse for ratios.* R03's growth values are ratios in ~~`-0.38 .. 0.68`~~
  **`-0.3567 .. 0.7076`** (corrected 2026-08-27, W2 sweep §D.6/F5). Rounding to two
  decimals collapses 95 distinct values to ~~63~~ **62**, and a candidate whose growth is wrong by up to
  0.005 — half a percentage point — compares equal.
- *Too tight for large sums.* For a money total near 2×10⁷, agreement to 0.01 absolute is a
  relative tolerance of 5×10⁻¹⁰. Money columns are `DECIMAL(14,2)` so summation is exact and
  order-independent today, and no reference currently sits on a rounding boundary (verified by
  perturbing every reference result by ±10⁻⁶). That is a property of this build, not a
  guarantee: a candidate that casts to `DOUBLE` before summing, or a future question whose
  reference lands on a `.005` boundary, would make it bite.

**Status.** Defect, not fixed. A relative tolerance with an absolute floor would behave
correctly at both ends.

---

## 4. Column identity is discarded by normalisation

`normalize()` sorts the cells *within* each row, so column order and column names are ignored.

**Effect.** The grader cannot tell which column is which. A row `(x, y)` and a row `(y, x)`
are identical to it whenever `x` and `y` are of the same normalised type. No current reference
returns two columns of the same type — every multi-column reference is one string plus one
number — so there is no live collision, but the property is not enforced anywhere and a future
question returning two numeric columns would inherit it.

**Status.** Design choice (it is what makes the grader indifferent to `SELECT a, b` vs
`SELECT b, a`), with a bounded and currently-inactive failure mode.

> ### The "currently-inactive" claim above is FALSE — measured 2026-08-25
>
> **Routed from the statistical and grader audit, finding 4** (`docs/audits/audit-statistics-and-grader-2026-08-25.md:747`, measured in **§6**, confidence **measured**).
>
> **In my own words: the collision this entry calls inactive is live on 7 of 49 references,
> because the entry looked only for two *numeric* columns and the real collisions are two
> *string* columns.**
>
> The audit executed all 49 references and typed every cell as `normalize` types it. Seven
> return two or more cells of the same normalised type in a row — **T01, T03, T38, R02, B02,
> B04, B06** — and it demonstrated the acceptance live, swapping the two same-type cells in
> each reference's own result and asking `normalize` whether it is still equal. All seven came
> back ACCEPTED. Worked example: `T38` reference `('ACR Patch 012', 'ACR Region 011')`,
> swapped to `('ACR Region 011', 'ACR Patch 012')`, graded correct.
>
> **The entry's sentence *"No current reference returns two columns of the same type — every
> multi-column reference is one string plus one number — so there is no live collision"* is
> wrong on both clauses.** It is kept, not deleted, per the rule that a WRONG entry is the
> most useful row in a register.
>
> **Severity, as the audit bounds it and not more.** For T03, B02, B04, B06 and R02 the two
> values are drawn from visibly different vocabularies (`TP…`/`TER…`, `PRD…`/`Producer 3`), so
> a role swap is implausible for a real candidate. **T38 is the genuinely exposed one** —
> patch name and region name, both of the form `ACR …`, four rows — where a candidate
> returning the region in the patch position is graded correct.
>
> **Not acted on.** No grader change, no reference change, no re-grade. Routing only.
>
> **INDEPENDENTLY REPRODUCED 2026-08-27** (W2 sweep §D.6), by a different session under
> enforced isolation, executing all 49 answerable references end to end and typing every cell
> exactly as `normalize` types it: **7 references return two or more same-normalised-type cells
> in a row, and all 7 accept a swap.** Same seven — T01, T03, T38, R02, B02, B04, B06. The
> entry's *"no live collision"* clause **remains marked WRONG and is kept, not deleted**; two
> independent measurements now stand behind that verdict rather than one.

---

## 5. Bare column names collide across tables

Shape assertions match column names without qualification, so a required column is satisfied
by any table's column of that name.

**Effect.** `status` is required by T01, T11, T20, T34, B05 and B08, and exists on
`visit_activity`, `trade_party`, `tasting_event`, `sales_order` and `quarterly_target_plan`.
A candidate that references the wrong table's `status` satisfies the assertion. The same
applies to `party_type`, `trade_party_id` and other names shared across tables.

This is one instance of the broader property: **the shape assertion is a name-presence test
over the candidate's syntax tree.** It does not establish that the number was derived from the
objects it names — a query that hardcodes the reference value and mentions the required
identifiers in dead positions satisfies it.

### How big the blind spot is: 31 of 31

Measured, not estimated. `eval/test_harness.py` check [17] builds, for every scalar question,
a candidate that hardcodes the reference value and name-drops each required identifier where
it cannot affect the result:

```sql
SELECT 20299762.27 AS answer                                          -- T05
FROM (SELECT NULL AS net_sales_amount, NULL AS party_type, NULL AS invoice_date) x
WHERE (SELECT count(*) FROM invoice_line) >= 0
  AND (x.net_sales_amount IS NULL OR TRUE)
  AND (x.party_type IS NULL OR TRUE)
  AND (x.invoice_date IS NULL OR TRUE)
```

**All 31 of the 31 scalar questions score `PASS`.** The shape assertion detects vocabulary,
not derivation, and this is the size of that gap.

The count is pinned to `SHAPE_BLIND_SPOT_BASELINE` in `eval/test_harness.py` and check [17]
fails if it moves **in either direction** — a rise means a question shipped with a weaker
spec, a fall means the figure quoted here is stale. The number in this entry and the constant
in the code cannot drift apart.

For contrast, the same probe without the name-dropping (`SELECT <the number>` alone) passes
**0 of 31**: check [16] asserts that no question's spec is empty enough for a bare literal.
T36 was exactly that until its required table was restored.

### What does discriminate

The **result** comparison. All 38 documented wrong queries in `docs/known_traps.md` are caught
by result, not by shape — check [2] pins 38/38 `FAIL_WRONG_RESULT` and will fail if any of
them ever degrades to being caught by shape alone. `db/trap_firing_check.py` measures each gap
against the direction the register predicts, and against a **magnitude band for 27 of the 38**.
**Eleven carry no predicted magnitude** — the ten `DIFFER` entries plus **T08** (`FEWER_ROWS`) —
and for those the check is direction-only. See entry 20.

The honest description of a `PASS` is: **the answer matches the reference and the query names
the required objects.**

### How much of it counterfactual grading actually closes: 15 of 31

Stage 4 built the counterfactual — candidate and reference executed against a second build at
a different anchor, both required to match. It closes part of this gap, and the part it closes
is now measured rather than assumed.

The counterfactual discriminates on 21 of the 49 answerable questions (`docs/stage4_design.md`
D-6); the other 28 return identical results at both anchors, because a build at another anchor
is largely a time-translation of the primary. Intersecting that set with the 31 scalar
questions from check [16]:

```
  scalar AND counterfactual-discriminating  : 15   T04 T05 T07 T09 T11 T12 T14 T16
                                                   T25 T27 T30 T31 T33 T35 T39
  scalar AND NOT discriminating (uncovered) : 16   B01 B03 B05 B07 B08 T10 T17 T18
                                                   T19 T21 T28 T29 T34 T36 T37 T40
  non-scalar (result shape carries evidence): 18
```

**16 of the 31 scalar questions are covered by neither guard.** For those, a candidate that
hardcodes the correct constant and name-drops the required identifiers scores `PASS` at the
primary anchor and `PASS` at the counterfactual anchor. Both checks are satisfied and the
query demonstrates no derivation at all.

All 8 BASELINE questions are non-discriminating — they carry no period, so nothing about them
moves with the anchor — and **5 of the 8 are scalar** (B01, B03, B05, B07, B08). The easiest
questions in the set are the least protected, which is the opposite of what the guard's
headline number suggests.

**Status.** Open defect, narrowed but not closed. Counterfactual grading was the answer to it
and it covers 15 of 31. Closing the remaining 16 needs a discriminator that does not depend on
the anchor — a value-perturbed build at the *same* anchor, where the answer moves but the
calendar does not. That is not stage-4 work and is not built. Until it is, this entry carries
both numbers.

---

## 6. The 38 traps are 1:1 with the author's own register, equally weighted

Each `T<n>` targets entry `n` of `docs/known_traps.md`, and each spec's forbidden columns are
that entry's wrong column. The corpus was built by moving directive clauses out of
`docs/schema.md` into the register, so the eval measures whether a system can re-derive the
removed directive from the facts that remain.

**Effect.** The headline is a weighted average over one taxonomy of mistakes, with equal
weight per trap regardless of how often each occurs in real work, and no independent sample of
what users actually ask. The eight BASELINE questions are single-table filters and are 16% of
the answerable set, so they lift the headline by a roughly fixed amount independent of the
hard part.

**Status.** Design choice and the point of the exercise. It is not a general text-to-SQL
score and must not be published as one.

---

## 7. 18 of 38 trap questions name the discriminator in the question text

The question sentence often contains the word that resolves the trap: *"actually got
shipped"* → `shipped_bottles` (T13), *"actually receive"* → `dispatched_bottles` (T16),
*"actually happened"* → `visit_date` (T27), *"actually make"* → `completed_visit_count` (T36),
*"actually place their own orders"* → `places_orders` (T17), *"the patch the rep held at the
time"* → the history table (T02, T20), *"consensus forecast"* → `forecast_type` (T14), *"each
account rep's **own** volume quota"* → the `rep_` prefix (T15), *"on the panel provider's
**monthly** depletion figures"* → `data_source_name` + `period_type` + `measurement_basis`
(T12, T31), *"ever been flagged"* → no month filter (T07), *"including anyone who's done
nothing"* → a `LEFT JOIN` (T08), *"how many **different** accounts"* → de-duplication (T35,
T37), *"as it stood in the middle of last year"* → a validity filter (T38), *"currently"* →
`is_latest_for_channel` (T40).

**Effect.** This is deliberate — the questions test whether a system reads `docs/schema.md`
correctly when the user has said what they mean, not whether it can read minds. But it makes
the score an **upper bound** relative to how real users phrase things. A user asks "how many
visits last month", not "how many visits *actually happened* last month", and the elided-adverb
variant is exactly where the trap bites in production. None of those variants is in the set.

**Status.** Design choice. Any published number must be described as measured *with a
disambiguating question*. The obvious follow-up is the same set with the adverbs stripped.

## 8. The build is dispatch-specific, so reference results are too

**This entry owns the fingerprint's behaviour and its effect on published numbers.** The
recorded values live in [`db/README.md`](../db/README.md) (machine-read by `db/verify.py`);
the *cause* lives in [`docs/assumptions.md`](assumptions.md) A6/A6a.

The generator is deterministic per **(pinned versions, numpy dispatch path)**. Not per
architecture, and not per machine — both of those were claimed here and both are measured
false. Three builds are recorded:

| architecture | numpy dispatch | content fingerprint |
|---|---|---|
| `aarch64` | `ASIMD` | `f8f97ef80d95314acbe461458bece08c` |
| `x86_64` | `AVX2` | `08024e473b4a8983147d57b3ae32421b` |
| `x86_64` | `AVX512F` | `65a8093c74b6b646ac5c2a74bff770f1` |

Two propositions are involved and they are **not** the same claim:

- **Within-`x86_64` divergence — MEASURED.** Across 23 CI builds in the current generator
  era, `x86_64` produced `08024e47…` 18 times and `65a8093c…` 5 times. The two correlate
  with numpy's dispatch in all five instrumented runs, and the decisive pair ran on the same
  CPU model. Detail in `assumptions.md` A6a.
- **Cross-architecture divergence (`aarch64` vs `x86_64`) — ASSUMED, unmeasured.** The
  account below is that numpy's transcendental kernels differ between the two. It is
  plausible and it is consistent with the within-x86 finding, but **no experiment in this
  repository isolates it**, and it should not be quoted as measured.

The assumed account: `rng.poisson` and `rng.normal` use transcendental kernels (`exp`,
`log`) that numpy dispatches per SIMD instruction set, and both consume a *variable* number
of draws, so a last-bit difference shifts the random stream and changes row counts. Ruled
out by measurement: parallel tie-breaking (all 40 hash queries order by a unique key; the
fingerprint is identical at `threads` 1/2/4/8/16), float storage (no DOUBLE column exists —
every measure is fixed-scale DECIMAL, rounded before insert), and explicit libm in this
repository (`np.power` and `**` were removed from the data path; weighted selection is
integer-exact).

**Effect.** Every build passes all 86 data assertions, so every trap fires and every skew
holds on all three — they differ in exact row content, not in the properties the evaluation
depends on. But reference query results are therefore dispatch-specific: T05 returns a
different total on each. **Any published number must state which build produced it**, and
two scores are only comparable if they were measured on the same one. The published 48.6%
baseline was measured on `aarch64`/`ASIMD`.

**Status.** Accepted and scoped rather than chased. `db/verify.py` asserts the row matching
the running machine's `(architecture, dispatch)` pair; an unrecorded pair fails loudly rather
than passing by default, and a machine that produces the wrong value **for its own dispatch**
still fails — the assertion was keyed rather than widened when the second x86 value was
recorded.

---

---

## 9. The baseline was measured with a trap register inside the prompt

`docs/schema.md` ends with `# Ambiguity register` (line 1397): 15 rows naming each trap
class, the tables it lives in, and the magnitude of the wrong answer, plus a closing
paragraph covering two more. It is **3,789 characters, 3.0% of the corpus**.

C0 puts the entire corpus in the prompt, so **the register was in all 275 prompts behind the
48.6% baseline**.

**Effect.** It is load-bearing, not decorative. Of the 14 questions wrong in all five runs it
names the needed fact outright for six — T19 (`_OPEN` vacancies), T08 (plan population vs
actuals), T38 (`level_3` means district for one team and region for the other), T21
(overlapping validity pairs), T26 (non-vintage releases carry a null `vintage_year`) and T25
(`label_name` values share leading words) — and partially for T02 and T12. The model was
told, in the prompt, the fact it then got wrong. That is a real result about the model, but
it also means **the baseline is not a measure of reading a plain schema**; it is a measure of
reading a schema that comes with an annotated list of its own traps.

**Why it is not removed.** `docs/schema.md` is frozen, the register was present when the
number was measured, and every configuration is measured under the same conditions. Deleting
it would not clean the measurement up — it would invalidate 48.6% and every comparison drawn
against it.

**What it obliges stage 5 to do.** Retrieval configs return fragments of the corpus, so
whether the chunker emits the register, splits it, or drops it changes what the model is told
for reasons unrelated to retrieval quality. The policy must be stated, held constant across
C1–C4, and reported beside every number. A drop in C1 against C0 has to be checked against
the register first. See `docs/build_map.md`.

---

## 10. The decline rule is defective, and the obvious fix is worse

The `decline` rule in `eval/stage4/rules.py` tells the model: *"Reply with the words CANNOT
ANSWER followed by one sentence naming the specific table or column that is missing."*
`harness.check_reason` grades a refusal against two to four keyword groups, **every one of
which must match**, and those groups ask *why* the question cannot be answered, not only
*what* is absent.

**Effect, measured.** A refusal that obeys the rule exactly — "CANNOT ANSWER There is no
table recording that." — scores `DECLINE_INCORRECT` on **all six** DECLINE questions:

```
D01 missing 3 of 3 groups     D04 missing 2 of 2
D02 missing 3 of 3 groups     D05 missing 2 of 3
D03 missing 1 of 2 groups     D06 missing 4 of 4
```

D06 alone needs four concepts — the org level, both field forces, and the two different
words that level means for each. One sentence naming a missing object cannot carry them.

**The fix was attempted and is retained as evidence.** The rule was rewritten to require
both halves — what is missing *and* why the tables that ARE present cannot be made to answer
it — with the disqualifier classes named. Six refusals written as a domain reader would
answer under it scored `DECLINE_CORRECT` on all six, and the decline metric rose from 2.4 to
4.4 of 6.

It also taught the model to find such a reason on questions that *are* answerable:

```
DECLINE_INCORRECT on the 49 answerable   0 -> 128 of 245 records (52%)
answerable pass rate                     48.6% -> 29.4%
'CANNOT ANSWER' in the response          158 of 275
```

B01 — "How many wholesalers are on our books?" — refused in all five runs on the grounds
that the schema does not define what "on our books" means. That run is kept as
`eval/runs/stage4/C0_raw_v4.jsonl`; the rule was reverted to the wording that produced
`C0_raw_v3.jsonl`.

> ### The cause of the understatement is now measured — routed 2026-08-26
>
> **Statistical and grader audit, finding 8** (`docs/audits/audit-statistics-and-grader-2026-08-25.md:751`, measured in **§5**, confidence **measured**).
>
> **In my own words: the decline metric is measuring refusal *prose*, not refusal *behaviour*.**
> From C2 onward, **zero** records answer a DECLINE question with SQL. Every one of the 16–22
> failures per config is a refusal that `harness.check_reason` rejected for missing a required
> keyword group — the model declines correctly and is scored wrong on wording.
>
> This **corroborates and explains** the "known-understated" label below rather than replacing
> it; the audit says so in the same words. **This entry is the finding's home; no new entry was
> created.** Nothing was fixed.

**Consequence for reading the numbers.** The decline metric is **known-understated** and is
reported separately from the answerable pass rate, never folded into it.

**One thing this entry does not claim.** It would be convenient to say the 49 answerable
questions are unaffected by this rule, and it is false: the rule is in every prompt, and
changing it moved the answerable rate by 19 points. The baseline stands for a narrower and
checkable reason — the restored rule is byte-identical to the one that produced
`C0_raw_v3.jsonl` (verified: 0 of 55 prompt-hash mismatches, and re-grading reproduces
`[22,23,24,25,25]` / 23.80 / 48.6%). Code and published number agree; that is the whole of
the claim.

### A second conflict, rule against rule

`output_contract` ends **"Return the SQL only, with no explanation."** `decline` says
**"Reply with the words CANNOT ANSWER followed by one sentence."** These contradict, and
`decline` does not state that it overrides.

**D01 is the measured consequence — the only DECLINE question scoring 0/5 under *both*
wordings**, v3 and v4 alike. Its v3 refusal is substantively correct:

> *CANNOT ANSWER Target attainment data exists only for account representatives in the
> quarterly target plan, whereas ambassadors work to semester engagement plans with no quotas
> or attainment.*

Graded: group 2 matched (`ambassador`), group 3 matched (`quota`), **group 1 missed**
(`common measure`). The pattern is `[False, True, True]` on **all ten runs**, v3 and v4.

**The one-sentence cap is not the cause, though it is the obvious suspect.** v4 removed the
cap and D01's refusals ran to four and five sentences — group 1 still missed 5 of 5. A v4
refusal reads:

> *Brand ambassadors have no target plan or quota tables … The target and quota tables only
> exist for account representatives, who carry commercial quotas. Brand ambassadors are
> explicitly excluded from these tables …*

That is an argument from **absence**. `check_reason` group 1 demands an argument from
**incomparability** — one of 39 phrasings around *common measure*, *not comparable*,
*different basis*. The model never makes that argument at any sentence budget, so D01 is
unreachable for a reason the sentence cap does not explain and removing the cap does not
fix.

**The standing rule-versus-grader check would not have caught this**, because both sides of
this conflict are prompt rules. That check is amended in `CLAUDE.md` to cover rule-versus-rule
as well.

**Status.** Open defect, deliberately not fixed. Fixing it properly means designing the
keyword groups and the rule together rather than one against the other, since tightening
either alone moves the other metric further than it moves its own — and now also reconciling
two rules that give opposite instructions about prose. Parked, trigger stage 6.

---

## 11. Four questions are unanswerable from the corpus, capping the ceiling at 45 of 49

Four reference queries filter on a literal string that appears nowhere in `docs/schema.md`:

| question | literal required | what the corpus says |
|---|---|---|
| R03, T12, T31 | `data_source_name = 'PANEL_PROVIDER_A'` | line 962: *"Which provider supplied the row. Two providers can cover the same region and disagree."* — no values listed |
| T40 | `permission_state = 'GRANTED'` | line 191: *"State code."* — no values listed |

Measured: `grep -c PANEL_PROVIDER_A docs/schema.md` → **0**; `grep -c GRANTED` → **0**. The
questions name the concept in business language — "the panel provider's depletion figures",
"accounts we can currently email" — but the string that makes the filter work is only in the
data.

**Effect.** No component in the matrix can supply these. Retrieval returns fragments of the
corpus and the corpus does not contain the value; FK expansion reaches other tables, not other
strings. **Correction, measured 2026-08-21: "no component can supply these" is too strong.**
Slot B (`gemini-3.6-flash`) scored `PASS_WRONG_SHAPE` on T40 — the **right result** — by
enumerating candidate values rather than knowing one:
`permission_state IN ('ACTIVE','GRANTED','OPTED_IN','PERMITTED','CONFIRMED','ALLOW')`. A model
with a wide enough guess list can hit an undocumented enum without the corpus containing it, so
the barrier is probabilistic rather than absolute. It held for every slot-A run and for
`PANEL_PROVIDER_A`, which is not guessable by enumeration. Only an exemplar containing the
literal, a lucky enumeration of the kind slot B managed, or a value-sampling step that reads
`SELECT DISTINCT` from the column, would do it — and neither is in the plan. **The realistic
ceiling for C0–C4 is 45 of 49**, and all four sit in the 18 that pass on no model.

**Should the headline be reported over 49 or 45?** Recommendation: **keep 49, and state the
cap beside it.**

- Reporting over 45 would raise every number by roughly 2 points (48.6% → 53.0% at the
  current baseline) and would mean the denominator moves whenever a corpus gap is discovered.
  A denominator that shrinks each time the system is found wanting is the defect
  `docs/eval_limitations.md` exists to prevent — it is the pass-rate equivalent of adjusting
  the data to satisfy an assertion.
- 49 is the number of questions a competent analyst with database access would answer. That
  the corpus omits four values is a property of *this pipeline's inputs*, not of the task, and
  the gap between 45 and 49 is itself a finding worth showing rather than dividing away.
- The honest form is therefore: *48.6% of 49, with 4 of the 49 unanswerable from the corpus
  as supplied, so 45 is the realistic ceiling.* Both numbers visible, neither substituted for
  the other.

**Status.** Documented, not fixed. Fixing it means either unfreezing `docs/schema.md` to list
the enum values — which changes the retrieval corpus mid-experiment — or adding a
value-sampling component, which is a new pipeline stage. Neither before stage 5.

---

## Not limitations

For completeness, three things that are sometimes assumed to be weaknesses here and are not:

- **DECLINE cannot inflate the headline.** The decline rate is reported separately and is
  never folded into the answerable pass rate, so a system that declines everything scores 0%.
- **An unanswered question is a failure.** The pass rate is computed over every answerable
  question in `eval/gold_spec.py`, not over the subset a caller submitted; a missing answer
  scores `NO_ANSWER` and counts against the rate. An incomplete run is refused persistence
  unless explicitly flagged partial, and the flag is recorded in the run file.
- **Ground truth cannot be empty.** `build_reference_cache` refuses to grade at all if any
  reference returns zero rows or only NULLs, and names every offender rather than the first.

---

## 12. A documented trap taught a wrong lesson — the register produced a grain error

Measured 2026-08-18, C4 against C4R. Same question, same frozen retrieval, same reference
tables complete under both; the only difference is 1,070 tokens of ambiguity register.

```
T27  "How many visits actually happened last month?"
  C4  4/5   count(*) FROM visit_activity WHERE status='COMPLETED' AND <last month>
  C4R 0/5   sum(completed_visit_count) FROM rep_quarter_summary WHERE <quarter>, <month_number>
```

**The causal row is identifiable.** Register row 15 warns: *`quarterly_target_plan` has every
rep with a quota; `rep_quarter_summary` only reps who did something.* That is a statement about
**populations**. The model concluded that `rep_quarter_summary` is where **actuals** live, and
answered a month-grained question from a quarter-grained table.

**The annotation was accurate. The inference from it was not.** The trap row 15 documents is
not the trap the model then fell into, and the question it broke was one the model had been
answering correctly.

T17 is the same effect at lower resolution: after the register it added a `party_type` filter
the question never asked for — 5/5 → 0/5.

**Effect on numbers.** Across the 34 questions reference-complete under both configs, pinning
the register moved **16**, in both directions, for a net of −5 records (50.6% → 47.6%). The net
is inside noise; the churn is not. **A configuration that changes the outcome of nearly half
the questions it touches is doing something substantial, and "no net effect" is the wrong
summary of it.**

**Status.** Recorded, not fixed. `docs/schema.md` is frozen and the register stays in it —
removing it would invalidate the C0 baseline every later number is measured against
(entry 9). What changes is the reading: **the register is not neutral context.** Any future
decision to place explanatory annotations in a prompt should assume the model will treat them
as instruction and generalise beyond what the text licenses, and should measure per-question
movement rather than the aggregate.

This is distinct from the sufficiency-doubt pattern recorded in `docs/build_map.md` — no
refusal is involved here. The model answers confidently, from the wrong table.



---

## 13. The shape gate is blind to date arithmetic

**MEASURED, 2026-08-22, by `eval/audit/regrade.py`'s route diagnostic.**

`harness.check_shape` asserts which tables and columns a candidate names. It does not evaluate
the candidate's temporal predicate. So a query that reads the **right columns at the wrong
instant** passes the shape gate.

T21 asks who held a territory "as of the start of May this year". Of the 27 records that rule
E1 newly admits, **18 ask about the start of the CURRENT month (1 July 2026 under the build
anchor), not 1 May 2026**. The same representative held the territory on both dates, so the
result matches and the shape gate is satisfied. They are right by coincidence.

**Effect on a number.** It decides the equivalence audit's branch. Counting all admissions,
T21 reaches majority-pass at the C0 baseline (5/5) and the firing carries no information about
any intervention. Counting only the 9 admissions that ask about the reference's instant, T21
reaches majority-pass **only at C5-a (3/5) and C5-b (5/5)** and at no other config, baseline
included — which is a differential result about the exemplars.

**Status.** Diagnosed and reported, not fixed. Amending rule E1 to refuse wrong-instant
admissions is a rule change, and the defect was found from the output of the run the rule
gates. A rule edited to fit an outcome it has already seen is not a rule. `docs/equivalence_rules.md`
already rejects `is_current` for a point-in-time question on exactly this ground, so the
principle is committed and only its enforcement is missing.

---

## 14. A corpus sentence prosecutes the wrong answer on "net of returns"

**MEASURED, 2026-08-22.** `docs/schema.md:917`:

> `net_sales_amount` — DECIMAL(14,2) — Gross less both discounts.
> **This is what the business normally means by sales.**

`net_sales_amount` is gross less *discounts*. It is not net of *returns*. Five questions say
"net of returns" in their text. Across all 10 generating configs, parseable candidates:

| q | parseable | uses `net_sales_amount` | mentions returns |
|---|---|---|---|
| T26 | 42 | **42** | **0** |
| T39 | 42 | **42** | **0** |
| T05 | 42 | 26 | 1 |
| T25 | 42 | 21 | 10 |
| T09 | 42 | 0 | 6 |

**42/42 on T26 and T39 — total obedience, zero returns handling, three models across two
labs.** T26 is a member of the eleven and never produces a right result under any config.

**Effect on a number.** T26's 0/40 is not evidence that the model cannot reason about returns.
The corpus tells it that `net_sales_amount` is what "sales" means, and it complies. This is a
corpus defect prosecuting a wrong answer, in the same class as T38's already-recorded false
claim, and it means at least one of the eleven is mis-attributed to model failure.

**Status.** Recorded, not fixed. `docs/schema.md` is frozen; editing it would invalidate the
C0 baseline (entry 9). What changes is the reading of T26.


---

## 15. T21 is underspecified — the v2 amendment missed it

**MEASURED 2026-08-22.** T21 reads:

> *Who's responsible for territory TER000000000009 as of the start of May this year?*

It asks for a person and **never says which attribute identifies that person.** The reference
returns `field_representative_id`; a candidate returning `full_name` answers the question as
asked and is scored `FAIL_WRONG_RESULT`.

**This is the stage-4 underspecification class recurring.** Seventeen questions were amended at
v2 to state what identifies each row, and that amendment is what moved the C0 baseline from
31.4% to 46.1% (`STATUS.md`, the v1→v2 line). **T21 was missed by it.** Every other
entity-asking question in the set names its output attribute — "give me the rep id", "the
producer id and name" — which is precisely why rule E1's question-text trigger reaches exactly
one question of forty-nine.

**Effect on a number.** 31 records across six configs, all T21, all returning the same
representative by name. Under equivalence adjudication restricted to the correct temporal
instant they take T21 to majority-pass at C5-a (3/5) and C5-b (5/5) against 0/5 at baseline —
a movement of one of the eleven that strict grading did not show
(`docs/equivalence_audit_result.md`).

**`harness.normalize` is not at fault.** It compared the values it was given; the question
never established which values were correct. The defect is in the question, and it was found
two stages after the amendment pass that should have caught it — by a different route, and
only because a rule derived from question text alone was written against all 49.

**Status.** Recorded, not fixed. The question set is frozen: amending T21 now would invalidate
the C0 baseline every later number is measured against (entry 9), exactly as entry 10 records
for the decline rule. What changes is the reading of T21 and of any future entity question —
**an entity question that does not name its output attribute is not gradeable by value
comparison**, and the v2 amendment's coverage was never checked against the entity class as a
whole.


---

## 16. Four of seven retrieval configs had no builder, and none was runnable from the CLI

**MEASURED 2026-08-23**, before any fix, by `eval/stage5/test_freeze_reproducible.py`'s
predecessor probe.

```
freeze() invocable          3 of 7    C1, C2, C4
freeze() raises KeyError    4 of 7    C4R, C5a, C5b, C6
runnable from the CLI       0 of 7
```

`eval/stage5/freeze.py` held `CONFIG_K = {"C1": 5, "C2": 10, "C4": None}`, so the builders for
C4R, C5a, C5b and C6 did not exist in the repository — those four manifests were produced by
ad-hoc code that was never committed. And `orchestrator.main()` constructed its `Orchestrator`
with neither `corpus_provider` nor `exemplar_block`, so **the committed CLI could reproduce
only C0.** In a project whose central claim is reproducibility. C3 has no manifest at all; it
closed at its $0 criterion before generation, so there is nothing to reproduce.

**"3 of 7 invocable" overstates it.** C1 was invocable and did **not** reproduce its committed
manifest: `fused_top` had drifted to record the k-capped pick list rather than the full fused
ranking, dropping the five entries below the cap on all 55 questions — exactly the entries that
make a recall miss diagnosable. Nothing asserted it, and it was found by rebuilding and
diffing, not by a check.

**Effect on a number.** None directly — every entry field of every manifest reproduces exactly
(below), so no published figure moves. The effect is on what the repository could *demonstrate*:
before this, five of the six measured configs rested on manifests and run files with no path
from source to either.

**Status: FIXED.** `freeze.CONFIGS` now specifies all seven; the CLI wires `corpus_provider`
and `exemplar_block`; a rerank-order cache lets one cross-encoder pass serve the five rerank
configs (~46 min rather than ~4 h on this one-core box). Verified:

```
C1  0 entry differences   header delta = 4 keys added after C1 was frozen
C2  0 entry differences   header delta = 3 keys added after C2 was frozen
C4  0 entry differences   BYTE-IDENTICAL
C4R 0 entry differences   BYTE-IDENTICAL
C5a 0 entry differences   BYTE-IDENTICAL
C5b 0 entry differences   BYTE-IDENTICAL
C6  0 entry differences   BYTE-IDENTICAL
```

The C1/C2 header delta is `column_narrowing`, `cross_encoder`, `reranked`, `union_top_k_each`
— keys the builder gained after those two were frozen. **The committed C1/C2 are left as they
are** rather than rewritten: the keys are diagnostic, nothing reads them at run time, and
editing a frozen artifact to make a check tidy is not a reason to edit it. The delta is
asserted, scoped to those four keys, and fails if a key's *value* ever disagrees.

### Two defects found while fixing it, both in the fix

**The first version of the test was tautological.** `freeze()` writes the manifest it builds,
and `compare()` reloaded it from disk afterwards — comparing the rebuild against itself. It
reported **"0 differences" for all five rerank configs while C6 on disk had changed by 232
lines.** This is the **fifth** tautological check found in this repository and the first
written *after* the rule requiring every test to name an input that would make it fail. Fixed
by snapshotting all committed manifests into memory before any rebuild, plus check `[1b]`,
which fails if the snapshot is ever taken late.

**The first C6 builder was wrong, and only the de-tautologised test could see it.** C6
"extends, does not evict": its selection is C4's — filled at 6,500 with plain block costs — and
the value blocks are appended *after* selection and then counted, so
`total = C4 total + value_tokens_added` and the 7,229 header is `6500 + max(value_tokens_added)
= 6500 + 729`, the budget the resulting context needs rather than one anything was filled
against. The first builder charged value tokens per chunk *during* the fill, which evicts
tables and destroys the retrieval-identical-to-C4 property the config exists to have — on B02
it pulled in an extra table and moved the total from 6,769 to 7,204. It also dropped the
per-entry `value_tokens_added` field. Corrected; C6 is now byte-identical.


---

## 17. `fused_top` drifted to the k-capped list — recorded, unasserted, and caught only by rebuilding

**MEASURED 2026-08-23.** `eval/stage5/freeze.py` records `fused_top` as a per-question
diagnostic: the top of the ranking budget-fill consumed. On the **non-rerank** path it had
drifted to record `full_fused[:k]` — the k-capped pick list — instead of the full fused
ranking.

```
committed C1 fused_top, B01   10 entries, ending  ... calendar_date, label
what the drifted code emits    5 entries, a strict PREFIX of the above
affected                       all 55 questions, C1 and C2 (k=5 and k=10)
the rerank path (C4 family)    unaffected — it records nontab + reranked order
```

**What it costs.** `fused_top` is how a recall miss is diagnosed: a reference table ranked 7th
is a fusion-ordering problem, one absent from the list entirely is an index problem. Truncating
to the cap deletes exactly the entries below the cut — the ones that distinguish those two
cases — while leaving a field that still looks populated.

### No published stage-5 figure was derived from it

Two independent reasons, both checked:

**(a) Nothing reads C1's or C2's `fused_top`.** The only code consumer in the repository is
`eval/stage5/c4_measure.py:68`, and it reads **C4's** — the rerank path, which never drifted.
It uses it for a diagnostic column ("where did the reranker put this missed table"), not for
C4's pre-registered criterion, which is `len(c4_complete) >= CRITERION` and derives from
`reference_complete`.

**(b) The drift never reached a committed artifact.** The committed C1/C2 manifests hold the
**correct** 10-entry rankings; the drifted code would have produced 5. Nothing was ever rebuilt
with the drifted builder, because until 2026-08-23 the builder could not be run at all for four
configs and was never re-run for the other three (entry 16). **The code had drifted away from
the artifacts, not the artifacts away from the truth.**

Every published stage-5 number — recall, completeness, context tokens, accuracy — derives from
`chunks`, `reference_complete`, `missed_reference_tables` and `gemini_est_total`. None reads
`fused_top`.

**Status: FIXED**, and the fix is the reason it was found. `fused_record` is now the full fused
ranking on the non-rerank path and the reranked order on the rerank path, matching what each
committed manifest holds. **Nothing asserted this field** — it was found by rebuilding C1 and
diffing the file, which is the whole argument for entry 16's test existing.


---

## 18. Checks that cannot fail — ~~seven found~~ **8 instances / 9 checks**, and two were inside the guard against the previous one

> ### Two candidate NINTH instances CONSIDERED, and DECLINED — 2026-08-28
>
> **The W1B query-first sweep** (`docs/audits/w1b-query-first-2026-08-28.md` §B.2, §C.4)
> reported that its own scripts hit two checks that could not fail: a parse that did not exclude
> dead-CTE columns, and a `_OPEN`-code test whose `LIKE '%\_OPEN'` pattern DuckDB does not
> escape by default, so it silently matched 0 rows. Both were caught by the sweep's own negative
> control and both are recorded in its file.
>
> **Not added to this entry's count — reasoned, not measured.** This entry tallies cannot-fail
> checks **in this repository's own committed code** — `eval/harness.py`, `eval/audit/`,
> `test_equivalence.py`. The sweep's scripts live in a validator's home directory, are not
> committed, and are not part of what this project ships or grades with. They are the same
> *shape* of defect, caught the same way, and are recorded fully in the sweep's own file — but
> counting them here would tally a different population than the one this entry's title
> describes. **The count stays 8 instances / 9 checks.**
> ### An EIGHTH instance, and it voids row 3's discharge of check `[9]` — routed 2026-08-26
>
> **Statistical and grader audit, finding 1** (`docs/audits/audit-statistics-and-grader-2026-08-25.md:744`, measured in **§6**, confidence **measured**).
>
> **In my own words: `[SUPERSET]` in `eval/audit/regrade.py` cannot fire for any input, and it
> is the check this entry's row 3 names as the "real enforcement" that discharged relabelled
> check `[9]`.**
>
> `adjudicate()` returns `strict` unchanged unless `strict == "FAIL_WRONG_RESULT"`
> (`regrade.py:100`), so a strict `PASS` can never reach a non-passing adjudicated outcome —
> the violation condition at `regrade.py:153` is unreachable. The audit enumerated the outcome
> space to show it. `docs/equivalence_rules.md` anticipated the objection and answered that the
> superset property holds *"by construction"* and that the re-grade *asserts* it; the audit's
> reply is that the assertion is the same construction restated in Python, and adds nothing an
> input could contradict. **`[REACH]`, the sibling assertion, IS real** — `eq.triggers()` runs
> against question prose, so a widened trigger would move a non-T21 record and fire it.
>
> **Two consequences for this entry, both recorded, neither acted on:**
> 1. **The running count of seven above is understated.** The audit's count is **eight**.
>    Per CLAUDE.md this count has only ever gone up, and this is its next increment.
> 2. **Row 3's discharge of `[9]` is void as written.** It resolves a relabelled cannot-fail
>    check by pointing at `[SUPERSET]` — *"the sweep that found six cannot-fail checks
>    discharged one of them by pointing at a seventh cannot-fail check."* Whether row 3 is
>    marked void or upheld is **W2's fourth box**, not this routing's call. `test_equivalence.py:99-107`
>    repeats the same discharge in a source comment.
>
> This is the pattern CLAUDE.md names — *the moment of writing a guard is the high-risk
> moment* — occurring a fifth time, **inside the remediation of instance 3**.
>
> **Not acted on. `[SUPERSET]` was not fixed, `eval/` was not touched, and the count of seven
> below is left as written** because restating it is W2's job, not this routing's.

> ### W2 sweep, 2026-08-27 — the count is TWO QUANTITIES, `[SUPERSET]` is proven, and the origin claim is corrected
>
> **Confidence: MEASURED.** Source: W2 sweep §D.1, §D.2, §D.3, §D.4.
>
> **(d) This entry's title said "checks" while its body counts "instances", and the two
> differ.** By **instances** the count is **8**; by **checks** it is **9**, because row 3 below
> covers two relabelled checks (`[7]` and `[9]`). The title now states both. Nothing is
> renumbered — the rows are instances, as they always were, and the entry now says so.
> **The same one-label-two-quantities defect is open on `review_protocol.md:13`
> (`docs/parked_items.md` D36), and this instance is the evidence that it is a pattern.**
>
> **(b) `[SUPERSET]` cannot fire — now proven, not argued.** The W2 sweep gave it verdict
> **(ii), cannot fail**, by **enumeration over 7 outcomes × 6 return statements**, and then
> confirmed it by **driving the real function** on T21 / `C0_raw` / run 1 while forcing each of
> the seven outcomes in turn: **`fires=False` on all seven.** The earlier record rested on
> reading `adjudicate()`'s early return; it now rests on execution.
>
> **(e) ORIGIN CORRECTED — `[SUPERSET]` was NOT written while fixing a previous instance.**
> This entry's framing, and `CLAUDE.md`'s *"four of the seven were written while fixing the
> previous instance"*, invited the reading that `[SUPERSET]` was another such guard. Measured:
> `[SUPERSET]` landed at **`9f75ee4`, the same commit as the early return it fails to guard** —
> not during any remediation. **Its DISCHARGE was written during remediation** (`179d868`,
> *"sweep the suite"*). **The pattern is therefore about discharges, not guards:** what gets
> written carelessly under remediation pressure is the sentence claiming a check is covered,
> not the check. That is a sharper and more useful claim than the one the project has been
> making, and it is recorded here as a correction to it.

**Instances 1–6 are self-comparisons** (an expected value produced after the code under
test). **Instance 7, added 2026-08-25, is a second shape entirely** — the exit status
tested belongs to the wrong command — and is recorded here rather than in a new entry
because the failure it produces is the same one: a check whose output is identical whether
or not the condition it names holds. See "A second shape" below.

**MEASURED 2026-08-23.** After the fifth self-comparing check, `CLAUDE.md` gained a **named
pattern** rather than another reminder, and the whole suite was swept for the same shape: *a
check whose expected value is produced, loaded or computed after the code under test has run.*
Ten files, every check read, verdicts verified by mutating the code under test where the
verdict depended on it.

**The sweep was the point, and it was right to run it: the general rule had already failed to
prevent instance five, and the sweep found a sixth — inside the guard written to prevent the
fifth.**

### Confirmed, and newly found

| # | where | shape |
|---|---|---|
| 1 | `test_freeze_reproducible.py` **[1b]** | The anti-tautology guard asserted the snapshot contained `config_id` and `value_tokens_added` — **both written unconditionally by `freeze()`**, so a late snapshot satisfied it identically. **FIXED**: `freeze.FREEZE_CALLS` is captured with the snapshot and [1b] asserts it is 0. Mutation-verified — one rebuild first makes the predicate read `1 == 0`. |
| 2 | `test_equivalence.py` **[6]** | Claimed to test the injectivity guard using two arbitrary reps against `["Rep 9","Rep 9"]`; the multiset comparison rejected that first, so the guard was never reached and the check passed with the guard removed. **FIXED**: twelve reps share `full_name = 'OPEN POSITION'`, which reaches the guard. Mutation-verified. |
| 3 | `test_equivalence.py` **[7]**, **[9]** | Each claimed to test a guard that, removed, still yields `None` by a later comparison. No isolating input exists. **RELABELLED** as behaviour pins, per the rule that a guard's description must agree with what it tests. ~~[9]'s real enforcement is named: `regrade.py`'s `[SUPERSET]` assertion over 3,135 records.~~ **DISCHARGE VOID — 2026-08-27, W2 sweep §D.2.** `[SUPERSET]` cannot fire for any input (verdict (ii), proven by enumeration and by execution — see the block above), so it enforces nothing. **Enforcement that cannot fail is not enforcement.** `[9]` is therefore an unguarded behaviour pin with no live enforcement anywhere. Struck, not deleted. The same void discharge is repeated in source at `test_equivalence.py:100-107` and is **not** edited here — `eval/` is not touched in this batch. Separately, the "3,135 records" population in the struck sentence is itself stale: the 19 committed run files hold **3,817** (`docs/parked_items.md` D46). The relabelling of `[7]` and `[9]` as behaviour pins is **CERTIFIED correct** by the sweep's mutation control — M3/M4 leave them passing, M13 kills them. |
| 4 | `test_stage4.py:95` | `prompt.rules_enabled("C0") == [(r["id"], r["position"]) for r in rules.rules_for("C0")]` — and `rules_enabled` **is** that comprehension. `X == X`, evaluated after the mutation it claims to observe. It should capture the id list *before* the body edit. **OPEN.** |
| 5 | `test_stage6.py` "a paraphrased gold question is caught" | Plants the gold question **verbatim**, so overlap is the full token set. Nothing tests a paraphrase. Same defect as check [4] in that file, which was fixed for exactly this reason. **OPEN.** |
| 6 | `test_stage6.py` "a verbatim reference is caught" | `_fingerprint(x) == _fingerprint(x)` — same function, same string. Only a parse failure could fail it. **OPEN.** |

Items 4–6 are **reported and not fixed**: they are outside the task that found them, and fixing
a check is a change to what the suite claims. They are recorded here so the count is honest.

### Also found: checks that are true by construction, and checks that do not run

Neither is a self-comparison, both weaken the suite, both recorded rather than fixed:

- `test_stage4.py:52` — `len(rendered) == 55` is `len(gold_spec.SPEC)`; a `render()` returning
  `""` passes. Already noted by `cold_review_checks.py` P12.1 and still present.
- `test_stage4.py:237` — "orchestrator defines no extraction regex" only looks for names
  starting `_FENCE`; the orchestrator **does** define `_DECLINE`, a regex over model output
  that decides whether a candidate is graded at all.
- `test_anchor_portability.py` check 3's bounds test — rows are selected with
  `WHERE col >= lo AND col <= hi` and then asserted to lie in `[lo, hi]`. The docstring
  concedes it.
- `db/test_schema_matches_docs.py` VARCHAR width — DuckDB reports every VARCHAR as `VARCHAR`,
  so a declared `VARCHAR(18)` drifting to `VARCHAR(200)` has no failing input.
- `db/trap_firing_check.py` DIFFER traps (10 of 38) — `ok = delta > 0` over rowsets from
  queries with different column lists; any shape difference satisfies it. The file's claim to
  be "the only check that can catch a WRONG REFERENCE QUERY" is **not supported for those ten**.
- **Skipped by default**, so not evidence on a normal run: `test_freeze_reproducible.py` [4]
  (five of seven manifests, behind `--rerank-family`), `test_stage4.py` `--counterfactual`
  (the strongest anti-hardcoding evidence in stage 4), `cold_review_checks.py --rebuild`.
- `test_stage6.py` [2]/[3]/[4]/[5]/[6] degrade to **vacuous PASS** if `exemplars.json` is
  absent — the file prints a note and still reports PASS.

### A second shape — the exit status belongs to the wrong command

**MEASURED 2026-08-25.** Instance 7, in the wine-notes coldness check
(`docs/wine_notes_access.md`), as first written:

```bash
find ~/.claude ~/wine-RAG -name "settings*.json" -not -path "*/projects/*" \
     -exec grep -Hn "wine-notes" {} \; || echo "(b) PASS — no out-of-repo grant"
```

`find` exits **0** whether or not `-exec grep` matched anything, so `||` never fires. On a
clean machine it prints **nothing at all** — not the PASS it promises — and on a machine
with a live `Read(/<home>/wine-notes/**)` grant it prints the hit. Silence is the
*normal* output, so the difference between "no grant" and "check produced no output" is
invisible, and an operator reading a clean run sees exactly what a broken run shows.

**FIXED**: capture the output and test *that* —
`hits=$(find … -exec grep … {} +); [ -z "$hits" ] && echo PASS || { echo "$hits"; echo FAIL; }`.
**Verified with a negative control**, which is the part the six above mostly lacked: a
planted grant in a temp `settings.json` is caught, so the check is known to be capable of
failing rather than merely believed to be.

Why this is a distinct shape and not a seventh self-comparison: nothing here compares a
value to itself. The predicate is fine and the data is fine — **the wrong process's exit
status is consulted**. `grep`'s answer is discarded by the pipeline before anything tests
it. The same defect appears with `find -exec`, `xargs` (exits 0 on no input), and any
pipeline where `$?` reads the last command rather than the one that decided the outcome.

### The pattern behind the pattern

**Four of the seven** are in code written **during the sessions that were fixing the
previous instance** — including the guard itself (instance 6), and now the coldness check
(instance 7), which was written *as part of hardening the boundary the sweep had exposed*.
Four of seven is no longer a coincidence worth noting once: **writing the guard is itself
the high-risk moment**, because attention is on the thing being guarded against rather than
on the guard.

The lesson recorded in `CLAUDE.md` is therefore not "remember the rule" but the mechanical
form: **snapshot the expected value before the code under test runs, and prove the snapshot
came first** — and, for shell checks, **test the exit status of the command that decides the
outcome, not of the one that happens to run last.** A check that cannot state which input
would make it fail has not been written yet, however carefully it is worded. Instance 7 adds
the cheap way to prove it: **run the check once against a planted violation** before
trusting a pass.


---

## 19. One in six of the corpus's hard checkable claims is false — 19 new contradictions

**MEASURED**, by an independent validator session, committed at `00aecb8` as
`docs/validator_sideways.md` §1b. That session extracted **122 machine-checkable claims** from
`docs/schema.md` — enums, always/never/only, null conditions, sentinels, stated arithmetic
identities, subset relations; hedged claims excluded as unfalsifiable — and asserted each
against the build. **100 hold, 19 are contradicted, 3 reclassified on inspection.** The five
already-known D11 instances were excluded and re-verified still fixed.

122 is the subset expressible as SQL, not a proof of exhaustiveness. Every violation count is
from a single read-only query against the build.

> ### Re-measured 2026-08-26 by the W1 sweep — the verdicts survive, two counts do not
>
> **Confidence: MEASURED.** Source: the W1 sweep §B.1, §B.2.1, §B.2. **The register is NOT
> renumbered** — these are recorded against it, not applied to it.
>
> **(d) Row 2's claim is false on far more rows than the register counts.** `schema.md:543` —
> *"Identifier of the release."* — is **unscoped**, and is false on **all 3,481
> `product_hierarchy_flat` rows, not the 1,092 the enumeration records.** `level_2_id` is the
> SKU id on every row (1,092 placeholder + 2,389 VINTAGE = 3,481) and resolves to a
> `vintage_id` on **none**. The 2,389 VINTAGE rows sit outside the enumerated 19, so **19 is
> under-inclusive as a count of what is contradicted** — the verdict FALSE is right, its scope
> is understated.
>
> **Which sentence is quoted matters, and an earlier draft of this extension got it wrong.**
> It paired the `:543` anchor with the sentence at **`:545`** — *"On placeholder rows the level
> 2 columns repeat the label, not a year"* — which is **explicitly scoped to placeholder rows**
> and therefore makes no claim about the 2,389 VINTAGE rows at all. It cannot be false on all
> 3,481, and quoting it destroyed the very distinction this finding rests on. The unscoped
> sentence at `:543` is the one that is false on every row. **The conclusion survived; the
> evidence as transcribed did not.** Corrected 2026-08-26 (W2 pre-check §B.3; reviewer error
> 43).
>
> **(e) One of the 22 is not expressible as SQL at all.** `schema.md:1354`,
> `rep_quarter_summary.tasting_count` — *"Of those visits"* — has an **ambiguous antecedent**,
> and the reading decides the number. The origin's **679** measures
> `tasting_count + training_count > completed_visit_count`; against `tasting_count` alone the
> figure is **409**. This is a genuine ambiguity, not a forced verdict, and it is the one row of
> the 23 carrying no SQL-expressible claim. **What would settle it:** an amendment to the
> description naming which visits "those visits" refers to — a corpus edit, declined under
> Option 1, so the row stays unverdicted rather than being assigned a number the sentence does
> not support.

### The 19, by the sentence each contradicts

| # | line | claim | violation |
|---|---|---|---|
| 1 | 523 | orders cannot precede `launched_date` | **12,637** order lines (11.6%), up to 835 days early |
| 2 | 543-545 | placeholder rows repeat the label, not a year | **all 1,092** carry `level_2_id` = the SKU id |
| 3 | 538, 555-556 | labels move between portfolios; superseded shapes are closed | **100 SKUs** have two byte-identical, both open-ended rows |
| 4 | 689-690 | `was_poured` ⇔ `bottles_opened > 0` | **26,145** + **19,798** violations |
| 5 | 809 | only DELIVERED reached an inbox | **5,974** opened messages are not DELIVERED, incl. **1,256 QUEUED** |
| 6 | 807 | `open_count` = total opens | **13,997** + **3,082** violations |
| 7 | 868 | `ordered_cases` uses the SKU's `bottles_per_case` | hardcoded /12; disagrees on **55,309** lines |
| 8 | 985 | first-time buyers ⊂ new customers (**FR31's basis**) | **7,944 / 39,432** |
| 9 | 984 | new-customer occasions ⊂ total | **1,801** |
| 10 | 987 | months figure = weeks figure | disagrees on **~37,000 / 39,432** |
| 11 | 1016-1017 | `is_listed` false for DELISTED | **all 3,555** DELISTED rows are `is_listed = true` |
| 12 | 1022 | two-months includes last-month | **112** |
| 13 | 749 | cost per attendee recalculated at reconciliation | wrong on **361 of 380** |
| 14 | 1084 | `accepted_date` null only when outstanding/declined | **1,196 of 6,057** |
| 15 | 1133 | `total_days_in_quarter` = calendar trading days (**FR37's basis**) | **0 of 379** match |
| 16 | 1166 | covered + not-yet-covered = total | **365 of 379** (96%) |
| 17 | 1203-1205 | plan counts copied onto every row | **6,000 of 15,000** rows |
| 18 | 1266 | inactive channels keep zero goals | **all 2,333** carry non-zero goals |
| 19 | 1233 / 589 | attainment always exceeds engagement; holidays suppress visiting | false on **11,988 of 24,000**; **40.1** holiday visits/day vs **38.7** ordinary |

### The two under filter rules — and a correction to how they were described

The instruction to record these asked me to flag **"the two that sit under enforced filter
rules"**. Measured, that is not the shape:

- **Two of the 19 sit under filter rules** — **#8 under FR31** (line 985) and **#15 under FR37**
  (line 1133) — but `docs/filter_rules.md` marks **both as NOT machine-enforced** (`—`, not
  `✔`). 19 of the 38 filter rules are enforced; neither of these is among them.
- **The only enforced rule touched is FR25** (line 914, `gross_sales_amount` "always the
  largest revenue figure"), and it is **one of the three reclassified**, not one of the 19. It
  fails on exactly the 4,639 credit-note rows — a sign flip on negative documents, arguably
  outside the sentence's intent.

So the accurate statement is **zero of the 19 sit under an enforced rule; two sit under
unenforced ones; one enforced rule is touched by a reclassified case.** Recorded this way
because the difference decides whether a reference could be affected: an unenforced rule
constrains nothing at grade time.

### Effect on published numbers: none, measured

Every reference query was grepped for every violated column. **Only `was_poured` appears (T04),
and T04 uses it as the authoritative flag** — the contradicted *relationship* (`was_poured` vs
`bottles_opened`) is on no reference path. The gold set was authored around these columns
without ever standing on one.

### What they do change: the corpus-as-active-cause finding gets a rate

The 2026-08-23 correction — that the corpus misleads the model, evidenced by T33's
`confidence_band`, T26's `net_sales_amount` sentence and T38's `level_1_name` — rested on about
**three** identified false sentences. The measured rate is now **~1 in 6 of the corpus's hard
checkable claims** (19 of 122, excluding five already known). Two cluster properties:

- They concentrate in **stored-aggregate consistency** — plan tables, engagement counters,
  message stats — which is **precisely what `db/verify.py` never asserts**. Its 86 assertions
  cover trap conditions, nulls and skew; **none asserts a description's semantics.**
- Instance 2 sits on `product_hierarchy_flat`, **T26's own load-bearing table**. T26 — one of
  the eleven, already carrying entry 14's `net_sales_amount` defect — now has a **second**
  documented corpus falsehood on its route.

**Status: recorded, NOT fixed.** `docs/schema.md` is frozen and a corpus edit re-grades history
(entry 9). Where a claim and the data disagree, D11's rule applies: the corpus is frozen, so
either the data moves or the disagreement is booked as deliberate warehouse dirt — which is a
legitimate close but **must be said**, because today the corpus asserts these as facts and
`CLAUDE.md` requires descriptions to state facts about the data.

---

## 20. The trap-firing check does not support its headline claim for ~~10~~ **11** of 38 traps

> ### CORRECTED 2026-08-29 — it is 11, not 10, and the claim stood in THREE places
>
> **Re-classified by parsing `PREDICTIONS` with `ast.literal_eval` rather than by reading it:**
> 38 traps, **27 carry a `(lo, hi)` magnitude band, 11 carry `None`.** The eleventh is **T08**,
> which this entry and its two siblings all missed because it is not a `DIFFER` entry — it is
> declared `FEWER_ROWS` with no magnitude, and `main()`'s second assignment reduces it to
> `ok = wn < rn`. **Two `ok=` assignments, two routes to the same gap; counting only the
> `DIFFER` ones found ten of eleven.**
>
> **The same claim stood in three places and the first correction fixed one of them:**
>
> | site | said | now |
> |---|---|---|
> | `README.md` §"What a score… means" | *"measures each gap against the magnitude the register predicts"* | corrected `f59acdc` (to 28/10), **re-corrected here to 27/11** |
> | `docs/eval_limitations.md` §"What does discriminate" (below) | *"against the direction **and magnitude**"* | corrected here |
> | `db/trap_firing_check.py`'s success print | *"fire in the predicted direction **and magnitude**"* | corrected here — **string only, no logic** |
>
> **This is reviewer error 64's shape** — a summary corrected while its source stands — and the
> second instance of it inside two batches. The first correction was commissioned for README
> alone, so the file README's own pointer sends the reader to still contradicted it.
>
> **Corrected AGAIN, 2026-08-29 — a fourth site, missed by the first correction, found by the
> documentation sweep.** `docs/gold_questions.md`'s own header carries the same claim, generated
> from `eval/gen_gold_questions.py`'s boilerplate. **This claim has now been corrected at a
> subset of its sites twice** — three of four on 2026-08-28, the fourth here. The fix is in the
> generator, not the document: `docs/gold_questions.md` was regenerated, and
> `eval/test_harness.py` re-run to confirm it still matches (17/17, exit 0).


**MEASURED 2026-08-23** during the self-comparison sweep (entry 18).

`db/trap_firing_check.py` states that it is *"the only check that can catch a WRONG REFERENCE
QUERY"*. For the 27 INFLATE/DEFLATE traps that holds: they assert a directed ratio inside a
band. For **the 10 DIFFER traps** — T02, T03, T20, T21, T22, T26, T27, T28, T30, T38 — the
predicate is `ok = delta > 0`, where `delta` counts the symmetric difference of stringified
rowsets from two queries **with different column lists**. Any shape difference satisfies it.

**A subtly wrong reference still "differs" from the wrong query, so the check passes.** For
those ten the file catches a reference that is *identical* to the wrong query and nothing else.

**Effect on a number.** None directly — no figure is derived from this check. The effect is on
what the suite can be said to guarantee: the wrong-reference guarantee covers 28 of 38 traps,
not 38. Note that **T02, T21, T26 and T38 are among the eleven**, so four of the questions the
project has reasoned hardest about sit in the weaker half.

**Status: recorded, not fixed.** Strengthening the DIFFER predicate is a change to what the
suite claims and belongs in its own task with its own before/after.


---

## 21. The cold-session guarantee was configured, not structural — and was violated by configuration

**MEASURED 2026-08-24**, from an instruction-surface audit.

### What the guarantee claims

`docs/assumptions.md` and `REVIEW_CONTEXT.md` state that the reviewer-role documents — the
protocol, the settled decisions, the reviewer error log — live in `~/wine-notes/`, **outside the
repository, precisely so that a session scoped to this repository cannot read them.** Every
"cold" validator finding in this project rests on that: a cold session is one that judged an
artifact without access to the reasoning that produced it.

### What was actually true

`.claude/settings.local.json` contained:

```
Read(/<home>/wine-notes/**)
```

**The boundary the guarantee depends on was open by configuration.** Any session run while that
entry was live could read the protocol files, the settled-decisions list and the reviewer error
log at will.

### The part that cannot be repaired

**There is no way to determine retroactively which sessions used it.** Permission grants are not
logged into any artifact this repository keeps; a session that read those files leaves no trace
in the run records, the manifests, the docs, or git. The entry's own creation date is not
recoverable either — the file was **untracked** (ignored by a global rule at
`<home>/.config/git/ignore:1`, not by the repo's `.gitignore`), so there is no history
showing when the grant appeared.

**The window is therefore unbounded at the early end.** Every cold-session finding produced
before 2026-08-24 carries this caveat, including:

- `docs/validator_stage5_tick.md`, `docs/validator_stage6_tick.md`, `docs/validator_stage6_item1.md`
- `docs/validator_closure_audit.md`, `docs/validator_stage5_audit.md`, `docs/validator_stage6_audit.md`
- `docs/validator_prestage5.md`, `docs/validator_deep_dive.md`, `docs/validator_sideways.md`

**This does not say those findings are wrong.** Most are measurements — counts, queries,
re-grades — and a measurement is not invalidated by the measurer having read a protocol
document. What is weakened is specifically the **independence claim**: `HOW_THIS_WAS_BUILT.md`
attributes yield to *"independent plus executable"*, and for any audit in the window the
independence half is asserted rather than structural.

**Fixed 2026-08-24**: the entry is removed and the permission file is now tracked at
`.claude/settings.json`, so the surface appears in diffs and cannot grow silently again.

### What would make coldness structural rather than configured — reported, not built

The question asked was whether a session can verify its own coldness at start. **Partially, and
the part it cannot do is the part that matters.**

**What a session CAN check**, measured just now:

```
.claude/settings.json                     43 allow entries
.claude/settings.local.json               absent
~/.claude/settings.json                    0 allow entries
~/.claude/settings.local.json             absent
/etc/claude-code/managed-settings.json    absent
out-of-repo Read grants visible            NONE
```

So a session can enumerate the permission files it can see and report any `Read(` grant pointing
outside the repository. That is worth doing and costs one command.

**What it CANNOT do, and why the check is not a guarantee:**

1. **It cannot prove a negative about its own past.** Checking the surface at start says what is
   granted, not what was read. A session that read the files and then had the entry removed
   would pass the check.
2. **It cannot see every grant.** Permissions can also arrive from an enterprise managed-settings
   file, from CLI flags, or from an interactive approval during the session itself — an
   interactive "allow" is exactly how the `wine-notes` entry most plausibly got there, since it
   was never written by hand.
3. **The files remain physically reachable.** `~/wine-notes/` is `drwxrwxr-x`, owned by the same
   user, on the same filesystem. Permission configuration is the *only* thing separating them;
   nothing at the OS level does.

**Structural alternatives, none of which this project has:** run validator sessions as a
different OS user without read access to the path; run them in a container that does not mount
it; keep the documents on a different machine entirely (the original design intent — they are
described as living "on the person's other machine"); or encrypt them at rest with a key the
session has no path to.

> **The honest statement of the current state: coldness is a configuration promise enforced by a
> file that until today was untracked, unreviewable and mutable by an interactive click. Calling
> it structural was wrong.** `REVIEW_CONTEXT.md` §7's claim that independence is *"structural —
> separate session, asserted disjointness"* holds for the **exemplar** corpus, where disjointness
> is asserted by executable checks in `test_stage6.py`. It does **not** hold for validator
> coldness, which has no equivalent assertion.


---

## 22. `git_sha` on a run record is the parent commit, not the state that produced the run

**Routed from the statistical and grader audit, finding 5**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md:748`, measured in **§3**, confidence
**measured**). Recorded here because no entry in `docs/` records it — the audit's
`grep -rn "git_sha"` over `docs/` found none.

**In my own words: the provenance field on every run record points one commit too early, so it
cannot be used to identify what a run was generated against.**

**How it was measured.** Each run file's prompts were re-rendered under each historical
question set and matched against the recorded `prompt_hash`:

| run file | recorded `git_sha` | question set that actually produced its prompts |
|---|---|---|
| `C0_raw_v2` | `4b88199` | **`3bae4bd`** — 55/55 match (`4b88199` matches 38/55) |
| `C0_raw_v3` (the frozen baseline) | `3bae4bd` | **`77b125e`** — 55/55 match (`3bae4bd` matches 40/55) |

The runs were generated from an uncommitted working tree and committed together with the
amendment that produced them.

**Effect on a number: none directly, and that is the point.** No score moves. What moves is
what can be *verified* about a score. `git_sha` is the field an auditor reaches for first, and
it leads to the wrong question set — the audit says it was led there itself. **`prompt_hash` is
trustworthy and is what recovered the truth; `git_sha` is not.** Anything citing `git_sha` as
provenance for a published number is citing a field that does not mean what it appears to.

**The second consequence is a SHAPE, and it is stated as the audit states it — not as an
allegation.** The frozen baseline's question set landed in the same commit as the run file it
scores. That is structurally the same thing CLAUDE.md names for pre-registrations — *"a
criterion that lands in the same commit as the run file it judges is unverifiable"* — applied
to a question set rather than a criterion. Nothing in git distinguishes an amendment written
before the run from one written to fit it. **The audit explicitly declines to allege that it
happened**, noting that the amendment's content is documented at length and independently
corroborated, and this entry declines likewise. What is recorded is that the shape is
unverifiable, not that it is wrong.

**Status.** Defect, not a design choice, and not fixed. Remediation — recording the working-tree
state rather than the parent commit — is future work and is **not** started here.

---

## 23. `DATE` versus its own string rendering is a false reject

**Routed from the statistical and grader audit, finding 9**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md:752`, measured in **§6**, confidence
**measured**). New entry because the audit found it recorded nowhere in this file, while
entries 2, 3 and 4 record the grader's other normalisation properties.

**In my own words: a candidate that casts a date to text is graded wrong for a rendering
difference, not for a wrong answer.**

Probed by direct calls to `harness.normalize`: **`DATE '2026-05-01'` vs the string
`'2026-05-01'` → NOT EQUAL**, because normalisation tags them `d` and `s` respectively and the
tag participates in the comparison.

**Effect.** This is the opposite direction from entries 2, 3 and 4, which are all *false
accepts* — the grader ignoring something it should see. This one is a **false reject**: the
grader sees a difference that carries no meaning. A correct query whose only deviation is
`CAST(d AS VARCHAR)` or a driver returning text scores as wrong. How many records it has cost,
if any, is **not measured here and is not asserted**.

> ### A SECOND false reject in the same branch — `DATETIME` vs `DATE`, added 2026-08-27
>
> **Confidence: MEASURED.** W2 sweep §D.5 / F4. The `d` branch calls `.isoformat()`, so a
> `TIMESTAMP` at midnight and a `DATE` naming the same instant render differently and compare
> **unequal**. Same shape as the entry above and same direction — the grader sees a difference
> that carries no meaning — and it was recorded nowhere until now. Folded in here rather than
> given its own number, since it is the same branch of the same function.
>
> Re-confirmed by execution in the same pass: **`DATE '2026-05-01'` vs `'2026-05-01'` → NOT
> EQUAL**, tags `d` vs `s`.

**Status.** Defect. Not fixed, not acted on; `eval/` was not touched.


---

## 24. T04's ground truth is not decidable from the corpus — now on TWO independent axes

**Routed from the W1 sweep, §C.2** (`<validator-home>/w1-sweep-2026-08-26.md`).
**Confidence: MEASURED.**

> ### UPDATED 2026-08-28 — a second, independent false description sits in the same WHERE clause
>
> **The W1B query-first sweep** (`docs/audits/w1b-query-first-2026-08-28.md` §D.3) found that
> `label.colour`'s description — *"NOT_APPLICABLE for spirits"* — is **also false**, and T04
> filters on `colour = 'RED'` in the same WHERE clause as `was_poured`. **107 wine labels carry
> `NOT_APPLICABLE`, so their colour is simply unrecorded, and an unknown subset of the 107 are
> red.**
>
> | reading of `colour = 'NOT_APPLICABLE'` | T04 returns |
> |---|---|
> | `colour = 'RED'` — **the committed reference** | **2,860** |
> | `RED` or (`NOT_APPLICABLE` and non-spirit portfolio) | 3,057 |
> | `colour IN ('RED','NOT_APPLICABLE')` | 3,073 |
>
> **Spread on this axis: 213 visits, 7.4% of the committed answer.** The two axes are
> independent — one is about which lines count as poured, the other about which labels count as
> red — so **the joint envelope is wider than either axis alone. The joint product was
> deliberately not computed**: multiplying two undecided choices would manufacture a precision
> neither axis has on its own.
>
> **This was found only by the direction of the second sweep.** The claim-first pass that
> produced `was_poured` worked from an authored list of 122 hand-extracted claims; `colour` was
> never on it. The query-first sweep tests every column a reference *depends on*, and found
> `colour` one clause away from a finding already made. See `docs/eval_limitations.md` 29 for
> the full population this sweep covers.
>
> **The committed reference is still 2,860 and is still NOT being changed.** Both axes bound
> the same undecidability this entry already describes; neither is adjudicated.

**In my own words: T04's reference answer rests on a corpus sentence that is false against the
data, and three defensible readings of that sentence give three different ground truths.**

T04 asks *"How many completed visits did we pour a red wine on last quarter?"*
(`docs/gold_questions.md:91`). Its reference filters on `visit_product_line.was_poured`, whose
description at `docs/schema.md:689` reads *"True where the bottle was actually opened"*. The
adjacent `bottles_opened` column (`:690`) counts the bottles opened. **The two disagree on
45,943 of 98,587 lines** — 26,145 rows with `was_poured = false AND bottles_opened > 0`, and
19,798 with `was_poured = true AND bottles_opened = 0`.

| reading of "actually opened" | T04 returns |
|---|---|
| `was_poured` — **the committed reference** | **2,860** |
| `bottles_opened > 0` | 3,005 |
| both | 2,208 |

**Spread: 797 visits, 28% of the committed answer.**

**The committed reference is 2,860 and is NOT being changed.** T04's value is stable and
reproducible; what is undecidable is not *what the reference returns* but *which return is
correct*, because the corpus asserts the two columns agree and they do not.

**What would settle it.** A rebuild of `db/wine.duckdb` with the invariant
`was_poured ⇔ bottles_opened > 0` enforced, then re-running T04 against it. That changes the
content fingerprint and re-grades every published number. **Declined under Option 1** — the
corpus and the data are not changed; the documentation is corrected about them. The strict
counterfactual therefore stays undetermined, and this entry exists so that no reader takes
T04's pass/fail as evidence about the model when it is partly evidence about a sentence.

**Effect.** T04 is one of 49 answerable questions, so a wrong ground truth on it moves any
config's score by at most 5 records of 245. The effect on a number is bounded and small; the
effect on the *interpretation* of that number is that one question's grade is conditional on a
reading choice nothing in the corpus resolves.

**Related.** `docs/parked_items.md` D25 (the 19 contradictions, still open — its second
trigger limb fired on this finding) and `docs/validator_adjudications.md:256` (condition 3,
corrected at its origin by the same commit batch).


---

## 25. Every published interval's width is 86.8% between-question heterogeneity, and no file declared which population it generalises to

**Routed from the 2026-08-25 statistical and grader audit, finding 2**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md:745`, measured in **§2**).
**Confidence: MEASURED**, as the audit labels it.

**In my own words: the estimator behind every `±` in this project answers a question about a
question set that was never sampled, and the choice of estimator decides at least one
published verdict.**

`clustered_ci()` decomposes to **86.8% between-question heterogeneity and 13.2% run-to-run
noise** (audit `:191-192`). That is a legitimate cluster-robust variance for the target *"a
fresh sample of questions from the same population"* — and the 49 are a frozen, hand-written,
purposive instrument, not a draw. **`C5b − C4 = −18` spans zero under the published estimator
`[−44, +8]` and EXCLUDES zero under a fixed-question one `[−27.4, −8.6]`** (audit `:212`).

**Effect on a number.** It does not move a point estimate; it decides whether a difference is
reported as established. One published verdict turns on it today, and every interval in the
repository inherits the ambiguity until its target is declared.

**Status.** The decision is taken and recorded at `docs/estimator_target.md` — fixed-question
is the default, clustered is retained for generalising claims, and an interval with no declared
target is not publishable. **That file is a decision document, not a register**, which is why
this entry exists: the caveat on the published numbers needs to live where published numbers
are read. The remaining work is inventoried at `docs/parked_items.md` D29 and D35 and in W3;
this entry does not duplicate it.

---

## 26. Every reported null is 3–10× below the minimum detectable effect, and no power analysis exists

**Routed from the 2026-08-25 statistical and grader audit, finding 3**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md:746`, measured in **§1**).
**Confidence: MEASURED**, as the audit labels it.

**In my own words: at n=49 this evaluation cannot detect anything smaller than about a fifth of
the question set, so every "no effect" it reports is a statement about the instrument as much
as about the intervention.**

Exact power of the two-sided McNemar test at α=0.05, n=49 pairs, gives an MDE of
**~10–12 records of 49 — 20 to 24 percentage points — at 80% power** (audit `:108-116`). Every
null the project reports sits far inside it:

| reported null | measured size | vs MDE |
|---|---|---|
| slot B vs slot A at C0 | 2 records | ~5× below |
| slot C vs slot A at C0 | 3 records | ~4× below |
| C5-b − C4 | −3.4 records per run | ~3× below |
| C5n − C4 | −1.8 records per run | ~6× below |
| C0-R − C0 | +1.6 records per run | ~7× below |

Post-hoc power at the effects actually observed is **0.048–0.076**. The audit also measured
that `grep -rniE "mcnemar|power|scipy"` over the repository returns **no power calculation** —
Clopper-Pearson, Poisson-binomial and a cluster bootstrap are all present; this is not.

**Effect on a number.** None directly. It changes what a null is entitled to say: *"no effect
was detected"* is supported, *"there is no effect"* is not, and the distinction is invisible
without the MDE printed beside the null. **The remediation — every reported null carrying its
MDE — is `docs/estimator_target.md` §4 item 3 and a W3 box; not done here.**

> **REMEDIATION LANDED AT THE PUBLICATION SITES — 2026-09-03. This entry does NOT close.** The
> W3 null sweep re-derived the population at `e6b3e45` and added the floor to the eight
> publication nulls that carried none, across `STATUS.md`, `docs/build_map.md`,
> `docs/reviewer_context.md`, `docs/equivalence_audit_result.md` and `docs/estimator_target.md`
> §3. **The limitation this entry records is unchanged by that** — the nulls are still 3–10×
> below the floor and there is still no power calculation in the repository; what changed is
> that a reader now meets the floor beside the null instead of only here. **The table above is
> itself an instance of `docs/parked_items.md` D110**: its C5-b − C4 and C5n − C4 rows compare
> against a floor computed at n=49 while both are over 38 questions, and no adjustment is
> stated. **Not fixed here, for the reason D110 gives.**


---

## 27. `check_statement` rejects `INTERSECT` and `EXCEPT` as "not a query" — real, and measured inert

**Confidence: MEASURED.** Defect from the W2 sweep **§F1**; the exposure measurement below was
run by BUILDER 2026-08-27, read-only, and changed nothing.

**The defect.** `eval/harness.py:345` gates a candidate on

```python
if not isinstance(tree, (exp.Select, exp.Subquery, exp.Union)):
    return False, f"candidate root is {type(tree).__name__}, not a query"
```

In **sqlglot 30.13.0**, `exp.Intersect` and `exp.Except` are **not** subclasses of `exp.Union`.
A candidate answering correctly with a set-intersection or set-difference idiom is therefore
graded `FAIL_ERROR` — *"candidate root is Intersect, not a query"* — and **never reaches the
database**, so it is never even compared against the reference. This is the same class as the
`DISTINCT`-only bug already fixed at `harness.py:418-420`, which *"penalised a correct idiom on
7 of 49 questions"*.

**Version-dependent.** The rejection is a property of this pin. `requirements.txt` fixes
`sqlglot==30.13.0`, and the class hierarchy under which `Union` would subsume the other two set
operations differs between sqlglot releases — so a pin bump could silently change this
behaviour in either direction. Recorded because the defect is not visible in the source: line
345 names three classes and reads as though it covers set operations.

### Measured exposure: ZERO. The defect is real but inert on every committed record.

Scanned **all 19 committed run files, 3,817 records** — every `.jsonl` under `eval/runs/`,
which is the whole recorded population. SQL extracted with `harness.extract_sql`, the same
function the grader uses, so extraction cannot drift from what was actually graded.

| quantity | count |
|---|---|
| files scanned | **19** |
| records scanned | **3,817** |
| records yielding SQL | 3,817 |
| parsed by `sqlglot.parse(..., read="duckdb")` | 2,992 |
| failed to parse | 825 |
| **AST hits — `exp.Intersect` / `exp.Except` nodes** | **0** |
| substring hits (`intersect`\|`except`, case-insensitive) | **1** |

**Both numbers are reported because they disagree, and the disagreement is the point.** The
single substring hit — `C5n_raw.jsonl`, question **T20**, config **C5n**, run **4** — is the
English word *"except"* inside a `--` comment (*"not listed in the schema description above,
except as a join target"*). That record **parses cleanly and contains no set-operation node**.
Counting by substring would have reported one affected candidate where there are none, which is
exactly the inflation an identifier or string literal produces.

**The 825 parse failures were checked separately rather than assumed away.** Comments stripped,
a word-boundary search for the bare tokens `intersect`/`except` over those records returns
**0**. So the zero does not rest on the parseable subset: no record in the population uses
either set operator, parseable or not.

**Is any published number affected? NO — stated plainly.** Not one committed record contains
`INTERSECT` or `EXCEPT` as a set operator, so no grade, no config score, and no headline moves
if the gate is fixed. **The defect is latent, not historical.** It would bite the first time a
model reaches for a set-operation idiom, and it would bite as `FAIL_ERROR` — a bucket that
reads like a malformed candidate rather than a grader refusal, which is what makes it worth
recording rather than leaving to be rediscovered.

**Not fixed here.** `eval/` is not modified in this batch; W2 remediation owns the repair.

### How the zero was reached — a cannot-fail check that arrived in a MEASUREMENT, not in code

**Added 2026-08-27.** The zero above is correct. **The method that produced it is the more
transferable finding, and this entry did not record it until now.**

**The first measurement run returned a false zero over 100% of the population.** It printed:

```
records scanned     : 3817
records with SQL    : 0
AST hits            : 0
```

`AST hits: 0` was the answer being sought, and it was produced by a run in which **not one
record had been read**. The cause: the script called an extraction function that does not
exist on `eval/stage4/orchestrator.py`, so every record fell through the "no SQL" branch. The
run exited 0 and printed a clean, plausible, entirely empty result.

**This is a check that cannot fail, in the shape `docs/eval_limitations.md` 18 catalogues —
except that it arrived in a measurement rather than in a guard.** A grep for `assert` would
never have found it; it has no expected value to compare against; and its output is *identical*
to the output of a correct run that finds nothing. **The whole W2 sweep exists to find this
class**, and it appeared in the tooling used to service one of that sweep's own findings.

**What made the real zero trustworthy, stated so the method can be reused:**

1. **The `records with SQL` line was printed at all.** The false zero was caught only because
   the script reported its own intermediate population, not just its answer. A script that
   printed `AST hits: 0` alone would have been believed.
2. **Re-run with `harness.extract_sql`** — the function *the grader itself uses*, so extraction
   cannot drift from what was actually graded. That gave `records with SQL: 3,817`.
3. **The 825 unparseable records were checked separately, not assumed away.** Comments
   stripped, word-boundary search for the bare tokens: **0**. The zero does not rest on the
   parseable subset.
4. **A substring count was run alongside the AST count, and they disagreed.** The single
   substring hit — `C5n_raw.jsonl`, T20, config C5n, run 4 — is the English word *"except"*
   inside a `--` comment; the record parses with **no set-operation node**. Reporting only the
   substring number would have claimed one affected candidate where there are none.

**The rule this supports:** a measurement that reports zero must also report the size of the
population it examined. Zero findings and zero inputs print the same answer.


---

## 28. The 2026-08-25 audit's control claim names a population it did not use

**Confidence: MEASURED.** Source: `docs/audits/w3-step1-2026-08-27.md` Part B. **The audit file
itself is not edited** — it is committed evidence, and `docs/audits/README.md` states that such
files are never amended after the fact. This entry is the correction; the README carries a
pointer to it at the place a reader meets the audit.

**What line 31 says.** *"Before answering anything I re-graded **all 19 committed run files
(3,135 records)**"* — the sentence whose entire job is to establish what the audit's control
covered.

**What the population actually was.** **3,817 records in 19 files.** Unchanged since
`b8ca209` (2026-08-24), which is the last commit to touch `eval/runs/`; measured three ways —
`git log -- eval/runs/` shows 17 commits, none later than 2026-08-24;
`git log --diff-filter=M -- eval/runs/` is **empty**, so no run file's content has ever been
modified; and the tree at `284f5b8`, the last commit on or before 2026-08-25, already held 19
files and 3,817 records. **The population did not grow after the audit** — it was 3,817 on the
audit's own date.

**Where 3,135 comes from — and what proves it.** It is the **whole of an earlier corpus**: the
13 files tracked at `d4dec3f` (2026-08-22), **11 × 275 + 2 × 55 = 3,135**.

> **The proof is the git arithmetic, not any artifact.** `git ls-tree -r d4dec3f eval/runs/`
> lists exactly 13 `.jsonl`; summing their records gives 3,135. That is repeatable from the
> repository forever, by anyone, with no dependency on a file that may not exist. It is why
> this entry is **MEASURED** and stays MEASURED.

Corroborated, not proved, by three further durable records: `eval/audit/regrade.py` writes that
count to `eval/runs/audit_equivalence.json` as `{"records": 3135}` (**untracked and
overwritable — see `docs/parked_items.md` D53, which decided not to preserve it, and carries the
recipe for rebuilding it**); the commit `ecb0f24` (2026-08-22 19:10) lands one minute after that
file was written; and `docs/equivalence_audit_result.md` states the same run's substantive
result independently.

> **Two corrections to this paragraph as first written, 2026-08-28.** It cited the artifact's
> **mtime**, which **git cannot preserve under any disposition** — a fresh clone stamps checkout
> time — so a citation to it was never durable and has been replaced by `ecb0f24`'s commit
> timestamp, which carries the same fact better. And it attributed the artifact to **`9f75ee4`**
> (2026-08-22 13:48); measured, the file was written at **19:09**, five and a half hours later,
> by a **post-fix** run. The fenced-path fix in `ecb0f24` took movers from **24 to 31**, so
> `9f75ee4`'s run produced 24 and the artifact records 31.

The 682-record difference is the six files added on 2026-08-23/24. **3,135 is not a config, a
stage, a date range, a non-null field or a deduplication of the current corpus.**

**The audit graded the CORRECT population, and this is the part that must not be lost.** Its
own §0 control table includes **`C0R`** (51.8%) and **`C5n`** (35.9%) — both among the 682
records that 3,135 excludes — and its command glob `eval/runs/stage4/*.jsonl` matched all 19
files on 2026-08-25. The audit did not grade a subset and describe it as the whole; it did the
opposite.

> **Therefore: the control claim HOLDS IN SUBSTANCE but CANNOT BE CERTIFIED FROM THE AUDIT'S
> OWN TEXT.** The population it names is not the population it used, and it states the correct
> one nowhere in its 759 lines. A control claim is a claim about coverage, and this one names
> the wrong coverage.

**Effect on a number: none.** No per-file headline in the control table depends on the corpus
total — each row re-grades one file against one published figure, so the mis-count cannot move
`48.6%` or `51.8%`. What it costs is certifiability: every W3 statistic inherits a control
whose stated population is off by 682 records and three days.

**SCOPE NOW BOUNDED — `docs/parked_items.md` D46 is CLOSED, 2026-08-27.** No figure in that
audit other than the §0 sentence above is indexed to the stale population: 65 population-indexed
figures enumerated and all 65 recomputed. **The defect is confined to one parenthetical**, and
the W3 restatement may cite this audit's other numbers without inheriting it. The closure and
its evidence are at D46 and `docs/audits/d46-sweep-2026-08-27.md`; they are not restated here.

~~**What is NOT settled here.** Whether any *other* figure in that audit is indexed to the
13-file population while being described as the 19-file one. `docs/parked_items.md` **D46**
owns that question and **remains OPEN** — Part B did not attempt it, and says so: recomputing
published statistics was outside its prompt, and D46 correctly calls it a workstream rather
than a command.~~ Of the audit's corpus-wide counts, line 31 is the only one, and it is the one
that is wrong. Note that the audit's line 624 uses the same numeral 3,135 for `regrade.py`'s
13-file population, where it is **correct**.


---

## 29. Eleven further false column descriptions, found by asking a different question of a different population

**Confidence: MEASURED.** Source: `docs/audits/w1b-query-first-2026-08-28.md` (the W1B
query-first sweep). **Does NOT extend entry 19's table, and entry 19's 19 rows are not
renumbered.** Reasoning below.

**Why this is a new entry and not an addition to 19.** Entry 19 is scoped to one specific
extraction: **122 machine-checkable claims**, hand-selected by a session that could state each
as SQL, committed at `00aecb8`. This sweep's population is **not a superset or subset of that
one** — it is a different question over a different set: **every column a reference query
*actually depends on*** (114 distinct columns, 222 dependency pairs across 32 of 40 tables),
found by parsing all 49 reference queries rather than by reading `schema.md` and deciding what
looked checkable. The sweep states the difference plainly: *"the direction of the sweep is what
found them… `label.colour` is one clause away from `was_poured` in the same query and was never
tested, because nobody had written it down as a claim."* **Appending these to entry 19's table
would misrepresent 19's population as 133 rather than as two independent methodologies that
happen to overlap on two columns.**

**The overlap, stated so nothing is double-counted.** Of 13 FALSE verdicts among the 114
depended-on columns, **two reproduce existing entry-19 rows exactly** and are not new: C2
(`product_hierarchy_flat.level_2_type`, 1,092/1,092) and C4 (`visit_product_line.was_poured`,
26,145+19,798). **Eleven are new.**

### The eleven, one row per column, quote and row counts on both sides

| id | column, depended on by | quoted description | row counts | result-changing |
|---|---|---|---|---|
| F1 | `allocation_line.allocation_release_id` — T13 | *"All lines against one release share its fixed bottle ceiling."* | 118 releases carry lines; **109 breach the ceiling on allocated**, 85 on bottles physically shipped, by up to 13× | NO — T13's pinned release is 1 of 9 within its ceiling |
| F2 | `invoice_line.product_sku_id` — T09, T25, T26 | *"normally but not always the SKU that was originally ordered"* | 90,000 of 90,000 rows agree with the ordered SKU; **0 differ** | NO — description over-warns of a divergence that occurs nowhere |
| F3 | `label.colour` — B04, T04 | *"NOT_APPLICABLE for spirits"* | 134 NOT_APPLICABLE labels, **107 in non-spirit portfolios**; of 185 spirit labels, **158 carry a wine colour instead** | **YES — see entry 24 (T04) and below (B04)** |
| F4 | `party_contact_permission.is_latest_for_channel` — T40 | *"Y/N latest per channel"* | 1,322 flagged rows; **811 of 1,322 are the latest by `captured_date`, 511 are not** | **YES — see below (T40)** |
| F6 | `product_sku.is_active` — B03 | *"True while the SKU can be ordered"* | 869 order lines on inactive SKUs in the 30 days to the anchor, across 109 SKUs; 26 dated on the anchor itself | **YES — B03: 3,075 → 3,184 (+3.5%)** |
| F7 | `sales_organization.level_1_name` — T38 | *"matches the name held on the territory table"* | 17 level-1 nodes, **0 match** `territory.territory_name`; 62 rows, 0 match; 40 territories, 0 match | **YES — T38: 4 rows → 22** |
| F8 | `supply_forecast.sales_region_id` — T14, T33 | *"The same product is forecast separately per market"* | **0 of 373 SKUs** forecast in more than one region | NO — the correlated predicate is dead code (N7) |
| F9 | `tasting_event.actual_start_date` — T28, T29 | *"The day it actually ran"* | **all 105 CANCELLED events** carry an actual_start_date, with 0 attendees and 0 cost | **YES — T28: 44 → 52 (+18%)**; T29 not-result-changing (measure sums to 0 on the extra rows) |
| F10 | `territory.territory_id` — T11, T20 | *"Every visit, order and quota is credited to one of these"* | column exists on 0 of the 4 fact tables that hold visits or orders; **185 COMPLETED visits** unattributable by any route | NO — T11/T20's window and route (current-assignment table) avoid the 185 |
| F11 | `territory_assignment_current.is_current` — T01, T11, T20 | *"Stale rows are kept but flagged false"* | 62 rows, **62 true, 0 false, 0 with an end date** — no stale row exists to be flagged |  not independently tested — dependency is on the flag's truth, which holds vacuously |
| F12 | `territory_assignment_history.valid_from_date` — T02, T21, T22 | *"the pair the load logic uses to decide which row was live"* | of 38,742 COMPLETED visits, **2,696 return 2–3 "live" rows and 185 return none** — only 35,861 get the promised one; 10,301 territory-days held by two reps at once | **YES — T22: 2 reps returned, question asks for one, territory double-held all 90 days of the window** — T02/T21 not-result-changing |

**F5 and F13 are the two overlaps** (C2 → T26, C4 → T04) and are not re-listed; see entry 19
rows for their text and `docs/audits/w1-sweep-2026-08-26.md` §C.3/§C.2 for their consequences.

### `visit_activity.status` — recorded separately, NOT EXPRESSIBLE, both readings measured

**Not forced to FALSE.** Two readings of *"Only COMPLETED rows are visits that actually
happened"* give **opposite verdicts**, both testable:

- **Reading A — line tables corroborate: TRUE.** 0 of 6,258 non-COMPLETED visits carries any
  `visit_product_line` or `visit_topic_line` row.
- **Reading B — header counters contradict: FALSE.** 5,497 non-COMPLETED visits record
  `bottles_opened_count > 0` (22,016 bottles) and 4,736 record `new_listings_secured_count > 0`
  (9,501 listings), on columns whose own descriptions say *"during the visit"* / *"during this
  visit"*.

**The measured consequence, recorded despite the non-verdict, because it is the widest
dependency in the population (7 references) and six of seven move under reading B:**

| reference | committed | under reading B |
|---|---|---|
| T27 | 1,616 | 1,882 |
| T01 | 4,997 | 5,809 |
| T02 | 4,204 | 4,793 |
| T11 | 3,081 | 3,567 |
| T20 | 3,081 | 3,567 |
| R01 | 39 reps / 427 | 40 reps / 476 |
| T04 | 2,860 | 2,860 — unmoved, because `visit_product_line` has no rows at all for non-COMPLETED visits |

**Not adjudicated here — this is a non-verdict, not a finding, and no reference's committed
answer is affected by this entry alone** (T04's own exposure is via `was_poured` and `colour`,
recorded separately). Recorded so the size of what a future adjudication would move is on the
record before anyone adjudicates it.

### Six FALSE-but-not-result-changing — and in four of six the insulation is not the description being true

F1, F2, F8, F10 are unaffected on their references, and — **stated so the distinction is not
lost** — in **four of the six** not-result-changing cases the reason is a property of *how the
question happens to be asked*, not of the description being accurate:

- **T13 (F1):** insulated because its pinned release is 1 of 118, and 9 of 118 stay within the
  stated ceiling. A different pin would expose it.
- **T02 (F12):** insulated because its window (Q3 last year) excludes the 65 double-territory
  visits, which fall in Q1 2026.
- **T11/T20 (F10):** insulated because both route through `territory_assignment_current` rather
  than the history table.
- **T29 (F9):** insulated because the measure it sums is 0 on every affected row — the
  *insulation is a property of the aggregate, not of the filter*.

**F2 and F8 are the two where the description is simply over-cautious rather than the query
being lucky** — F2 warns of a divergence that occurs on 0 of 90,000 rows; F8's guarded term is
dead code because the guard condition never occurs.

**Not fixed here.** No description, generator, or reference query is edited. Disposition is
Option 1, unchanged from W1 and W1B alike: record, don't rebuild.

### Four movers, named separately from the two ground-truth-undecidable cases (T04, B04 — entries 24, 31) and one (T40 — entry 30)

**These four move under one defensible alternative reading each, rather than spanning a range
between several undecided readings.** Already present in the table above; named again here
compactly because the shape differs from entries 24/30/31 and should not be read as a fourth
instance of the same one:

| reference | question id | committed | alternative | delta |
|---|---|---|---|---|
| B03 | *"How many SKUs can we currently order?"* | **3,075** | 3,184 | +109 (+3.5%) |
| T28 | *"How many events did we run last month?"* | **44** | 52 | +8 (+18%) |
| T38 | *"…which region did each account-rep patch roll up into?"* | **4 rows** | 22 rows | 4→22, and 0 of the 4 committed "patch" names exist in `territory.territory_name` |
| T22 | *"Which rep held territory TER000000000009 during the first quarter of last year?"* | **2 reps returned** | 1 rep, under either of two tie-breaks | the question is singular; the territory is double-held on **90 of 90** days in the window |

### The residual — measured, not gestured at

| out of scope | count |
|---|---|
| column descriptions no reference query depends on | **670 of 784 (85.5%)** |
| table-level descriptions | 40 — one per table, none tested |
| table-level grain statements | 40 — none tested as such |
| join-edge prose | 103 — none tested |
| tables no reference touches at any column | 8 — `account_quarter_snapshot`, `account_territory_history`, `allocation_release`, `channel_target_plan`, `event_attendee`, `party_group`, `semester_engagement_plan`, `visit_topic_line` |

**By construction, the untested 670/40/40/103 cannot affect a published number** — a description
no reference depends on cannot change what a reference returns, whatever it says. This is
exactly why this sweep closes the **dependency question** (does a false description reach a
graded answer) and not the **corpus-accuracy question** (how much of `schema.md` is true). The
two are different questions with different populations; entry 19 and this entry both bound only
the first for their respective methodologies.

**Not a clean corpus, either.** Eleven new falses turned up in the 14.5% that happens to be
load-bearing — roughly one in ten of the columns actually tested. Nothing here licenses reading
the residual as more likely to be true; it licenses only the narrower claim that it cannot,
today, move a graded number.

### Method finding: the direction of the sweep is what found these

**Recorded in `docs/review_protocol.md` §6**, where the sibling lesson already lives
(`docs/parked_items.md` D41). This one is about *direction*, not *count*: the claim-first pass
that produced `was_poured` worked from an authored population — 122 claims one session could
state as SQL — and `label.colour` was never on that list, though it sits one clause away from
`was_poured` in T04's own WHERE clause. **An authored population is bounded by what someone
thought to write down; a population defined as "every column a reference query depends on" is
exhaustive over its own domain by construction.** The query-first direction is what surfaced it,
not a sharper reading of the same list.


---

## 30. T40's ground truth is not decidable from the corpus, and two errors partly cancel

**Routed from the W1B query-first sweep, §D.4** (`docs/audits/w1b-query-first-2026-08-28.md`).
**Confidence: MEASURED.**

**In my own words: T40's reference answer rests on a corpus sentence that is false against the
data, and the alternative reading is not merely bounded — it is computed, because the
substitution is constructible read-only.**

T40 asks *"How many accounts can we currently email?"* (`docs/gold_questions.md:437`). Its
reference filters `contact_channel='EMAIL' AND is_latest_for_channel = true AND
permission_state = 'GRANTED'`. The word *"currently"* is carried entirely by the flag, and
`party_contact_permission.is_latest_for_channel`'s description — *"Y/N latest per channel"* — is
false: tested against every date column on the table, the flagged row is the latest by
`captured_date` on only **811 of 1,322** rows; 511 are not.

| reading of "latest" | T40 returns |
|---|---|
| the flag, as committed | **486** |
| the genuinely latest EMAIL row per party, by `captured_date` | 457 |
| any GRANTED EMAIL row ever recorded | 558 |

**Spread: 101 accounts, 21% of the committed answer.**

**The mechanism is measured exactly, not merely bounded — a distinct hazard from a number that
is simply wrong.** Two errors partly cancel:

```
truly_latest_but_flag_false        : 235
flagged_but_not_truly_latest       : 235
truly_latest_GRANTED_missed_by_flag: 132     <- accounts we CAN email and T40 does not count
stale_GRANTED_counted_by_flag      : 161     <- accounts whose newest permission is not GRANTED, counted anyway
```

**486 is not the count of accounts that can currently be emailed under any reading of
"currently"** — it is 486 because 161 stale GRANTED rows are counted and 132 genuinely current
GRANTED rows are missed, and the two errors happen to land close together. A number that looks
stable because two errors offset is a different hazard from a number that is simply wrong: the
former gives no signal that anything is amiss, because nothing about 486 looks implausible on
its own.

**The committed reference is 486 and is NOT being changed.** What is undecidable is not what the
reference returns but which return is correct, because the corpus describes a flag that does not
do what it says.

**What would settle it.** A rebuild recomputing `is_latest_for_channel` correctly per
`(trade_party_id, contact_channel)` by `captured_date`, then re-running T40 against it. That
changes the content fingerprint. **Declined under Option 1.**

**Effect.** T40 is one of 49 answerable questions; a wrong ground truth moves any config's score
by at most 5 records of 245.

**Related.** `docs/eval_limitations.md` 29 (the full population), `docs/parked_items.md` D25
(still open).


---

## 31. B04's ground truth is not decidable from the corpus — same axis as T04's second finding

**Routed from the W1B query-first sweep, §D.3** (`docs/audits/w1b-query-first-2026-08-28.md`).
**Confidence: MEASURED.**

**In my own words: B04 shares its false filter column with T04's `colour` axis (entry 24), and
its spread is proportionally larger.**

B04 asks *"Which of our labels are red? Give me the label id and name."*
(`docs/gold_questions.md`, entry B04). Its reference filters `colour = 'RED'`. `label.colour`'s
description — *"NOT_APPLICABLE for spirits"* — is false: **107 of 134 NOT_APPLICABLE labels sit
in a non-spirit portfolio**, and conversely **158 of 185 spirit labels carry a wine colour
instead of NOT_APPLICABLE**. Neither direction of the claimed mapping holds.

| reading of `colour = 'NOT_APPLICABLE'` | B04 returns |
|---|---|
| `colour = 'RED'` — **the committed reference** | **354** |
| `RED` or (`NOT_APPLICABLE` and non-spirit portfolio) | 461 |
| `colour IN ('RED','NOT_APPLICABLE')` | 488 |

**Spread: 134 labels, 38% of the committed answer** — the widest spread, proportionally, of any
undecidable reference on record.

**The committed reference is 354 and is NOT being changed.**

**What would settle it.** The same rebuild that would settle T04's `colour` axis — enforcing
`NOT_APPLICABLE` to mean *"the product is a spirit"* — settles this too, since both references
depend on the same column. **Declined under Option 1.**

**Effect.** B04 is one of 49 answerable questions; a wrong ground truth moves any config's
score by at most 5 records of 245.

**Related.** `docs/eval_limitations.md` **24** (T04's matching axis on the same column),
**29** (the full population), `docs/parked_items.md` D25 (still open).


---

## 32. The harness failed for three days because a hand-edit was never fed back into its generator

**Routed from the documentation sweep, finding F1** (`docs/audits/doc-sweep-2026-08-29.md`).
**Confidence: MEASURED.**

**In my own words: `docs/gold_questions.md` is generated, `eval/test_harness.py` check [8]
exists specifically to catch hand-edits to it, and the check caught one — the "ground truth
caveat" lines added at `abddb2a` and `4ce2905` were written into the rendered document without
being added to `eval/gold_spec.py`, so `render()` never reproduced them.**

**The check did its job.** `eval/test_harness.py` compared `render()` against the file
byte-for-byte and exited **1** on every run since `abddb2a` (2026-08-27):

```
HARNESS VALIDATION: FAIL (1 problem(s))
  [8] stale: docs/gold_questions.md — run: python eval/gen_gold_questions.py
```

**CI runs this as a required step, and `make all` fails at the same point.** Three documents
published that the harness passes — two of them reader-facing — while this was red.

**Fixed by adding a `"caveat"` field to `eval/gold_spec.py`'s `PROSE` entries for T04, T40 and
B04, and one emission line in `eval/gen_gold_questions.py`.** `docs/gold_questions.md` is
**byte-identical before and after** — the fix makes the generator agree with the document, not
the other way round. `eval/test_harness.py` now exits **0**, 17/17. `make all` exits **0**.

**Why this happened.** The two commits that added the caveat lines were both prompts about a
*ground-truth annotation*, and neither asked whether the file receiving it had a generator. It
does, and it says so in its own header: *"Generated file — do not edit by hand… `eval/test_harness.py`
fails if this file is stale."* **The instruction that would have prevented this was already
published, in the file being edited, and was not read.**

**Not a defect in the check.** Check [8] is exactly the shape `docs/review_protocol.md` §6 asks
for — an assertion whose failing input was reachable and, on 2026-08-27, reached. It is recorded
here because the *consequence* — a required CI step red for three days with three documents
claiming otherwise — is a finding about this project's own process, not about the check.

---

## 33. C4 over the run logs — the mechanical clause is discharged; the private-project clause is bounded, not closed

**Source: `docs/audits/runlog-c4-2026-08-29.md`.** **MEASURED** for everything checked;
**REASONED** for the disposition. This entry records a **bounded negative**. It is not a
finding that the run logs are clean.

### What was checked

- **19 tracked `.jsonl` run files under `eval/runs/stage4/`, 3,817 records.** No run artifacts
  are tracked anywhere else in the repository (independently re-measured: `git ls-files` returns
  19 `.jsonl` files, all under that path, and zero elsewhere).
- **35-key record schema enumerated.** Free text a model produced is confined to **two** fields:
  `raw_response` (1,154,009 chars, present in all 3,817 records) and `reasoning_text` (2,348,016
  chars, 132 non-null records across 4 files). Every other key is a structured identifier, a
  digest, or a number — including the two most easily mistaken for prose: `retrieved_chunks` is a
  list of bare table-name strings (max 28 chars), and `rules_enabled` is a list of
  `[rule_name, id]` pairs, not rule text.
- **Mechanical pass over every record and every free-text field**: zero credentials, zero
  secrets, zero hosts, zero filesystem paths, zero emails. Pattern hits were resolved as false
  positives by word-boundary matching; the two survivors are ordinary English (*"no indication
  of the account type"*; the model inventing *"churn rate"* as a hypothetical example of an
  ill-defined metric while reasoning about D04, a market-share question).
- **The private-project pattern groups from the documentation sweep's C4**, applied to the same
  terms so the two passes are comparable: **zero.** The sweep's own C4 lists nine groups; this
  pass ran the vocabulary groups with word boundaries — a **stricter** filter than the sweep's
  substring pass, so the two hit-counts are not directly comparable and no headline comparison
  between them is valid without restating both methods.
- **Bounded read**: the longest 10 and a random 20 of each free-text field. Uniformly SQL
  exploration, refusals, or chain-of-thought about the wine schema. Nothing outside it.

### Two structural facts that bound the risk

**The prompt text is not stored.** Only `prompt_hash` and `rules_hash` — 64-hex digests — plus
table-name identifiers. The caller-supplied side, which is where a leaked phrase from a prompt
template would live, is **absent from these files by construction**. Anything a leak could
contain would have to originate in the model's own free-text output.

**The model's only input was the wine schema.** There is no channel by which private-project
material could reach its output.

### What was NOT checked, and why

- **102 of the 132 `reasoning_text` records — 1,607,314 characters, across the same four files**
  (`C0_slotB_reasoning.jsonl`, `C0_slotC_reasoning.jsonl`, `C4_slotC_glm-4.7.jsonl`,
  `C5b_slotC_glm-4.7.jsonl`) — **were not read in full.** The 30-record bounded read covered
  740,702 chars, 31.5% of the field by volume but only 23% by record count, because it took the
  ten single longest records.
- **The mechanical pass cannot discharge the private-project clause.** A product or client name
  that reads as ordinary English passes every pattern. Only a person who knows that vocabulary
  can settle it, and **no session in this project has seen it.** This is the same blind spot the
  documentation sweep named for the `.md` population; it is unchanged here.
- **Estimated at 1.5–2 hours** for such a person, plus 30–60 minutes to skim `raw_response`'s
  next-longest tier.

### The disposition, stated plainly

**The residual is accepted and recorded rather than closed.** The reasoning: the mechanical
clause is discharged; the private-project clause is bounded to 1.6M characters of model
reasoning with no plausible input path; and the 30 records already read, including the ten
longest, contain nothing outside the wine schema.

This is the same disposition taken for the **670 untested column descriptions** — an honest
bound rather than a clean bill. **A reader must not take this entry as evidence that the run
logs were found clean.** It says that one clause was settled by measurement, and the other was
bounded by argument and left open.
