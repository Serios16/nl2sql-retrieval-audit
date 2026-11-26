Working notes from the build. Kept because saved results cite this file. It mentions internal documents that are not in this repository.

# The reasoning traces — what the models actually deliberated

**Owner of this claim.** This file owns the never-mentioned / considered-rejected /
chosen-then-lost split. Nothing else asserts it.

**MEASURED 2026-08-23.** Eleven questions × two reasoning slots = **22 traces**, one run each,
C0 configuration. `gemini-3.6-flash` and `glm-4.7`, both verified in the live catalogue **and**
by a real call before the run. **$1.28** (slot B $1.024, slot C $0.252), against a $1.30
estimate. Traces committed at `eval/runs/stage4/C0_slot{B,C}_reasoning.jsonl` — whitelisted in
`.gitignore` because they are the sole evidence for this finding and are not regenerable.

Capture rate **22/22**. Slot B traces 1,838–4,052 chars (median 2,776); slot C 11,140–40,121
(median 25,842). Prior slot runs billed for **199,767 + 190,812 thinking tokens and kept none
of the content** — this is the evidence nobody had ever read.

---

## The counts

The "discriminator" is the single edit that would make each candidate correct, taken from
`docs/validator_deep_dive.md` §5, which measured those distances by executing the edited query.

| class | n of 22 | what it means |
|---|---|---|
| **NEVER-MENTIONED** | **6** | the correct discriminator never appears in the trace |
| **CONSIDERED-REJECTED** | **7** | it appears and the model argues out of it |
| **CHOSEN-THEN-LOST** | **2** | correct in the reasoning, different in the SQL |
| *discriminator right, failed elsewhere* | *4* | *the named edit was reached and kept; the failure is a different one* |
| *inconclusive* | *2* | *T38 — its discriminator is "a different table", too vague to adjudicate from the trace* |
| *passed* | *1* | *R03 at slot B* |

**The three categories the measurement was commissioned over do not exhaust the data.** Four
observations have the model reaching and keeping the right discriminator and failing anyway,
and two cannot be adjudicated because the discriminator was never pinned precisely enough.
Both are reported rather than folded into a neighbouring class.

**The split that matters: knowledge-absent 6, knowledge-outweighed 9.** Counting only the
21 failures, the correct discriminator was **present in the model's deliberation in 9 cases
and absent in 6** — and in 4 more it was present, correct, and retained. **In two-thirds of the
failures the model was not missing the knowledge.**

---

## NEVER-MENTIONED (6)

`T02` (B, C) · `T12` (B, C) · `T26` (B) · `T40` (B)

**T40, slot B — the model reads the column and gets nothing from it.** It quotes the corpus
back verbatim and stops:

> "We have `contact_channel — VARCHAR(20) — Channel code`, `permission_state — VARCHAR(20) —
> State code`. Now, the quality of descriptions in the schema is something I need to keep in
> mind, and that it 'deliberately varies'."

The enum value `GRANTED` is not in the corpus and the model never invents it. This is the
genuine knowledge-absent case: the deliberation is competent and the fact is missing.

**T12** — neither `supplier_value_reporting` nor `raw_bottle_count` is weighed at either slot.
The choice of measure column, which is what T12 turns on, is never posed as a question.

---

## CONSIDERED-REJECTED (7)

`T08` (B, C) · `T21` (B, C) · `T33` (B) · `T40` (C) · `R03` (C)

**T33, slot B — the corpus argues the model into the wrong filter.** This is the clearest turn
in the whole set:

> "Then the crucial column `confidence_band`: 'How firm the forecast is: HIGH, MEDIUM, LOW.
> Low-confidence rows are not committed to accounts.' **Bingo!** 'Count on' *has* to relate to
> the certainty of this forecast … That must mean I should filter for `confidence_band =
> 'HIGH'`."

The correct query applies **no** confidence filter. The model did not miss the column; it read
the column's description and reasoned from it to the wrong answer. **Slot C, given the same
corpus, did not apply the filter — and still failed.**

**T21, slot B — the rendering is a deliberate choice, not a slip:**

> "Since the prompt asks for 'who's responsible,' I can use `fr.full_name`. The prompt is
> specific about returning only the value and no extra labeling, so that's what I'll do."

The model reasoned from the question text to `full_name`, which is exactly what
`docs/eval_limitations.md` 15 says the question licenses. Rule E1 was derived from the same
observation independently.

**T08, slot B — the population question is posed and answered wrongly:**

> "The question is whether 'every rep' means *all* reps in `field_representative` or an active
> set. Given the prompt, I'm going to assume all … there's a specific `representative_code`
> convention for unfilled positions, but the directions suggest to include all."

It also gets `LEFT JOIN` right — the join was never the problem.

**T40, slot C — the model states the gap explicitly:**

> "`permission_state`: usually things like 'GRANTED' or 'OPTED_IN'? **The schema doesn't list
> the specific codes** for `permission_state` or `permission_type` … (unlike `trade_party.status`)."

It names the right value as a guess, notes the corpus withholds it, and hedges. **The same
question is NEVER-MENTIONED at slot B and CONSIDERED-REJECTED at slot C** — the class is a
property of the trace, not of the question.

**R03, slot C — assumes the missing literal away:**

> "I might need to check if there's a specific provider name, but usually, in these schemas, if
> it's not specified, we assume the available data represents the panel data or sum up all."

---

## CHOSEN-THEN-LOST (2)

**T26, slot C.** The trace finds the right route and the SQL abandons it:

> "`invoice_line` has `invoiced_bottles`, `invoiced_cases`, and `net_sales_amount`." …
> "**'Net of returns'**: The `invoice_line` table has a column `is_credit_note`. Returns are
> typically credit notes."

The final SQL sums `net_sales_amount` and never references `is_credit_note`. Compare slot B on
the same question, which never reaches `invoiced_bottles` at all and states the corpus sentence
as its reason:

> "I'll be using `net_sales_amount`, as this column already accounts for discounts and,
> critically, credit notes which handle returns, meaning I don't need to apply extra filters."

That is `docs/eval_limitations.md` **entry 14** caught in the act: the corpus sentence
"`net_sales_amount` … is what the business normally means by sales" is doing the damage, and
the trace says so in the model's own words.

**T20, slot C.** The trace reads the register and draws the right conclusion:

> "ACR for account-rep territories and AMB for ambassador territories. If the question implies
> 'Account Representative', then `level_3_name` is definitely the district."

The final SQL contains **no ACR filter**. Slot B, on the same question, reached the same
conclusion — "Now it clicks! … That means filtering on `territory_code LIKE 'ACR%'`" — **kept
it in the SQL, and still failed.**

---

## What this does to the knowledge-shaped diagnosis

The project's standing claim is that the eleven fail for want of knowledge, and that three
models across two labs failing the same questions with the whole schema present is evidence of
it.

**The traces do not support that reading for most of the population.** Six of 21 failures show
a missing fact. Nine show the model reaching the discriminator and arguing out of it or
dropping it. Four show it reaching the discriminator, keeping it, and failing on something
else entirely.

Two further things the traces establish that no pass/fail column could:

- **The corpus is an active cause, not a passive gap.** T33's "Bingo!" and T26's
  `net_sales_amount` sentence are the model being led to the wrong answer by text the corpus
  asserts. `docs/eval_limitations.md` 14 recorded the outcome; this records the mechanism.
- **The class is not a property of the question.** T40 is knowledge-absent at slot B and
  knowledge-outweighed at slot C. T33's filter is applied at slot B and not at slot C, and both
  fail. A per-question label would be wrong; the unit is the trace.

**Limitation, stated.** One run per question per slot — 22 observations, no dispersion. These
are single draws from samplers with measured run-to-run variance elsewhere in this project, so
the counts are indicative of the split and are not estimates of a rate. A second run each would
cost the same $1.28 and is not proposed here.
