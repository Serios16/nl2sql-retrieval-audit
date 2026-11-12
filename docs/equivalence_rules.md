# Equivalence rules for re-grading recorded runs

**Owner of this claim**: this file owns rule E1 and its derivation. Nothing else asserts what
E1 says; everywhere else points here.

**Status**: rules committed 2026-08-22, BEFORE the re-grade they gate. No verdict has been
re-graded at the time of this commit. The strict verdicts are never edited — the re-grade adds
a second column and both are reported permanently.

---

## Why a re-grade at all

Stage 5 and stage 6 report a negative result: five prompt-side interventions, none moved any
of the eleven. That result is only as good as the grading grain underneath it. If the grader
counts a right answer wrong because it rendered an entity differently from the reference, part
of the negative result is the grader, not the model.

This audit measures how much. It is $0 and read-only.

---

## Provenance — the audit's premise inverted under verification

Two corrections, recorded here because the rule below was derived from the corrected facts and
would have been derived differently from the originals.

### 1. The motivating fact was wrong, and the correction changed the rule

The audit was commissioned on the observation that **ten T21 records return the reference
result and are not credited**. That is true, and they are all **correctly rejected**. Measured:

| route | n | why the rejection is right |
|---|---|---|
| `territory_assignment_current` + `is_current = TRUE` | 6 | answers "as of now"; the question says "as of the start of May" |
| `effective_start_date` / `effective_end_date` | 4 | disagrees with `valid_*` on **290 of 312 rows** — the agreement here is coincidence |

`PASS_WRONG_SHAPE` is doing exactly its job on all ten: right number, wrong reason.

**The genuine grain casualty is a different set: the 14 records that return `Rep 9`** — the
same representative named rather than keyed — over the reference's own table and the
reference's own window. Three further records return `Rep 9` by a bad route and stay rejected.

Had the rule been derived from the original premise it would have licensed alternate date
windows, which the 290/312 measurement shows is false. **The premise inverted, and E1 is
derived from the corrected fact.**

### 2. "517" was derived after all — the plan's claim to the contrary was the error

The commissioning instruction gave the population as 517. The audit plan reported that no
natural definition yields it and proposed 3,135. **The plan was wrong**: 517 is
`docs/validator_deep_dive.md`'s evidence base — the eleven across the eleven generating logs
it names, **47 question-runs per question × 11 = 517**, and it reproduces exactly. The plan's
author had not read `cdecd9c`, the commit that landed that file.

```
C0_raw 55 · C0_raw_v3 55 · C1 55 · C2 55 · C4 55 · C4R 55 · C5a 55 · C5b 55 · C6 55
    + C0_slotB 11 + C0_slotC 11   =  517
```

The two figures answer different questions and neither is an error: **517** is the eleven over
every generating run; **3,135** is every committed record. This audit adopts **3,135** and
reports the eleven separately. Recorded as a builder error found by the reviewer's figure
surviving a check, not as a reviewer error.

---

## Rule E1 — entity identifier substitution

> **Trigger.** The question asks for an entity (`who`, `whose`, `which …`) **and does not name
> the attribute it wants that entity rendered as**. Any question naming `id`, `name`, `code`
> or their plurals is excluded: there the reference's rendering is the question's rendering
> and there is nothing to adjudicate.
>
> **Adjudication.** The candidate result is equivalent to the reference when both are
> single-column, have the same row count, the reference values are distinct, and a
> **bijection** carries the reference values onto the candidate values, witnessed by the
> **primary key and a non-key column of one table** — i.e. the candidate named the same
> entities by an attribute *of those entities*.
>
> **The shape gate is untouched and runs first.** E1 relaxes result comparison only.

### Reach, measured against all 49 before any re-grade

Eight questions carry an entity interrogative. **Seven name their output attribute. E1 selects
exactly one: T21.**

```
T21   Who's responsible for territory TER000000000009 as of the start of May this year?

excluded by the trigger:
B02  ... Give me the producer id and name.        T08  ... Give me the rep id and the visit count.
B04  ... Give me the label id and name.           T22  ... Give me the rep id.
R03  ... on the panel provider's data.            T38  ... Give me the patch name and the region name.
T03  ... Give me the account id and the territory id.
```

That reach is a property of how the question set was written — it is unusually careful about
pinning output form — not a threshold chosen to reach a wanted answer. A third party applying
the trigger blind to the 49 gets the same one question.

### The non-key guard, and why it is the rule's load-bearing part

The witness column must be a **non-key** column of the entity's own table. Without it,
`field_representative.line_manager_representative_id` sits on the same row and would witness a
candidate that returned **a different person**. Demonstrated by mutation: with the guard
removed, a candidate returning `FR000000000002` for a reference of `FR000000000009` is
admitted. `test_equivalence.py` [5] is that case.

### E1 cannot flip a passing question

E1 only admits equivalences; it removes none, and it runs after the shape gate. So the
adjudicated pass set is a **superset** of the strict pass set **by construction**.

This is REASONED, and it is not left as an argument: the re-grade **asserts** the superset
property, and asserts that no question other than T21 moves. Either violation is an error that
voids the run, not a result.

---

## Rules considered and rejected

| candidate rule | rejected because |
|---|---|
| accept alternate date-window columns (`effective_*` for `valid_*`) | **measured false** — they disagree on 290 of 312 rows |
| accept `is_current` for a point-in-time question | contradicts the question's own "as of" clause |
| accept extra projected columns | the question text pins the output list; an over-answer is not the answer asked for |
| relax numeric precision | already normalised to 2dp; widening a tolerance to pass a check is forbidden by `CLAUDE.md` |
| forgive column naming / ordering | no-op — `harness.normalize` is already order- and name-independent |

---

## Pre-registration

Committed with this file, before the re-grade.

**Prediction of reach.** E1 can affect **T21 and no member of the eleven besides T21**. If the
re-grade moves anything else, the rule was misapplied and the run is void.

**The decision rule.** The 14 records sit across some set of configs. Their per-config
distribution has **not been computed at the time of this commit** — computing it first would
mean choosing the rule knowing its verdict.

- **BRANCH FIRES — ≥ 3 of the 14 in a single config.** T21 reaches majority-pass in that
  config under adjudication, and T21 is a member of the eleven. The stage 5–6 negative result
  is then **in part a grading-grain artifact**, stated with the config named, in
  `docs/eval_limitations.md` and beside stage 6's headline. Published headline numbers do not
  change; the adjudicated column carries it.
- **BRANCH DOES NOT FIRE — ≤ 2 in every config.** The grain is real, costs 14 records, and
  changes no conclusion. The negative result survives its strongest available challenge.

**Out of scope.** No reference, question or published number changes. No config is rerun. The
falsifier population is untouched until the adjudication lands.
