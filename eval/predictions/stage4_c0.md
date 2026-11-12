# Prediction — stage 4, config C0, model A

**Written and committed before any generation call is made.** No candidate SQL has been
generated at the time of writing; the only API interaction attempted was listing the model
catalogue for D-9, which was blocked by missing credentials (403).

Config: C0 — full `docs/schema.md` in the prompt, no retrieval. Model A:
`gemini-3.5-flash-lite`. 49 answerable questions, 5 runs.

---

## 1. Predicted C0 pass rate over the 49

**Point estimate: 26/49 ≈ 53%. Range: 18–33 (37%–67%).**

Reasoning, stated so it can be judged wrong for the right reason:

- The model gets the same corpus a prior blind session had, but not the same affordances. The
  blind session could **execute queries, inspect the data, cross-tabulate and iterate**; it
  used that repeatedly — checking whether group visits existed, cross-tabulating on-trade
  definitions, counting distinct values before committing. C0 is single-shot with no database
  access. That difference is the whole point of the comparison and I expect it to dominate.
- 8 BASELINE questions are single-table filters and should almost all pass. Call it 7–8.
- 3 RETRIEVAL_HARD questions are answerable from a full schema; R02 is easy, R01 and R03 are
  not. Call it 1–2.
- The 38 trap questions are where the score is decided. `eval_limitations.md` entry 7 records
  that **18 of 38 name the discriminator in the question text** ("actually shipped", "the patch
  the rep held at the time", "consensus forecast"). A careful reader of the schema should get a
  good share of those. The other 20 require noticing something the question does not point at.
  Call it 12–20 of 38.
- Two systematic risks that are not about understanding: the **output contract** (31 of 49
  references return a bare scalar, so an extra label column is a silent FAIL) and the **date
  convention** (a literal date fails the counterfactual and, at the primary anchor, resolves
  against a database not anchored to today). Both are stated as explicit rules, which is why my
  estimate is not lower — but rules stated are not rules followed, and a `-flash-lite` tier
  model is the most likely to drop a stated constraint under a 31k-token prompt.

The range is wide because I have never run this model and cannot verify it exists (D-9).

## 2. Predicted count of the 40 traps the baseline avoids unaided

**Point estimate: 16 of 40. Range: 10–24.**

38 traps have a TRAP question, trap 24 is covered by a DECLINE, trap 32 has no question. I am
predicting avoidance on the 38 that are directly gradeable, scaled to the 40 in the register.

The prior blind session avoided all 40 — but with execution, iteration and unlimited time. The
traps it called out as hardest to see without checking the data (the parent-visit structure,
whether reps ever change team, the `is_latest_for_channel` grain) were resolved by *querying*,
not by reading. C0 cannot do that. I expect the baseline to avoid the traps the question text
signposts and fall into most of the rest.

## 3. Do I expect retrieval to raise or lower this number?

**Lower, on the headline, and that is the interesting result.**

C0 is the ceiling for schema access: the model sees all 40 tables, all 784 columns and every
description. Retrieval can only ever show it a subset. Any question whose answer depends on a
table retrieval fails to surface gets worse, not better. The three RETRIEVAL_HARD questions
exist precisely because they name concepts (`venue_category`, `producer` reachable only by FK
expansion) that lexical search does not reach.

So my prediction is: **C0 ≥ retrieval on raw pass rate**, and the case for retrieval is made on
cost and latency (31k prompt tokens per call, identical every time), not accuracy. If retrieval
*beats* C0 on accuracy, the honest reading is that the full schema is too long for this model to
attend to reliably — a context-dilution finding, not a retrieval-quality finding, and it should
be reported that way rather than as "retrieval works".

The comparison that will actually matter is C0 vs retrieval on the **7 under-documented tables**
(`producer`, `portfolio`, `party_group`, `party_contact_permission`, `event_attendee`,
`allocation_release`, `visit_topic_line`), which exist so retrieval can be measured on tables
lexical matching cannot reach. C0 should do *better* there than any retrieval config, because
it does not have to find them.

---

## What would make this prediction wrong in an interesting way

- **Score above 33.** Then single-shot schema reading is closer to iterative exploration than I
  believe, and the traps are more signposted than `eval_limitations.md` entry 7 already admits.
- **Score below 18.** Then the failure is probably mechanical — output contract or date
  convention — not comprehension, and the per-outcome breakdown (`PASS_WRONG_SHAPE`,
  `FAIL_NO_SQL`, `REJECTED_NOT_SELECT`) will show it immediately. That would make the ablation
  of those two rules the most valuable next measurement, not retrieval.
- **High pass rate with high flip count across the 5 runs.** Then the number is sampling luck
  and the intersection-of-5 figure is the real baseline.
