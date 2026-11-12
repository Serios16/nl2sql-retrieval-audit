# Plan — a committed producer for the FIXED-QUESTION estimator

**Pass 1 of 2. DESIGN ONLY. No estimator code is written in this commit.** This file is
committed before the producer exists so the design can be reviewed against
`docs/review_protocol.md` §6 before any number is computed. Pass 2 is not started.

**The defect this addresses.** `docs/estimator_target.md` §1 makes FIXED-QUESTION the project
**default** and states *"an interval with no declared target is not publishable."* The default
estimator has **no committed producer**; the estimator it demotes, `clustered_ci()`, has one.
**MEASURED:** `grep -rniE "fixed.question|fixed_question" --include=*.py eval/ db/` returns
nothing. `docs/audits/w3-step1-2026-08-27.md` row **I2** records the producer as
*"**NONE** — audit `:212` only"*. `docs/review_exit_checklist.md` W3 box 2 requires every
published interval to have *"a named, committed producer"*, and cannot close while this holds.

---

## 1. The formula as the decision document states it

**Verbatim from `docs/estimator_target.md` §1, the FIXED-QUESTION row of the target table:**

> Σd_i ± 1.96·√( Σ_i Var_run(X_i) + Var_run(Y_i) )

**Verbatim from `docs/audits/audit-statistics-and-grader-2026-08-25.md` §2**, which is where the
target interval was computed, stated identically:

> `Σd_i ± 1.96·√(Σ_i Var_run(X_i)+Var_run(Y_i))`

Every quantity, and where it comes from in the run files:

| quantity | what it is | source |
|---|---|---|
| `i` | one **question**, the unit of the sum | the population rule in §3 below |
| `X_i` | passes out of the run count for question `i` under the **treatment** config (C5b) | `eval/runs/stage4/C5b_raw.jsonl`, graded by `orchestrator.grade_run(...)["results"]`, counting `outcome == "PASS"` — the same path `summary.py`'s `counts()` already uses |
| `Y_i` | passes out of the run count for question `i` under the **base** config (C4) | `eval/runs/stage4/C4_raw.jsonl`, same grading path |
| `d_i` | `X_i − Y_i`, the per-question delta in records | derived; identical to `summary.py`'s existing `d = [c[q] - b[q] for q in comp]` |
| `Σd_i` | the total, the interval's centre | derived; **−18** for C5b−C4 per the audit and `summary.py`'s current output |
| `Var_run(·)` | the **within-question** run-to-run variance, estimated per question | §2 below |
| `1.96` | the normal two-sided 95% multiplier | a constant, identical to `clustered_ci()`'s |
| `n_runs` | runs per question, **read from the run file**, never hardcoded as 5 | `{r["run_index"]}` in the records |

**What distinguishes it from `clustered_ci()`.** Same centre, different width. Clustered uses
`1.96·sd(d_i)·√n` — the spread of `d_i` **between** questions. Fixed-question uses the sum of
**within**-question run variances and never looks at between-question spread. The audit
decomposed the clustered width as **86.8% between-question / 13.2% run-to-run**; the
fixed-question interval keeps only the second component, which is why it is narrower.

## 2. The within-question variance estimator

**The producer will use `X(n−1 form) = X_i(n_runs − X_i)/(n_runs − 1)`, which at `n_runs = 5` is
exactly the audit's `X(5−X)/4`.** The audit names it in §2: *"unbiased within-question estimator
`X(5−X)/4` for `Var(Bin(5,p))`"*.

**Why that one and not another.** Reproduction is the entire point of this task. Any other
estimator — a plug-in `n·p̂(1−p̂) = X(5−X)/5`, an Agresti-Coull or add-one smoothed variant, a
bootstrap — **will not reproduce `[−27.4, −8.6]`**, and substituting one would silently replace
the published figure with a different one under the same name. The generalised `(n_runs − 1)`
denominator is written so the producer is not silently wrong if a config is ever run at a run
count other than 5; at 5 it is arithmetically identical to the audit's form.

**What happens at `X = 0` and `X = 5`, asked because the estimate is zero there.** Both endpoints
give `0·5/4 = 0` and `5·0/4 = 0`. **So a question with five identical outcomes contributes
nothing to the interval's width.**

**Is that intended behaviour or an artifact? It is both, and the plan states it rather than
resolving it.**

- **Intended, as unbiasedness:** `E[X(n−X)/(n−1)] = np(1−p)` exactly. At `p = 0` or `p = 1` the
  true `Var(Bin(5,p))` **is** zero, and the estimator returns the truth. It is the correct
  unbiased estimator and it is what the audit used.
- **Artifact, as behaviour on this benchmark:** the estimate is zero whenever the *observation*
  is degenerate, not only when the *parameter* is. A question with true `p = 0.03` returns
  `X = 0` about 86% of the time, and each such question contributes **exactly zero** width while
  its true run-to-run variance is `0.145`. **The fixed-question interval is therefore
  anti-conservative in proportion to how many questions sit at the extremes** — and this
  benchmark is dominated by them: `STATUS.md` records intersection-of-5 = 17 and union-of-5 = 32
  at C0, so roughly **34 of 49** questions are deterministic across five runs.

**This is a property of the published figure, not a defect the producer introduces**, and the
producer will carry it as a docstring statement rather than correcting it — correcting it would
change `[−27.4, −8.6]`. **Recorded here as the honest limitation of the number the project has
made its default.** Whether it should be the default is out of scope for this task and is not
argued either way here.

## 3. The population, by computable definition

**The rule, not the count:**

> `q` is in the population iff `q ∈ eval.stage5.metrics.ANSWERABLE` **and**
> `manifest[cfg]["entries"][q]["reference_complete"]` is true,
> where `manifest[cfg]` is the config's **own** frozen manifest.

This is the rule `eval/stage6/summary.py` already applies — `comp = [q for q in mm.ANSWERABLE
if man["entries"][q]["reference_complete"]]` — so the producer inherits the population from
committed code rather than restating it. **`38` is never encoded.**

**MEASURED at `b250191`, by evaluating the rule and not by trusting the audit's n:**

```
ANSWERABLE: 49
C5b reference_complete: 38
C4  reference_complete: 38
common: 38
sets identical: True
```

**A second condition the audit's n=38 silently depends on, made explicit.** `summary.py`
computes `d` over the **treatment's** complete set, and its output only warns
`if set(comp) != set(bcomp)`. For C5b−C4 the two sets are **identical**, so `Σd_i` is a
like-for-like comparison — but that is a measured fact about this pair, not a property of the
rule. **The producer will require `set(comp) == set(bcomp)` and RAISE otherwise**, because a
fixed-question interval over a set where the two configs' membership differs is comparing
different questions, which is the defect `STATUS.md`'s own headline table warns about
(*"C1's 49.1% beside C4's 51.1% is a comparison over different questions and means nothing"*).

**What happens if the rule selects a number other than 38 — it must fail visibly, never proceed
silently.** The producer takes an **expected population size as a required argument** and raises
if the rule selects a different one:

```
fixed_question_ci(cfg, base, expect_n)   ->   raises if len(comp) != expect_n
```

The caller passes `38` for C5b−C4 **as an assertion, not as the definition**. The definition is
the rule; `expect_n` is a tripwire that converts a silent population drift into a stopped run.
This is `docs/review_protocol.md` §6's fourth question and the equivalence audit's **"the 14"
that selected 31** — an observation encoded as a population, where the rule selected more and
nothing said so. Here the rule selects and the count only checks.

## 4. What input would make this fail?

**For the producer.** Named inputs on which it must raise or return a visibly wrong answer:

| input | required behaviour |
|---|---|
| the population rule selects a count `≠ expect_n` | **RAISE.** The tripwire in §3 |
| `set(comp) != set(bcomp)` | **RAISE.** Not a like-for-like comparison |
| any `X_i > n_runs` or `X_i < 0` | **RAISE.** A pass count outside its own denominator means the grading path is wrong |
| run count per question not uniform across questions | **RAISE.** `X(n−X)/(n−1)` has no single `n` otherwise |
| `n_runs < 2` | **RAISE.** `(n_runs − 1)` is the denominator; a single run cannot estimate a within-question variance at all |
| every question deterministic (`X_i ∈ {0, n}` and `Y_i ∈ {0, n}` for all `i`) | **Return a zero-width interval, and say so on its face.** Not an error — it is the honest output — but it must be visibly a point, not a silently narrow band |

**For every test proposed.** Each test is stated with the input that makes it fail, because a
test with no such input is the class `docs/eval_limitations.md` 18 tracks — **8 instances, 9
checks**, four of them written while fixing the previous one.

| test | what it asserts | **input that makes it FAIL** |
|---|---|---|
| **T1 — analytic hand case** | On a synthetic set of 4 questions with `X_i = 2, Y_i = 3` for all `i`: per-question `Var` sum is `2·3/4 + 3·2/4 = 3.0`, so `S = 12`, half-width `= 1.96·√12 = 6.7897`, interval `[−10.79, +2.79]` — computed by hand here, before the code exists | **Swapping the `(n−1)` denominator for `n`** — the plug-in estimator — gives per-question `2.4`, `S = 9.6`, half-width `6.073`, interval `[−10.07, +2.07]`. The test **discriminates `/4` from `/5`**, which is the single most likely implementation error |
| **T2 — planted population drift** | Feed a manifest fixture where the rule selects 37 while `expect_n = 38` | Passes only if the producer **raises**. A producer that proceeds and returns an interval over 37 fails this test |
| **T3 — planted non-identical sets** | `comp` and `bcomp` differing by one question | Passes only if the producer **raises** |
| **T4 — degenerate input** | All questions at `X_i = 0, Y_i = 0` | Width must be exactly `0.0`. A producer that returns any non-zero width has a variance floor it should not have |
| **T5 — out-of-range count** | One `X_i = 6` at `n_runs = 5` | Passes only if the producer **raises** |
| **T6 — reproduction** | The live C5b−C4 path returns the audit's interval within §5's tolerance | **Fails if the producer returns anything outside it**, and §5 governs what happens then |

**Negative control, per `CLAUDE.md`.** T2, T3 and T5 are themselves planted-violation runs, so
each is its own control. **T1 is the control on the arithmetic** and is the one that must be run
against a deliberately wrong denominator once, before any pass is trusted.

## 5. The reproduction target, and what happens if it misses

**Target: `[−27.4, −8.6]` on C5b − C4, `Σd_i = −18`, n = 38**, from
`docs/audits/audit-statistics-and-grader-2026-08-25.md` §2's comparison table and restated at
`docs/estimator_target.md` §3.

**Tolerance: ±0.05 on each endpoint.** Where it comes from: the audit publishes both endpoints
to **one decimal place**, so any producer agreeing to within half a unit in the last published
digit is reproducing the figure exactly as published. A tighter tolerance would test the audit's
rounding rather than the arithmetic; a looser one would admit a genuinely different number.

**A pre-commitment, derived before writing any code, so a miss cannot be argued away afterwards.**
The audit publishes its own intermediate: *"E[within-question run noise] 0.6053"*, the mean of
`Var_run(X_i) + Var_run(Y_i)` over the 38. The formula in §1 then requires the **sum**, which is
`38 × 0.6053 = 23.0014`, giving `1.96·√23.0014 = 9.40012` and `−18 ± 9.40012 =
[−27.4001, −8.5999]`. **That rounds to `[−27.4, −8.6]` — the published figure, to the digit,
by arithmetic alone with no run.** REASONED, not measured: it confirms that §1's formula read
together with §2's estimator and §3's population is arithmetically consistent with what the audit
published. **It does not confirm the producer will reproduce it**, because the producer must also
grade the run files correctly and select the population correctly.

**What I will do if it misses — stated before running anything, and the point is that I will not
close the gap by adjusting the producer.**

1. **Report the miss as a FINDING**, with both intervals printed side by side and the
   intermediate quantities (`Σd_i`, `n`, `Σ Var_run`, the half-width) beside the audit's
   `0.6053`, `−18` and `38`.
2. **Diagnose which side is wrong, and state that until measured it is unknown.** The candidates
   are: my grading path selects different `X_i`/`Y_i` than the audit's; my population differs;
   or **the audit's own arithmetic is wrong** — the third is live, since the audit's §2
   factorisation error is already on record as `docs/audits/ERRATA.md` **E8**, so its arithmetic
   has been wrong before in the same section.
3. **Change nothing in the producer to make the number match.** No constant, no denominator, no
   population tweak. If the producer is right and the audit is wrong, that is an erratum against
   the audit and a correction to six publication sites — a far larger act than this task, and one
   for a separate brief.
4. **The `Σd_i = −18` and `n = 38` intermediates are checked first**, because if either
   disagrees the fault is upstream of the estimator and the interval comparison is uninformative.

**Tuning the producer to hit `[−27.4, −8.6]` would make T6 a check that cannot fail**, which is
the exact class this repository has recorded eight times.

## 6. Scope of the call site

**Does this change `summary.py`'s output for existing invocations? YES, if the producer is wired
into `main()`** — `python3 eval/stage6/summary.py C5b C4` would gain a labelled fixed-question
line beside the existing clustered one. That is what `docs/estimator_target.md` §4 item 1 asks
for: *"`eval/stage6/summary.py` must emit both intervals, each labelled with its target. Today
it emits one, unlabelled."*

**Does any committed artifact depend on that output's current shape? MEASURED, two ways:**

- **Code:** nothing imports it. `grep -rn "stage6.summary\|stage6/summary\|from stage6 import
  summary" --include=*.py eval/` returns only the file itself; `grep -rln "clustered_ci"
  --include=*.py eval/` returns only `eval/stage6/summary.py`. `eval/stage6/test_stage6.py`
  contains no reference to `summary`. **No test asserts on its output.**
- **Committed evidence, by LINE NUMBER — and this is the binding constraint.** Four committed
  files cite this script by line: `docs/audits/audit-statistics-and-grader-2026-08-25.md`
  (`summary.py:43-49`, the printed `clustered_ci` body),
  `docs/audits/w3-step1-2026-08-27.md` (`:44-49`), `docs/audits/d46-sweep-2026-08-27.md`
  (`:43-49`, twice), `docs/parked_items.md` (`:43-49`), and
  `docs/validator_stage6_tick.md` (`:26-28`, the `THE_ELEVEN` block). **MEASURED: `sed -n
  '43,49p'` at `b250191` still returns the `clustered_ci` definition, so all of them currently
  resolve.**

  **Consequence for the design: new code goes BELOW `clustered_ci` (after line 50) and nothing
  is inserted above line 43.** Evidence under `docs/audits/` is never amended, so an insertion
  above line 43 would silently falsify four committed citations at once — the exact failure
  `CLAUDE.md`'s cite-by-heading-or-sha rule exists to prevent, inflicted on files that cannot be
  corrected. The new function is appended after the existing one, and the import block is not
  reordered.

**Open for review, deliberately not decided in pass 1:** whether the producer lives in
`summary.py` at all, or in its own module imported by it. `summary.py`'s own docstring warns
that editing a reporter's population *"would silently restate"* configs it was not scored on;
adding a function is not that, but a reviewer may prefer the estimator in
`eval/stage6/estimators.py` with `summary.py` importing it, which leaves `summary.py`'s
line numbering untouched entirely. **Recommendation: a separate module**, for exactly that
reason. Not implemented either way until reviewed.

**One dependency to verify in pass 2, flagged now:** `counts()` calls `orch.grade_run`, which
regrades from the run files and may require the built DuckDB at the recorded fingerprint. If so,
the producer is only reproducible on a machine with the database, which is a weaker
reproducibility claim than "committed code from committed data" and must be stated on the
number rather than discovered later. **Not yet measured.**

## 7. What this does not do

- **It does not declare a target on the 19 intervals.** `docs/audits/w3-step1-2026-08-27.md`
  inventories intervals with no declared target; this plan supplies a producer for one
  estimator and declares nothing on any published figure.
- **It does not touch any published number.** No interval, headline, table cell or verdict is
  edited in pass 1, and pass 2 as designed edits none either: it adds a producer and an output
  line, and if the producer disagrees with the audit that is reported as a finding, not applied.
- **It does not close any W3 box, and does not tick anything.** W3 box 2 requires *every*
  published interval to have a named committed producer; this addresses **one** estimator.
  The Wilson intervals and `report.py`'s docstring are recorded as producer-less in the same
  row and are untouched here. **A tick is not this session's to make in any case** — the session
  that does the work does not certify it.
- **It does not decide whether fixed-question should be the default.** §2's anti-conservatism
  note is recorded as a property of the published figure, not as an argument against the
  decision `docs/estimator_target.md` took.

## Confidence

**MEASURED:** the absence of any fixed-question producer in `eval/` and `db/`; the population
rule selecting 38/38 with identical sets at `b250191`; that no Python file imports `summary.py`
or asserts on its output; that `summary.py:43-49` currently resolves to `clustered_ci`; the five
committed line-number citations into this script; the formula text quoted in §1 from both source
files; the `X(5−X)/4` attribution and the `0.6053`/`86.8%`/`13.2%` decomposition, all quoted
from the audit's §2.

**REASONED:** the §5 pre-commitment arithmetic (`38 × 0.6053 → [−27.4001, −8.5999]`), which is
derived from the audit's published intermediates and not from a run; the §2 anti-conservatism
argument; the T1 hand-computed interval; the recommendation to put the estimator in its own
module.

**REPORTED, not confirmed here:** that the fixed-question interval appears in exactly **six**
publication sites — that is `w3-step1-2026-08-27.md` row I2's count at its own date, and the raw
string count at HEAD is higher across more files. Partitioning "publication site" from "evidence
quoting it" is the same partition this task is not scoped to make, so the figure is left as
reported rather than restated.

**ASSUMED:** that `orch.grade_run` reproduces the audit's `X_i` and `Y_i` exactly. Nothing here
has verified that the audit graded by the same path, and §5 item 4 exists because it might not.
