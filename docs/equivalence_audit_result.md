# Equivalence audit — result and reading

**Owner of this claim**: this file owns the re-grade's numbers and the reading taken from
them. `docs/equivalence_rules.md` owns rule E1 and its derivation; it was committed at
`36c68fc`, before this run.

**MEASURED 2026-08-22** by `eval/audit/regrade.py` over **3,135 records in 13 committed run
files**. $0, read-only. No strict verdict was edited. No published headline number changes.

---

## 1. The branch fired

Both pre-registered assertions hold:

```
[SUPERSET] ok — every strict PASS still passes under adjudication
[REACH]    ok — every record that moved is T21, as predicted
```

**31 records changed outcome. All 31 are T21. 27 became PASS, 4 became PASS_WRONG_SHAPE.**

| config | strict T21 | newly passing under E1 |
|---|---|---|
| C0_raw (v1) | 0/5 | 5/5 |
| C0_raw_v2 | 0/5 | 5/5 |
| **C0_raw_v3** (the published baseline) | 0/5 | **5/5** |
| C0_raw_v4 | 0/5 | 4/5 |
| **C5a_raw** | 0/5 | **3/5** |
| **C5b_raw** | 0/5 | **5/5** |
| C1, C2, C4, C4R, C6, slot B, slot C | — | 0 |

Pre-registered decision rule: **≥ 3 newly passing in a single config. FIRES.**

---

## 2. The firing splits into two, and only one half is usable

A route diagnostic run beside the verdict — reported, enforcing nothing — asks whether each
newly-admitted candidate's temporal predicate evaluates to the instant the reference asks
about. T21 says "as of the start of May this year"; the reference resolves to **1 May 2026**
under the build anchor of 2026-07-24.

```
newly passing on the RIGHT instant :  9
newly passing on a WRONG instant   : 18   <- 1 July 2026, "the start of THIS month"
```

The same representative held territory `TER000000000009` on both dates, so a candidate that
misreads "the start of May" as "the start of this month" returns the right rep anyway. It also
names `territory_assignment_history`, `valid_from_date` and `valid_to_date`, so it **passes the
shape gate** — `harness.check_shape` asserts tables and columns and never date arithmetic
(`docs/eval_limitations.md` 13).

| | all admissions | right-instant only |
|---|---|---|
| **C0_raw_v3 (baseline)** | 5/5 | **0/5** |
| **C5a_raw** | 3/5 | **3/5** |
| **C5b_raw** | 5/5 | **5/5** |
| C0_raw_v2 | 5/5 | 1/5 |
| C0_raw (v1), C0_raw_v4 | 5/5, 4/5 | 0/5, 0/5 |

> **Caveat carried with the split (F7).** All **31** admitted candidates return
> byte-identical output on this build — `('Rep 9',)`, every one. The right-instant / wrong-instant
> split therefore grades **predicate text, not results**: nothing in the returned data
> distinguishes the two groups, and the distinction is only visible by reading each query's
> temporal expression. On a build whose anchor fell in May the two groups would be
> indistinguishable by any means, including this one.

**The unrestricted number is not usable.** Counting the wrong-instant admissions, T21 reaches
majority-pass at the C0 baseline, so the comparison is between a configuration and itself and
says nothing about any intervention.

**E1 was NOT amended to refuse them.** The defect was found in the output of the very run E1
gates, and a rule edited to fit an outcome it has already seen is not a rule. Both numbers are
reported; the amendment is a separate, later decision.

The C5 candidates are clean on inspection — reference table, reference window, reference
instant, shape gate satisfied, `Rep 9` returned:

```sql
SELECT f.full_name FROM territory_assignment_history h
JOIN field_representative f ON f.field_representative_id = h.field_representative_id
WHERE h.territory_id = 'TER000000000009'
  AND h.valid_from_date <= date_trunc('year', CURRENT_DATE) + INTERVAL '4 MONTH' ...
```

---

## 3. THE READING

**Stage 6's result is qualified, not overturned. Both sentences stand permanently.**

> **Under strict grading, none of the eleven moved.** That is how stage 6 was scored and it
> remains the scored result.
>
> **Under equivalence adjudication restricted to the correct temporal instant, T21 moved —
> C5-a 3/5 and C5-b 5/5, against 0/5 at the C0 baseline — and strict grading concealed it.**

Three things follow, and no more than three.

**(a) The exemplars did something, and it is the first time anything did.** Five prompt-side
interventions were measured against the eleven and the project's standing claim was that none
moved any of them. On the right-instant reading that claim is false for exactly one question
under exactly one intervention.

> **C5 is the only config where the correct-instant form reaches MAJORITY-pass** — C5-a 3/5,
> C5-b 5/5, against **0/5 at C0_raw_v3**.

**An earlier version of this paragraph said C5 was the only config where the correct-instant
form appears *at all*. That was false, and refuted by this audit's own strict column.** The
form appears at C0_raw_v2, slot B, C1, C4, C4R and C6 — and **C4R run 3 is a strict `PASS` at
1 May on the reference route**, the single strict pass T21 already had. The sentence survived
only because it was written from the list of *newly admitted* records, which excludes C4R run 3
for the reason that it had already passed. **A claim of uniqueness that holds only under a
filter excluding a candidate because it passed is not a claim about the world.** Recorded
rather than quietly corrected: the filter was mine, the refuting column was in the same file.

**(a-ii) What the exemplars actually changed — and it cuts both ways.**

> **The exemplars changed the query, not the rendering.** All five C5-b candidates reach
> `territory_assignment_history` through the **`valid_*` half-open window at 1 May** —
> `valid_from_date <= X AND X < valid_to_date` — which is **EX1's taught idiom**, verbatim in
> form. C4's five candidates use `is_current` (2) or `effective_*` (3) and **not one uses
> `valid_*`**. The exemplar corpus taught the temporal route and the model took it.
>
> **AND no exemplar projects a surrogate id.** All six project human-facing attributes —
> EX1 `territory_code` (not `territory_id`), EX2 `day_of_week_name`, EX3 `sku_code`,
> EX4 `level_3_name`, EX6 `event_type`; EX5 projects a bare measure. **The same corpus that
> taught the right route taught the rendering that strict grading punishes.**

Both sentences hold together and neither is usable alone. Read only the first, and C5 looks
like an unqualified success the grader missed. Read only the second, and the exemplars look
like the cause of a scoring loss. What happened is that one corpus did both: it moved five
candidates onto the correct temporal route *and* onto a projection the comparator scores as
wrong. The gain and the concealment have the same source.

**(b) It is one question, and the honest size of it is one question.** T21 is a single member
of eleven, recovered under a rule that reaches exactly one question of forty-nine. Stage 6's
accuracy numbers do not move — C5-a 33.9%, C5-b 32.7%, both still far below C0's 48.6%. The
finding is that the *falsifier* was answering the wrong question, not that C5 was a good
configuration. A config that loses fifteen points of accuracy and recovers one concealed
question is still a config that loses fifteen points.

**(c) E1 corrects a question underspecification, NOT a grader defect.** This is the audit's
actual product, and the earlier framing of it was wrong.

> T21 asks *"Who's responsible for territory TER000000000009 as of the start of May this
> year?"* and **never says which attribute to return.** Seventeen questions were amended at v2
> to state what identifies each row — that amendment is what moved C0 from 31.4% to 46.1% —
> and **T21 was missed by it.** Every other entity question in the set names its output
> attribute; T21 alone does not, which is exactly why rule E1's trigger reaches one question
> of forty-nine.

`harness.normalize` behaved correctly throughout: it compared the values it was given, and the
question never established which values were correct. **This is the stage-4 underspecification
class recurring, found two stages later by a different route** — not a new defect in the
grader. See `docs/eval_limitations.md` entry 15. `harness.normalize` discards column names and
compares cell values, so `Rep 9` and `FR000000000009` are different answers to a question that
asked "who" and named no form. The comparator is not at fault for that; the question is.

**What the reading does NOT license.**

- **No retro-scoring.** The corrected falsifier criterion (`docs/build_map.md`, "Falsifier
  criterion — corrected form") requires majority-pass under the config AND not under C0. It
  was adopted *after* stages 5 and 6 closed, and **they are not rescored against it.** Scoring
  a closed stage against a later criterion is the defect pre-registration exists to prevent.
- **No claim that C5 works.** One question is not an accuracy result, and the arms remain
  indistinguishable from each other on every aggregate this project has computed —
  **"indistinguishable" meaning below this design's resolution, not shown to be the same.** The
  detection floor is **10–12 questions — 20 to 24 percentage points — at 80% power**
  (`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1; the governing rule is `STATUS.md`
  §"How to read an interval or a null in this repository"), **computed at n=49 pairs while the
  arms are compared on their common 34 questions, so it is indicative here and not exact.**
- **No claim about the other ten.** R03, T02, T08, T12, T20, T26, T31, T33, T38 and T40 are
  untouched by E1 and unmoved by anything. T26's failure has a corpus cause
  (`docs/eval_limitations.md` 14); T12 and T26 produce a right result under no config at all.
- **No amendment to E1**, for the reason in §2.

---

## 4. What this disturbs, and what it leaves alone

**Leaves alone.** No published headline moves: C0 48.6%, C1 33.1%, C2 34.7%, C4 39.6%,
C5-a 33.9%, C5-b 32.7%. Strict verdicts are untouched and remain the reported ones. No config
was rerun. Stages 5 and 6 stay closed and stay scored as they were.

**Disturbs.** Three decisions were taken in consequence, each recorded where it belongs:

1. **The falsifier criterion is corrected** to a differential form —
   `docs/build_map.md`, "Falsifier criterion — corrected form, adopted 2026-08-22".
2. **Stage 6's claim is qualified, not replaced** — both sentences carried together at
   `docs/build_map.md`'s stage-6 conclusion.
3. **T21 stays in the eleven**, with a footnote that it is *reachable* where T12 and T26 are
   not — `docs/build_map.md`, "Stage 6's falsifier population".

---

## 5. Two defects found while running it

**The shape gate cannot see date arithmetic.** `docs/eval_limitations.md` entry 13. Measured on
T21: 18 of 27 new passes answer the wrong instant and satisfy the gate anyway.

**The audit's own re-grade executed unextracted text.** `orchestrator.to_candidate` hands the
raw response over in its `sql` field **on purpose** — its docstring says extraction belongs to
`harness.extract_sql`, and `harness._as_candidate` duly calls it. `regrade.py` executed that
field directly, so any response whose SQL still sat inside a ```` ```sql ```` fence failed to
run and was silently not adjudicated.

**This was first reported as a defect in `to_candidate`. That was wrong** — `to_candidate` is
correct and the caller was not. Fixed in `regrade.py`; the first run's figures were 24 moved /
23 passing / 15 wrong-instant and are superseded by the 31 / 27 / 18 above. The correction
raised C5-b from 4/5 to **5/5** and did not change which branch fired.
