Working notes from the build. Kept because saved results cite this file. It mentions internal documents that are not in this repository.

# Build map

> **How to read a null or an interval in this file:** the rule governing both — which sentences
> carry a minimum detectable effect, which are excluded and why, and what inferential target each
> interval declares — is published once at `STATUS.md`, §"How to read an interval or a null in
> this repository", and **governs this file too**.

How this project is built, in what order, and why that order.

Two numbering schemes run alongside each other and they are not the same thing:
**stages** are units of work; **configs** are the rows of the evaluation matrix.

---

## Stages

| # | Stage | Produces | State |
|---|---|---|---|
| 1 | Schema corpus | 40 tables, 784 columns, 103 joins, 40 documented traps | closed |
| 2 | Database + generator | 688k rows, deterministic per (versions, numpy dispatch), 86 data assertions | closed |
| 3 | Evaluation harness | 55 questions, 49 reference queries, execution-based grading | closed |
| 4 | No-retrieval baseline | **C0** — the number every later component must beat | closed |
| 5 | Retrieval | **C1–C4** | next |
| 6 | SQL exemplars | **C5**, and **C6** verification loop | |
| 7 | Streamlit + Docker + HF Spaces | the public demo | |
| 8 | Thin LangGraph layer | the same graph, framework-expressed | |

Data and evaluation precede retrieval deliberately. Building a pipeline before an
executing evaluation exists means measuring a proxy that does not track the goal.

---

## The evaluation matrix

Each config is justified against the row above it, never against zero.

| Config | Stage | Adds | Compared against | What it answers |
|---|---|---|---|---|
| **C0** | 4 | full schema in the prompt, no retrieval | — | the baseline |
| **C1** | 5 | table retrieval — BM25 + dense vectors, fused with RRF | C0 | can we find the right tables at all? |
| **C2** | 5 | column retrieval within the selected tables | C1 | 784 columns is where the tokens are — does narrowing help? |
| **C3** | 5 | FK graph expansion, **gated on a sufficiency check** | C2 | can we reach tables lexical search cannot see? |
| **C4** | 5 | cross-encoder rerank | C3 | when expansion over-fetches, can we cut the noise? |
| **C5** | 6 | SQL exemplars | C4 | does a worked example fix measure selection? |
| **C6** | 6 | answer verification loop | C5 | does a second pass catch anything execution does not? |

### C3 is a gate, not an always-on step

Retrieve, then classify sufficiency — `CAN_ANSWER`, `PARTIAL`, `NO_MATCH`:

- `CAN_ANSWER` → generate
- `PARTIAL` → expand along foreign keys, then generate
- `NO_MATCH` → decline

The classifier has ground truth already: 6 questions should return `NO_MATCH`, 49
should not. Its accuracy is reported separately from the pass rate. `PARTIAL` is the
interesting label — `producer` and `portfolio` are deliberately under-documented and
invisible to lexical search, so a question about producers should land there and
trigger expansion.

#### The gate constraint — structure only, never the model's explanation

**Measured at C1, 2026-08-06.** The two halves of a refusal do not have the same standing,
and C3's design has to split them.

**The refusal SIGNAL is directionally valid.** Across C1's 245 answerable records, the
refusal rate was **43.8% where the retrieved set was missing a reference table** against
**10.9% where it was complete** — a **4.0x concentration** on genuine insufficiency. The
model does detect, more often than not, that it has been handed too little.

**The refusal TEXT is unreliable on both sides.** Measured on four refusals checked against
the schema and the reference:

> **T08** (references complete — everything needed was in context):
> *"CANNOT ANSWER The field_representative table is missing from the schema, so
> representatives who have done nothing cannot be listed."*
> **A fabricated requirement.** The reference drives from `quarterly_target_plan` LEFT JOIN
> `rep_quarter_summary`, both retrieved. `field_representative` is not needed at all.

> **B01** (references incomplete — `trade_party` was not retrieved):
> *"CANNOT ANSWER The trade_party table is missing a column that explicitly identifies trade
> channel or business type to distinguish wholesalers from other trade parties."*
> **A fabricated fact about a table it could not see.** `trade_party` was never in context;
> the model asserted the contents of an absent block. Right action, invented reason.

So the model is a usable *detector* and an unusable *witness*. It refuses in roughly the
right places and explains itself wrongly in both directions — inventing a dependency it does
not have, and describing a table it was never shown.

> **Constraint on C3, from measurement:** the sufficiency check operates on
> **retrieved-set structure only** — which tables are present, which the reference or the FK
> graph says are reachable, what the ranking scored. **It never parses a model explanation**,
> and no `CAN_ANSWER` / `PARTIAL` / `NO_MATCH` label may be derived from refusal text. A gate
> built on the explanation inherits the fabrication; a gate built on the structure inherits
> only the retrieval's own error, which is separately measured.

One caution carried over from stage 4: at C0 the model declined **31 answerable questions
pooled across v1's five runs** — per run 6/7/7/6/5 of 49 — and **0** across all five runs of
v3, on the same 49 questions, with only the question wording changed. (The 31 is a pooled
total, not a single run; it read as a per-run figure and did not mean one.) A decline path is
that sensitive to phrasing, so
the classifier's error should be reported in both directions — questions wrongly
declined matter more than questions wrongly answered, because a wrong decline scores
zero and looks like caution.

### The false-refusal metric — reported per config, every run

`harness.grade_one` gives a refused **answerable** question and an answered **DECLINE**
question the same outcome, `DECLINE_INCORRECT`, separated only by a `reason` string. Pooled,
the two cancel: a configuration can trade one for the other while the bucket total barely
moves. `eval/stage4/report.py` now prints them apart, on every report:

```
false refusals (answerable, refused): N of 245   per run [...]
```

Derived from the question's category and the outcome, never from the reason text.
Recomputed baselines, from the committed logs:

| run | false refusals | per run | questions |
|---|---|---|---|
| v1 (`C0_raw.jsonl`) | 31 of 245 | 6/7/7/6/5 | pooled across five runs |
| v2 (`C0_raw_v2.jsonl`) | 4 of 245 | — | R03, T25, T31 |
| **v3 (frozen baseline)** | **0 of 245** | 0/0/0/0/0 | — |
| v4 (`C0_raw_v4.jsonl`) | **128 of 245** | 29/25/23/23/28 | 36 distinct |
| slot B (`gemini-3.6-flash`) | 1 of 49 | 1 | B06 |
| slot C (`glm-4.7`) | 0 of 49 | 0 | — |

**v4 is why this is watched.** One prompt rule was rewritten — nothing else changed, same
questions, same corpus, same model — and false refusals went from **0 to 128 of 245** while
the *decline* metric improved from 2.4 to 4.4 of 6. A reader watching the decline metric
alone would have recorded that change as an improvement. The answerable rate fell 19 points.

Guarded by `eval/stage4/test_stage4.py` [14]: a synthetic run with one refused answerable
record and one answered DECLINE record must report `false_refusals == 1` — both grade
`DECLINE_INCORRECT`, and the probe asserts they separate.

### C6 is predicted to buy little, and is measured anyway

> **Warning carried from the standing finding on sufficiency doubt.** Four measurements now
> show that anything raising the model's doubt about whether it has enough information costs
> answerable questions: the v4 rule rewrite (0→128 false refusals of 245), C1's context change
> (0→53 of 245), slot B's reasoning model (0→1 of 49, B06 — the weakest of the four, and its
> other four lost questions are wrong answers rather than refusals), and C4R's pinned register
> (30→52 of 245). **C6 is a fifth instance by construction** — a verification loop asks the
> model to doubt its own answer. C6 reports false refusals against the config it wraps, and a
> C6 that improves verification accuracy while depressing the answerable rate is a
> regression, not a trade. Same rule C3's gate was held to.

Verification loops in text RAG catch unsupported claims. This system's dominant
failure is different: the query executes, returns the right rows, and reports the
wrong column. A verifier reading that SQL finds nothing wrong, because nothing looks
wrong — which is the design of the traps.

Execution against the database is a stronger check than a second model call, and it
already runs. C6 is predicted to move the execution failures and little else. It is
built and measured rather than skipped, because ~~a predicted null result that is
measured is a finding, and one that is assumed is a guess.~~ **[SUPERSEDED — see the amendment
immediately below. Struck, not deleted: this is the rule as it stood, and it is what every null
sentence in this repository was written under.]**

> **AMENDED 2026-08-28 — the rule above has no power clause, and that omission authorised a
> pattern this repository then repeated for a year of commits.**
>
> **A measured null is a finding only if the measurement could have detected the effect it
> reports as absent.** At n=49 this harness cannot resolve a difference smaller than **10–12
> questions — 20 to 24 percentage points — at 80% power**
> (`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1). A comparison below that floor
> has not found "no effect"; **it has found nothing, and those are different results.**
>
> **The corrected rule:** a predicted null that is measured is a finding **when it carries the
> minimum detectable effect of the measurement that produced it**; a measured null below its own
> MDE is a **resolution limit** and must be stated as one; and one that is assumed is still a
> guess.
>
> **Why this is amended before the individual nulls it licensed.** Every null sentence in this
> repository was written under the rule as it stood. Restating them one by one while the rule
> still says a measured null is a finding would make each correction a local patch against a
> standing licence to repeat it. **The rule is the defect; the sentences are its instances.**
> The instances are corrected in the commits that follow this one.

---

## Model slots

| Slot | Model | Scope | Why |
|---|---|---|---|
| A | `gemini-3.5-flash-lite` | full matrix, 5 runs per config | no reasoning tokens; the workhorse |
| B | `gemini-3.6-flash` | C0 and C5, 1 run each = 110 calls, **~$8.20** | thinking tokens; the reference point |
| C | `glm-4.7` | C0 and C5, 1 run each = 110 calls, **~$2.00** | second lab — does the null result replicate? |

A cheap model runs everything; a stronger one marks where reasoning alone lands.

**The framing this slot was designed to produce is dead, and the measurement killed it.**
It was: *retrieval lifted a no-reasoning model from X to Y, where a reasoning model starts
at Z* — which assumed a gap between A and B. There is none: **48.6% against 49.0%**.

What was measured instead, and it is the stronger claim — **now confirmed on two labs**:

| slot | model | reasoning tokens/question | answerable |
|---|---|---|---|
| A | `gemini-3.5-flash-lite` | **0** | 48.6% (mean of 5: 44.9 / 46.9 / 49.0 / 51.0 / 51.0) |
| B | `gemini-3.6-flash` | **3,469** (285–9,076) | 49.0% |
| C | `glm-4.7` | **3,632** (470–9,983) | 51.0% |

**No difference is detectable at this sample size.** Each reference slot ran **once** (n=1),
so a single run over 49 binary outcomes carries roughly **±14 percentage points** of sampling
uncertainty — 1.96·√(0.25/49) = 14.0 pp, derived here because no committed code emits it. A
spread of 48.6 / 49.0 / 51.0 sits well inside that. Both reasoning models land inside slot A's
own run-to-run band, and slot C's 51.0% is exactly slot A's best single run. Two labs, two
independent training lineages, ~3,500 reasoning tokens each — and **at this n the design could
not have detected a real difference smaller than about 14 points, so "neither clears the noise"
is a statement about the measurement, not about the models.**

> A reasoning model spending **3,500 tokens per question** scores **within the resolution of a
> single-run measurement** of a model spending **none**, on the identical 32k schema, for two
> models from two labs. **At n=1 per reference slot that resolution is ±14 pp, so this bounds
> what the comparison can show rather than establishing the models are equivalent.** **Ten of the fourteen unanimously-wrong questions defeat all three.** The failure is
> therefore not reasoning-shaped but **knowledge-shaped** — the model does not lack the
> capacity to deliberate, it lacks the specific fact that distinguishes one plausible column
> from another.

## OVERTURNED 2026-08-23 — this section owns the correction

**The inference above is invalid, and it was measured wrong by reading the traces the same
runs had already been billed for.** Equal scores across three models were taken as evidence
that the missing thing is a *fact*. That inference never had access to what the models
actually deliberated; it inferred the content of the reasoning from the score of the answer.
`docs/reasoning_traces.md` owns the measurement; this is the correction it forces.

**MEASURED, 22 traces — eleven questions x two reasoning slots, one run each, $1.28:**

```
NEVER-MENTIONED     6    the correct discriminator never appears in the trace
CONSIDERED-REJECTED 7    it appears and the model argues out of it
CHOSEN-THEN-LOST    2    correct in the reasoning, different in the SQL
right, failed elsewhere  4
inconclusive (T38)  2
passed (R03 slot B) 1
```

> **Of the 21 failures, 6 show a missing fact and 9 show the model reaching the discriminator
> and arguing out of it or dropping it, with 4 more reaching it, keeping it, and failing on
> something else. In two-thirds of the failures the model was not missing the knowledge.**

Three things travel with that sentence and are not to be quoted apart from it.

**(i) The corpus is an ACTIVE cause, not a passive gap.** Two questions were argued into the
wrong answer by text the corpus asserts:

> **T33, slot B** — "Then the crucial column `confidence_band`: 'How firm the forecast is:
> HIGH, MEDIUM, LOW. Low-confidence rows are not committed to accounts.' **Bingo!** 'Count on'
> *has* to relate to the certainty of this forecast ... That must mean I should filter for
> `confidence_band = 'HIGH'`."
>
> **T26, slot B** — "I'll be using `net_sales_amount`, as this column already accounts for
> discounts and, critically, credit notes which handle returns, meaning I don't need to apply
> extra filters."

The reference for T33 applies no confidence filter; T26 asks for bottles net of returns and
`net_sales_amount` is gross less *discounts*. `docs/eval_limitations.md` 14 recorded the
outcome — 42/42 obedience on T26 and T39. This is the mechanism, in the model's own words.

**(ii) The class is a property of the TRACE, not of the question.** T40 is NEVER-MENTIONED at
slot B, which quotes `permission_state — VARCHAR(20) — State code` and stops, and
CONSIDERED-REJECTED at slot C, which writes *"usually things like 'GRANTED' or 'OPTED_IN'? The
schema doesn't list the specific codes."* Same question, same corpus, different class. T33's
filter is applied at slot B and not at slot C, and both fail.

**Therefore every recorded taxonomy that classifies MODEL BEHAVIOUR per question is unsafe,
and the affected ones are named here rather than left to be found:**

| taxonomy | where | status |
|---|---|---|
| **(a) / (c)** of the belief audit — "chose between plausible alternatives and picked wrong" / "reasoned wrongly" | `docs/belief_audit.md`, 7 of 11 and 0 of 11 | **unsafe as per-question labels** — both classify behaviour, which the traces show varies by trace |
| **rendering/reading (6 of 11)** and **near-miss slips (2 of 11)** | `docs/validator_deep_dive.md` §7 | **unsafe**, same reason |
| **minimal edit distance** | `docs/validator_deep_dive.md` §5 | **unsafe as a per-question property** — computed from the *modal* candidate, so it is a statement about one trace-cluster, not about the question |
| **(b) a value is missing from the corpus** | `docs/belief_audit.md`, 4 of 11 | **stands** — a fact about the corpus, not the model |
| **the absent-literal partition** R03/T12/T31/T40 vs the seven | this file | **stands**, same reason |

The distinction is the useful part: **taxonomies of what the corpus contains survive;
taxonomies of what the model did do not.** T40 sits in a class that stands (the literal really
is absent) while its *failure mode* splits by slot — those are different claims and the
project had been running them together.

**(iii) The limitation, verbatim and not to be dropped when the finding is quoted:** one run
per question per slot, **22 observations, no dispersion**, single draws from samplers with
measured run-to-run variance elsewhere in this project. **Indicative of the split and not an
estimate of a rate.**

### What survives, and what the correction does not license

**Survives.** The reasoning models genuinely do not out-score the non-reasoning one; that is
still measured and still true. What is withdrawn is the *explanation* attached to it.

**Not licensed.** This does not say the eleven are easy, that the models are competent, or
that any intervention would have worked. Five prompt-side interventions still moved nothing
measurable and that record is unchanged. It says the diagnosis pointed at the wrong layer:
for most of the population the fact was present in the deliberation and lost between the
deliberation and the SQL, or argued away by the corpus.
>
> This strengthens the stage-5 prediction rather than weakening it. C1–C4 show the model
> *less* of what it already has, and reasoning over all of it does not help, so seeing less
> will not either. **Exemplars remain the only component in the matrix that supplies new
> information.**

**Both reasoning models lose questions slot A gets right.** Slot B lost 5 — B06 (A passes
5/5; **B declined it**), T35 (A 5/5), T17, T36, T23. Slot C lost 6 — T05 (A 5/5), T29 (A
5/5), T35 (A 5/5), T23, T17, T36. **T35, T17, T23 and T36 are lost by both**, from different
labs, which makes it a property of deliberating rather than of one model. The reasoning
model refuses or over-thinks answerable questions. That is the
same effect the v4 decline-rule run measured from the other direction, where a rule asking
the model to justify refusal drove refusals on the answerable set from 0 to 128 of 245.
**Two independent measurements that more deliberation about whether one *can* answer
produces more refusals** — one obtained by changing the prompt, one by changing the model.
It is the reason C3's sufficiency gate is a risk and not a free improvement.

Slots A and B were confirmed present in the live catalogue on 2026-08-04, by listing it:
`gemini-3.5-flash-lite` and `gemini-3.6-flash` both returned exact matches.

### Slot B measured at C0 — reasoning buys 0.4 points

One run, 55 questions, same prompt and rules as the frozen v3, only the model id changed.
Run file `eval/runs/stage4/C0_slotB_gemini-3.6-flash.jsonl`.

| | slot B (1 run) | slot A (mean of 5) |
|---|---|---|
| answerable | **24/49 = 49.0%** | 23.8/49 = 48.6% |
| decline | 3/6 | 2.4/6 |
| `PASS_WRONG_SHAPE` | 4 | 3.6 |

**A model spending 3,469 reasoning tokens per question lands 0.4 points above one that
spends none — a gap roughly fifty times smaller than the 20–24 points this design can resolve,
and measured at n=1 for the reasoning slot.** Nothing is established by it in either direction. That is the reference point this slot exists to produce, and it is a stronger
result than a large gap would have been: on this corpus the ceiling is not set by reasoning
effort.

**What B gets right that A does not (7):** B08, T09, T10, T14, T15, T19, T34.
**What B gets WRONG that A gets right (5):** B06 *(A passes 5/5; B declined it)*, T35 *(A 5/5)*,
T17 (A 3/5), T36 (A 3/5), T23 (A 4/5 → B `PASS_WRONG_SHAPE`). The second list is the
interesting one: the reasoning model talks itself out of two questions the cheap model
answers every time, and B06 it refuses outright.

**Against the 14 unanimously-wrong — the ceiling test.** Slot B recovers **3 of 14**: T10,
T14, T19 (plus T40 to `PASS_WRONG_SHAPE`). By the predicted class:

| predicted | recovered | reading |
|---|---|---|
| (a) more context would help | **1 of 2** — T19 yes, T31 no | T19 was recoverable with the *same* full schema, so it was never a retrieval problem. The (a) label on it is weakened by this measurement |
| (b) a worked example would help | **2 of 10** — T10, T14 | consistent: 8 of 10 survive a reasoning model, which is what an exemplar is for |
| (c) neither | **0 of 2** | consistent |

**11 of the 14 defeat a reasoning model given the entire schema.** That is the ceiling on
what stages 5 and 6 can recover by supplying information, and it is low.

**Reasoning tokens, measured on all 55 calls** (`usage_metadata.thoughts_token_count`):
mean **3,469**, range **285–9,076**, against 3,990 projected from the 5-question smoke test —
the projection was 15% high and the range is 32×, so no small-sample mean of this is stable.

**Cost: $4.12, not the ~$0.55 expected.** Two reasons, both worth carrying into the budget:

```
prompt      1,762,951 x $1.50/M = $2.644
thinking      190,812  ┐
completion      5,508  ┴ 196,320 x $7.50/M = $1.472
                                    TOTAL   = $4.12
```

**Budget correction — slot B's full scope is ~$8.20, not ~$1.10.** The earlier estimate was
wrong for two independent reasons, both now measured:

1. **Wrong input price.** It used slot A's $0.30/M. Slot B is **$1.50/M** — 5× — and the
   prompt is the same 32k either way, so input alone is $2.64 for one config.
2. **Thinking assumed to be billed inside completion. It is not.** `total_token_count`
   equals `prompt + candidates + thoughts` exactly on every one of the 55 calls, so thoughts
   are output billed **on top of** completion: 190,812 thinking tokens against 5,508 of
   actual answer, a **35:1** ratio, adding $1.47 that the estimate did not carry at all. Latency mean 22.8 s, max 53.6 s; 59 calls for 55 questions (4 transport retries).

**Slot C — GLM-4.7 (Z.ai, Beijing), id verified 2026-08-05 against the live catalogue.**
`GET https://api.z.ai/api/paas/v4/models` with `ZAI_API_KEY` returns 8 models —
`glm-4.5`, `glm-4.5-air`, `glm-4.6`, **`glm-4.7`**, `glm-5`, `glm-5-turbo`, `glm-5.1`,
`glm-5.2` — so `glm-4.7` is an exact match, no alias and no `-preview` suffix. Five real
calls on the C0 prompt returned `"model": "glm-4.7"` in every response. Endpoint is
OpenAI-compatible (`POST /chat/completions`).

Measured over 5 questions (B01, T05, T10, T19, T40) on the real 32k-schema prompt:

| | measured |
|---|---|
| prompt tokens | 28,466 mean (28,464–28,472) |
| completion tokens | 3,585 mean (1,188–9,068) |
| **reasoning tokens** | **3,532 mean (1,171–8,975)** — `usage.completion_tokens_details.reasoning_tokens` |
| latency | 84 s mean (38–161 s) |

Reasoning tokens are a *subset* of completion tokens, not additional to them: B01 spent
1,188 completion tokens of which 1,171 were reasoning, leaving 17 tokens of answer.

**Tokenisation differs by 11.2%, measured on both sides of identical prompt text** — GLM
reads 28,466 where Gemini reads 32,045 for the same five prompts, and the gap is 11.2% on
every one of them. Cross-lab token counts are therefore not comparable, and any
cost-per-question comparison has to be made in currency, not tokens.

Slot C scope is C0 + C5, 1 run each = **110 calls**. At the prices below that is
input $1.25 + output $0.69 ≈ **$1.94**, and roughly **2.6 hours of wall clock** at the
measured mean latency — the slowest thing in the matrix by an order of magnitude, which is
a scheduling fact rather than a cost one.

Two things this table records **without** being able to verify them, flagged because the
rule for slot A was that a figure comes from the API and not from a pricing page: the Z.ai
catalogue exposes only `id`, `object`, `created` and `owned_by`, so **`$0.40 / $1.75` per
M and the 203k context window are not obtainable from the API**. They are recorded on the
maintainer's authority and should be re-checked against an invoice after the first run
rather than treated as measured.

Also noted, not acted on: the catalogue lists `glm-5`, `glm-5.1` and `glm-5.2`, so
`glm-4.7` is verified but is no longer the lab's newest. The slot exists to answer "do the
gains transfer to another lab", which 4.7 answers; if the intent is "the current
best from another lab", the id needs revisiting before stage 6.

### Slot C answers a different question than first written

**Slot C is "different lab, reasoning model", not "different lab, same tier as A".** Both
Z.ai models probed emit reasoning tokens on a trivial prompt, so no non-reasoning
open-weight comparator exists in that catalogue. Measured on an 11-token prompt:

```
glm-4.7        in=11  out=130  reasoning=127
glm-4.7-flash  in=11  out=110  reasoning=107
```

A "flash" tier that reasons this heavily on "Reply with the word ok" is not a cheap
non-reasoning model in the sense slot A is.

The matrix therefore has **one non-reasoning workhorse (A) and two reasoning reference
points from different labs (B, C)**. It answers *where does reasoning land*, twice, from two
training lineages. It does **not** answer *do the gains transfer to a similar cheap model* —
that question has no available model and is untested. Any write-up must not imply otherwise.

**A method correction that matters more than the slot.** `glm-4.7-flash` is **callable but
absent from `GET /models`** — the listing returns 8 ids and this is not among them. Listing
the catalogue is therefore *sufficient to confirm* an id on this provider but **not
sufficient to refute one**. The refutation test is the error code, which is distinct:

```
glm-4.7-flash          -> 1305 "service may be temporarily overloaded"  (twice, then OK)
glm-does-not-exist-9x  -> 1211 "Unknown Model, please check the model code."
```

An id that answers 1305 exists and is busy; only 1211 means it is not there. Two transient
1305s nearly produced the conclusion that `glm-4.7-flash` did not exist — the same shape of
error as the one that put a wrong id in this document originally, arrived at from the
opposite direction.

**Prompt caching on Z.ai — measured, no longer parked.** Over the 55-call slot C run,
`cached_tokens` totalled **1,499,648 of 1,566,065 prompt tokens (96%)**. Caching is active
and near-total, as expected on a workload where the 32k schema is byte-identical every call.
The recorded cost charges every prompt token at full rate and is an upper bound; what the
discount actually is the API does not say, and only an invoice settles it — see
`docs/parked_items.md` D15.

---

## What the baseline predicts about stage 5

Measured at C0 on the v3 run, 49 answerable questions over 5 runs, 245 records:

- **75 records return the right rows with wrong values** — correct tables, correct
  joins, wrong measure column or a missing filter
- **29 return the wrong row count**
- **18 return the right result by a path the shape assertion rejects**
- **4 do not execute**
- the model had the entire schema and still failed these

Retrieval shows the model *less* than it already had. It cannot fix a wrong column choice.

> **The stage-5 prediction is stated once, in falsifiable form, at
> [The stage-5 prediction, stated so it can be disproved](#the-stage-5-prediction-stated-so-it-can-be-disproved)
> below. Nothing here restates it.**

Two earlier forms stood here and 70 lines further down. Both are deleted rather than marked
superseded: they were over different sets (14 vs 18) with different thresholds and different
notions of a move, and a reader reached them before reaching the one that replaced them.

The cost case is separable from the accuracy prediction and survives it: C0 costs **32,042
prompt tokens per call, of which 31,755 are `docs/schema.md`** (reasoned — see the context
budget in the stage-5 section, which replaces the old ~4k target with a measured constraint).

### The 14 that are wrong in all five runs

These are the questions stages 5 and 6 exist to move. Each was diagnosed by executing the
recorded candidate beside its reference, so the error is named rather than inferred.

| q | trap | the specific error | class |
|---|---|---|---|
| T19 | 19 | `count(*)` over `field_representative` with no filter — 61 against 49. `representative_code` ending `_OPEN` marks a vacancy, and schema.md:237 says so in as many words | **(a) → contested**, see below |
| T31 | 31 | `producer_id = '12'` — the id format was guessed rather than resolved by joining `producer` on `producer_name = 'Producer 12'`; also `data_source_name LIKE '%panel%'` matches nothing against `PANEL_PROVIDER_A`. Returns NULL | **(a)** |
| T02 | 2 | counts `visit_activity_id` without de-duplicating first; the reference takes `DISTINCT visit_activity_id` before counting because a rep holds overlapping history rows. Wrong grain | **(b)** |
| T08 | 8 | drives `FROM field_representative` instead of `quarterly_target_plan`, and sums `visit_count` where the reference sums `completed_visit_count` — 251 against 211. Wrong measure column | **(b)** |
| T10 | 10 | `is_working_day` where the question means `is_trading_day` — 64 against 77. Wrong column, and schema.md:574 contrasts the two explicitly | **(b)** |
| T12 | 12 | sums `nine_litre_case_equivalent` (volume) where the question asks what it sold *for* — the reference sums `supplier_value_reporting`; also drops `data_source_name`. Wrong measure column | **(b)** |
| T14 | 14 | filters `product_sku_id = 'SKU0003114'`, but that string is a **`sku_code`** and the id is `SKU000000003115`. Zero rows. Wrong column for the identifier given | **(b)** |
| T26 | 26 | groups by `vintage.vintage_year` and gets NULL/'NV'; the reference reads `product_hierarchy_flat.level_2_type`, where non-vintage releases carry `NON_VINTAGE_PLACEHOLDER`. Wrong table; also `net_sales_amount` for `invoiced_bottles` | **(b)** |
| T33 | 33 | same `sku_code`-as-id error as T14, plus one variant drops `forecast_type` entirely. Returns NULL | **(b)** |
| T38 | 38 | reads `territory` + `level_3_name` (district) where the question asks patch → region, i.e. `sales_organization.level_1_name` / `level_4_name` at `node_level = 1`. 22 rows against 4. Wrong grain | **(b)** |
| T40 | 40 | `permission_state = 'OPT_IN'` / `'OPTED_IN'`; the data holds `GRANTED`, `PENDING`, `WITHDRAWN`, `DENIED`. Zero rows. The enum was invented — schema.md:191 says only "State code" and lists no values | **(b)** |
| R03 | — | no `data_source_name` filter despite the question naming the panel provider, and returns the single top producer where the reference returns all 95 with their growth | **(b)** |
| T21 | 21 | resolves the holder at `date_trunc('month', CURRENT_DATE)` — this month — where the question says "the start of May this year". Wrong date. Also returns `full_name` where the reference returns the rep id | **(c)** |
| T25 | 25 | returns `net_sales_amount` where the reference returns `invoiced_bottles`. The question asks "how much", which does not say money or volume — a known open question defect (`docs/parked_items.md` D12 #4) | **(c)** |

**(a) more context would help — 2, and one of them is now contested.** Both are cases where
the fact is in the corpus but was not used: T19's `_OPEN` sentence sits in a 31k-token
prompt, and T31 needs the `producer` table, one of the seven deliberately under-documented
tables and therefore exactly what C3's FK expansion is built to reach.

**T31 is retired as C3's test.** It was named as the single question FK expansion had to
justify itself on. That was wrong, and the validator measured why: `producer`,
`producer_name` and the join were all in the C0 prompt and went unused; `PANEL_PROVIDER_A`
is not in the corpus at all so no retrieval can supply it; and `period_type` is stated in the
schema and ignored. **FK expansion supplies none of what T31 needs.** Slot C confirms the
shape of it — T31 fails on all three models.

**C3 therefore has no question whose flip would vindicate it, and must be judged on retrieval
precision instead.** The metric, which does not depend on any question changing outcome:

> **For each question, does the retrieved set contain every table the reference query uses?**
> Report recall of reference tables per config, and for C3 specifically: **of the questions
> whose reference touches one of the seven under-documented tables, what fraction have that
> table in the retrieved set before expansion, and what fraction after?** The difference is
> what FK expansion buys, measured directly rather than inferred from a pass rate.

C3 passes if expansion raises reference-table recall on those questions and fails if it does
not — independent of whether any answer improves. Without this, C3 currently has no test it
can pass.

**C3's headroom, measured 2026-08-06 before any C1 generation call and before any C3 work.**
Recorded now so the expectation is on record ahead of the result, not fitted to it. Recall on
the seven under-documented tables, at C1's frozen configuration (RRF fused, k=5,
budget-ordered inclusion):

| retriever | recall on the seven | recall on the other 33 |
|---|---|---|
| BM25 alone (@8) | **2/7 = 0.286** | 0.800 |
| RRF fused (C1's k=5 set) | **3/7 = 0.429** | 0.639 |

Misses, by name: `producer` for T31 and R03, `portfolio` for T09,
`party_contact_permission` for T40. Four of the seven are needed by no question at all
(`allocation_release`, `event_attendee`, `party_group`, `visit_topic_line`), so **C3's
metric is stated over seven tables but exercised on three**, across six questions.

**This is the opposite of a small-headroom finding, and it was recorded as one.** The
session that scheduled this entry asked for "fusion recall on the seven is 95% at k=5,
therefore ~5 points of headroom". Measured, it is **42.9%, leaving ~57 points**. So A2 is
confirmed rather than refuted — the seven are genuinely hard to reach lexically, fusion
recovers some of the gap, and FK expansion still has most of it to argue for. **C3's
justification did not fall here; it strengthened.** What did narrow is the *surface*: three
tables and six questions is a thin base for a headline metric, and C3 should expect a wide
confidence interval on any recall delta it reports.

**T19 is contested by the slot B measurement.** Slot B answered it correctly from the *same*
full 32k schema, with no retrieval and nothing removed. A question a model gets right when
shown everything was never a context-selection problem — it was an attention problem, and
retrieval is not the instrument for it. Both readings are kept rather than one overwritten:

| reading | T19 counts as | retrieval-movable of 14 |
|---|---|---|
| as first classified | (a) | **2** |
| after slot B | (c) — everything present, reasoned wrongly by A, correctly by B | **1** |

T31 does **not** survive the same test, and is retired as C3's test above. It is not "the
single question C3's FK expansion has to justify itself on" — that sentence stood here and
contradicted the retirement thirty lines above it. C3's test is the retrieval-recall metric,
which needs no question to flip.

**(b) a worked example would help — 10.** Every one is a choice between plausible columns,
tables or grains where the schema names both and the model picked the wrong one. Retrieval
cannot help: it shows the model *less* than it already had, and in eight of the ten the
column it needed was in the same table as the column it chose.

**(c) neither — 2.** T21 is a date-arithmetic error with everything present. T25 is a
question defect that is parked and will not be amended.

### These labels are disputed, and the dispute is unresolved

`docs/validator_review_stage4.md:313-356` re-derived all 14 independently and reached a
different classification. Both are committed; neither has been adjudicated.

| | (a) more context | (b) worked example | (c) neither |
|---|---|---|---|
| this document | **2** — T19, T31 | **10** | **2** — T21, T25 |
| `validator_review_stage4.md` | **0** | **5** — T02, T10, T14, T19, T33 | **9** — R03, T08, T12, T21, T25, T26, T31, T38, T40 |

**Seven rows are pressed as disagreements: T19, T31, R03, T08, T12, T26, T38.** (T40 also
differs; the validator explicitly withdraws it as a definitional split.) This document has
since absorbed two of the seven on other grounds — T19 to contested, T31 retired — and the
remaining five carry the label above with the validator measuring them otherwise.

The disagreement is not cosmetic: it is the difference between *exemplars are the lever for
10* and *for 5*, and the second reading makes the stage-5 prediction stronger, not weaker.
**Unresolved. Do not quote either count as settled**; the falsifiable prediction below is
stated over the 18 and does not depend on this classification.

> **The stage-5 prediction is stated once, below.** A second numeric form stood here —
> *"retrieval can plausibly move 1 of these 14"*, with the escape clause that larger movement
> would be "a different finding" — and it is deleted. That clause is what made it
> unfalsifiable: no outcome could disconfirm it.

One caution on T40 and T31, which is a corpus property rather than a model failure: both
turn on values (`GRANTED`) or tables (`producer`) the corpus documents thinly or not at all.
An exemplar teaches the value; retrieval cannot, because there is nothing to retrieve. That
is what the seven under-documented tables were put there to expose.

### The decline path is a live defect, and it bounds what C3 can be trusted to do

The `decline` rule as shipped cannot satisfy the grader: a refusal obeying it exactly scores
`DECLINE_INCORRECT` on all six DECLINE questions, because `check_reason` requires every
keyword group and the rule asks for one sentence naming a missing object. Measured, and the
decline metric is therefore **known-understated** at 2.4 of 6.

The obvious repair was tried and is retained as `eval/runs/stage4/C0_raw_v4.jsonl`.
Requiring the model to state *why the present tables cannot answer* taught it to find such a
reason on questions that are answerable — **52% of the 49 refused, headline 48.6% → 29.4%**.
The rule was reverted; `docs/eval_limitations.md` entry 10 carries the measurements.

**This is a direct warning about C3.** The sufficiency gate classifies `CAN_ANSWER` /
`PARTIAL` / `NO_MATCH`, and `NO_MATCH` is a decline. v4 is the measured demonstration that a
decline path phrased slightly more permissively costs nineteen points of accuracy while
gaining two of six on the decline metric. C3's classifier must be reported in **both**
directions with the false-decline count named, and a C3 configuration that improves
`NO_MATCH` accuracy while depressing the answerable rate is a regression, not a trade.

### Slot C measured at C0 — the null result replicates on a second lab

One run, 55 questions, same prompt and rules as frozen v3, only the model id changed. Run
file `eval/runs/stage4/C0_slotC_glm-4.7.jsonl`. 55 calls, zero errors, zero retries.

| | slot C | slot B | slot A |
|---|---|---|---|
| answerable | **25/49 = 51.0%** | 24/49 = 49.0% | 23.8/49 = 48.6% (mean of 5) |
| decline | 3/6 | 3/6 | 2.4/6 |
| reasoning tokens | 3,632 (470–9,983) | 3,469 (285–9,076) | 0 |

51.0% is **exactly slot A's best single run** (A's five: 22, 23, 24, 25, 25 of 49). Neither
reasoning model escapes the cheap model's own dispersion.

**The 14 unanimously-wrong.** Slot C recovers 4 — T10, T14, T19 and **T25**, the one slot B
missed. Union of both reasoning models: 4 of 14. **Ten of the fourteen defeat all three
models across two labs**: R03, T02, T08, T12, T21, T26, T31, T33, T38, T40. That is the
measured ceiling on what more capable generation can recover from this corpus, and it is why
C5 (exemplars) rather than C1–C4 (retrieval) is where the accuracy lever is.

**Right where neither A nor B is: 2** — T03 and T25. **Wrong where A is right: 6** — T05
(A 5/5), T29 (A 5/5), T35 (A 5/5), T23, T17, T36.

Across all three models: 15 questions pass everywhere, **18 of 49 pass nowhere**.

**Cost $0.98, and prompt caching is now measured rather than parked.** Z.ai reports
`prompt_tokens_details.cached_tokens`, and over the run **1,499,648 of 1,566,065 prompt
tokens were cached — 96%**. The figure below charges every prompt token at full rate, so it
is an upper bound; real billing should be lower by whatever the cache discount is.

```
prompt      1,566,065  x $0.40/M = $0.626      cached: 1,499,648 (96%)
completion    204,879  x $1.75/M = $0.359      of which reasoning 199,767 (97.5%)
                          TOTAL  = $0.98
```

**Z.ai bills reasoning INSIDE completion** — `prompt + completion == total` on every call,
which is the opposite of Gemini, where `total = prompt + candidates + thoughts`. The slot B
correction does not generalise across providers and each has to be checked on its own
arithmetic. Slot C's full scope (C0 + C5, 110 calls) is **~$2.00**, not the $1.94 first
estimated — close, because the estimate happened to be built on the same billing model that
turned out to be correct here.

Wall clock 96 minutes, latency mean 105 s, max 259 s. Slot C remains the scheduling
constraint in the matrix.

### Stage-6 prerequisite: the belief audit, and it is incomplete

Before any exemplar is authored, produce **for each of the 18 that pass on no model** a
statement of *what the model believes about the schema that is false*, with **the SQL that
shows it**. That statement is the specification for which exemplar to write; without it,
exemplars get written from the trap register, and T08 above is the demonstration that the
trap register names the wrong thing for at least one of them.

**Current state: 11 of 18 resolved, 7 outstanding.** This said "4 of 18" and understated the
repository: the count came from one reviewer exchange that returned four, but
`docs/validator_prestage5.md` carries **eleven** false-belief sections with quoted SQL — T31,
T12, R03, T40, T02, T08, T26, T33, T38, T21, T25. The seven outstanding are known only
through the (a)/(b)/(c) classification labels, which record whether an exemplar would help
but not what it must say — and those labels are themselves disputed on seven rows.

**Trigger: stage 6, before any exemplar is authored.** Not a research task — the candidates
are already recorded in the three run files, so it is a reading exercise over evidence that
exists.

### The three-way partition — the measurable surface for stage 5

Across slot A (majority of 5 runs), slot B and slot C — three models, two labs, reasoning
budgets 0 / 3,469 / 3,632 tokens per question:

| | n | questions |
|---|---|---|
| **pass on all three** | **15** | B01 B02 B03 B04 B05 B07 R01 R02 T04 T07 T13 T16 T27 T28 T30 |
| **pass on none** | **18** | R03 T01 T02 T06 T08 T11 T12 T18 T20 T21 T22 T26 T31 T33 T37 T38 T39 T40 |
| **contested** | **16** | B06 B08 T03 T05 T09 T10 T14 T15 T17 T19 T23 T25 T29 T34 T35 T36 |

**Only the contested 16 can move.** The 15 are solved by every model tried and have no
headroom; the 18 defeat every model tried with the entire schema in the prompt.

The operational consequence: **a C1–C4 delta computed over 49 will look small because 33 of
the 49 are already decided.** A configuration that moves 4 of the contested 16 — a quarter of
everything that is actually in play — shows as +8 points on the headline and is easy to
dismiss as noise, especially against slot A's own 44.9–51.0% band. Report every retrieval
delta over the contested 16 as well as over the 49, and say which is which.

### At least one of the 18 fails on a trap it does not target

**T08 avoids trap 8.** The trap is driving the row set from `rep_quarter_summary`, which
drops reps who did nothing; the candidate correctly `LEFT JOIN`s from a rep-side table. It
fails for two other reasons:

- **wrong population** — it drives from `field_representative` filtered to `position_code
  LIKE '%ACR%'`, where the reference drives from reps holding a quota this quarter
  (`quarterly_target_plan`);
- **wrong measure** — it sums `visit_count` where the reference sums
  `completed_visit_count`, which is what **trap 36** is about.

So a question that targets trap 8 is failing on trap 36 and a population error, having
already handled its own trap. **The (a)/(b)/(c) labels do not show this** — they record that
a worked example would help, not *what* the example must teach. The consequence for stage 6:
**at least one of the 18 needs an exemplar teaching something other than what its trap is
about**, and writing exemplars from the trap register alone would miss it.

### The stage-5 prediction, stated so it can be disproved

**This section owns the prediction.** It is stated here once and nowhere else. Two earlier
forms are deleted, not superseded in place: the first had no threshold, the second had an
escape clause that pre-labelled any disconfirming outcome as "a different finding".

A third defect was measured by the closure audit and is the reason for the wording below:
**the falsifier sat inside slot A's own run-to-run noise.**

> **PREDICTION: C1–C4 move 0 of the 18 that pass on no model.**
>
> **DISPROVED IF**, under any single config C1–C4, either:
> 1. **three or more of the 18** pass in a majority of runs; or
> 2. **any of the 13 measured at zero** of slot A's five runs reaches majority-pass —
>    R03 T02 T08 T12 T18 T20 T21 T26 T31 T33 T37 T38 T40.
>
> If either fires the prediction was wrong and schema volume was suppressing capability the
> model already had. That gets recorded as a **correction**, not as a reframing.
>
> **Basis:** three models across two labs, reasoning budgets 0 / 3,469 / 3,632 tokens per
> question, all failing the same 18 with the entire schema in the prompt. Retrieval shows the
> model less of what it already had.

Both sets are named by **measured membership**, never by count, because the counts have
already drifted once: the 18 are not uniformly hopeless. Slot A's per-question pass counts
over the five v3 runs:

```
R03 0/5   T01 1/5   T02 0/5   T06 2/5   T08 0/5   T11 2/5
T12 0/5   T18 0/5   T20 0/5   T21 0/5   T22 2/5   T26 0/5
T31 0/5   T33 0/5   T37 0/5   T38 0/5   T39 2/5   T40 0/5

borderline (>=1 of 5)  5:  T01 T06 T11 T22 T39
zero       (0 of 5)   13:  the rest
```

#### Why the threshold is three, with the arithmetic

Null hypothesis: retrieval changes nothing, so each question keeps the pass probability slot
A measured. Only the five borderline questions can fire under it. Per-question probability of
reaching a majority, `X ~ Bin(5, p)`, `P(X>=3)`:

```
  p = 0.4 (T06 T11 T22 T39):  0.23040 + 0.07680 + 0.01024 = 0.31744
  p = 0.2 (T01):                                            0.05792
```

The five have different p, so the count of them reaching majority is Poisson-binomial, not
binomial:

```
  exactly 0  0.20448      exactly 3  0.09859
  exactly 1  0.39296      exactly 4  0.01462
  exactly 2  0.28875      exactly 5  0.00059

  P(>=1) = 0.7955     <- the OLD falsifier, "any of the 18"
  P(>=3) = 0.1138     <- clause 1 as written
  P(>=4) = 0.0152
```

**The old falsifier fired 79.6% of the time under a null config.** It was not a test of the
prediction; it was close to a coin toss weighted against it, and it had been reviewed twice
and called falsifiable both times. Clause 1 at three brings that to **11.4%** — below the
0.25 line set when the threshold was chosen, so it stays at three rather than four. Four is
shown so the choice is auditable rather than asserted.

**Clause 2 is a strong trigger resting on a weak estimate, and that is stated rather than
hidden.** For a question measured 0 of 5 the point-estimate null gives p = 0, so clause 2
never fires by chance. But five runs cannot distinguish p = 0 from p = 0.3: the 95% upper
bound from 0 passes in 7 recorded runs (A 0/5, B 0/1, C 0/1) is p = 0.348, and at that value
`P(>=1 of 13)` = 0.97. Clause 2 is included because a question that has never passed on any
model reaching a majority is the single most informative outcome stage 5 could produce — not
because the null is tightly bounded.

**Reporting rule.** Report every C1–C4 delta over the **contested 16** as well as over the
49. A delta over 49 will look small because 33 of the 49 are already decided.

**The per-question probabilities above are only comparable because the question order was
constant.** A question asked at position 3 in one run and position 47 in another is not the
same measurement. All five v3 runs used one identical order — verified across all four
committed five-run logs, which agree with each other and with the order pinned today
(`question_order_hash` = `6146ae72add9`). That was an accident of `gold_spec.SPEC` insertion
order; it is now `orchestrator.QUESTION_ORDER`, asserted to cover the gold set exactly once
and written into every run record. **C1–C4 must run the same order and carry the same hash**,
or their per-question rates cannot be set beside the baseline's.


### C1 pre-registration — stated before the generation run, 2026-08-06

Frozen manifest `eval/stage5/manifests/C1.json`, sha `23c5a402957a30a3`, k=5, budget 6500, RRF k=60, embed `sentence-transformers/all-MiniLM-L6-v2`, order hash `6146ae72add9`.

**Reference-complete: 33/49.** The 16 questions whose retrieved set is missing at least one reference table are named here **in advance**, because a fail on these is a retrieval miss and a fail elsewhere is a generation failure. Pooling them would blur the one distinction stage 5 exists to measure, so every run record carries `reference_complete` and the pass rate is reported conditioned on it.

| question | missing reference tables | set |
|---|---|---|
| B01 | trade_party | pass-on-all |
| R01 | trade_party, visit_activity | pass-on-all |
| R03 | producer | the 13 |
| T02 | territory_assignment_history | the 13 |
| T04 | product_sku, vintage, visit_activity | pass-on-all |
| T05 | trade_party | contested |
| T06 | account_product_performance, account_target_plan | borderline |
| T09 | invoice_line, portfolio, product_sku, vintage | contested |
| T11 | territory, territory_assignment_current | borderline |
| T16 | order_line | pass-on-all |
| T20 | sales_organization, territory, territory_assignment_current | the 13 |
| T25 | invoice_line, label, product_sku, vintage | contested |
| T26 | product_hierarchy_flat | the 13 |
| T31 | producer | the 13 |
| T35 | ambassador_coverage_month | contested |
| T40 | party_contact_permission, trade_party | the 13 |

**Correction to the instruction that scheduled this.** It named **R02, T30 and B06** as structurally excluded at k=5. Measured, all three are reference-**complete**: R02 needs `trade_party`, T30 needs `outbound_message`, B06 needs `sales_region`, and each is retrieved. They are not on the list above. Naming an exclusion set in advance only works if the set is measured first — the pre-registration is kept, with the membership corrected.

**Register retrieved: 1/49** answerable at k=5 (against 3/49 at uncapped budget-fill). The register competes as an ordinary chunk under the stated policy and mostly loses at k=5, so C1 is measured on a corpus that carries the trap annotations far less often than C0's, which put them in all 275 prompts. That is a corpus difference, not a retrieval-quality difference, and it is the first thing to check against any accuracy drop.


### C1 measured — the falsifier fired, and the mechanism is not the one predicted

Run file `eval/runs/stage4/C1_raw.jsonl`, 275 calls, 0 errors, 0 retries, order hash
`6146ae72add9` (equal to the baseline), manifest sha `22070024c800`.

| | C1 | C0 |
|---|---|---|
| answerable | **16.2/49 = 33.1%** (15,17,15,18,16) | 23.8/49 = 48.6% |
| contested 16 | 5.8/16 = 36.2% | 7/16 majority-pass |
| prompt tokens | 1,453,470 | 8,811,550 |
| cost | **$0.485** | $2.707 |
| false refusals | **53 of 245** | 0 of 245 |
| register retrieved | 1/49 | 49/49 |

**Cost: 6.1x fewer prompt tokens, 5.6x cheaper — the predicted band, confirmed.** Accuracy
**-15.5 points**, which the prediction did not forecast: it said retrieval would move *little*,
not that it would cost fifteen points.

#### The conditioning is the result

| | n | C1 | C0 on the same set |
|---|---|---|---|
| reference-complete | 33 | 16.2/33 = **49.1%** | 51.5% |
| reference-incomplete | 16 | 0.0/16 = **0.0%** | 42.5% |

**Where retrieval delivered the reference tables, C1 scores 49.1% against C0's 51.5% on the
same questions — a 2.4-point gap against a 20–24 point detection floor, so no difference was
detected and none is claimed.** Where it missed, C1 scores **zero, on all 16, in
all five runs**, against 42.5% at C0. Not one question passed without its reference tables:
the "passed anyway" list, pre-registered as the thing to flag, is **empty**.

So the headline drop is **entirely a retrieval-recall failure, not a generation failure**.
Retrieval at k=5 does not hurt the model's SQL; it removes the tables the answer needs. That
is the distinction the `reference_complete` flag was added to make, and it separated cleanly
on the first run.

#### The falsifier fired — clause 2, on T37

`T37` was measured 0 of 5 at C0 and passes **4 of 5** at C1. Clause 2 is triggered:
*any of the 13 measured at zero reaching majority-pass*. Recorded as a **correction**, per
the prediction's own terms. Clause 1 did not fire — 1 of the 18 at majority-pass, not 3.

**But the mechanism is not "schema volume suppressed capability the model already had",**
which is what the prediction says a firing would mean. Measured:

- **C0 scored `PASS_WRONG_SHAPE` on T37 in 4 of 5 runs** — the *result was right*; the shape
  assertion rejected the path. C0 built a 3–5 table join over `visit_activity` and got the
  right count. T37's "0 of 5" was never a knowledge failure.
- C1 retrieved `rep_quarter_summary` (the reference table) and **did not retrieve
  `visit_activity` at all**. With the tempting alternative absent, the only available route
  was the aggregate table — which is the one the reference uses.

**Retrieval did not add knowledge. It removed an alternative.** The model always knew how to
answer T37; it had two valid routes and the shape assertion accepts one. Narrowing the corpus
narrowed the choice. That is a real and reportable effect of retrieval, and it is *not* the
effect the prediction was written to test — so the correction stands, and the stated
interpretation of it does not.

Of the 13 zero-pass questions, **two scored `PASS_WRONG_SHAPE` at C0** (T18 and T37) — the
same right-result-wrong-path shape. The remaining eleven are genuine wrong results and none
moved.

#### False refusals: 0 -> 53 of 245, the tripwire firing

`docs/validator_stage5_entry.md` §1.2 predicted exactly this: *"C1-C4 do to the context what
v4 did to the rule."* v4 moved false refusals 0 -> 128 by rewriting a rule; C1 moves them
0 -> 53 by removing context, with no rule changed. 15 distinct questions refuse at least
once. **The metric added as a stage-5 entry condition caught its first real regression on the
first run that could produce one.** Not tuned away: reported.


#### The 53 false refusals, split — both interpretations are true, in different proportions

| set | records | refusals | rate |
|---|---|---|---|
| reference-**complete** | 33 x5 = 165 | 18 | **10.9%** |
| reference-**incomplete** | 16 x5 = 80 | 35 | **43.8%** |

**Refusals concentrate 4.0x on questions whose retrieved set was missing a reference table.**
That is mostly the sufficiency gate materialising for free: the model is detecting real
insufficiency, and the harness scores it as failure. But 18 refusals sit on questions whose
context contained everything, and those are a C1 defect, not correct behaviour.

The fifteen refusing questions:

| q | refusals | refs complete | missing |
|---|---|---|---|
| B01 | 5/5 | False | trade_party |
| B06 | 5/5 | **True** | — |
| R03 | 5/5 | False | producer |
| T08 | 5/5 | **True** | — |
| T09 | 5/5 | False | invoice_line, portfolio, product_sku, vintage |
| T40 | 5/5 | False | party_contact_permission, trade_party |
| T31 | 4/5 | False | producer |
| T35 | 4/5 | False | ambassador_coverage_month |
| T21 | 3/5 | **True** | — |
| T22 | 3/5 | **True** | — |
| T25 | 3/5 | False | invoice_line, label, product_sku, vintage |
| T06 | 2/5 | False | account_product_performance, account_target_plan |
| T16 | 2/5 | False | order_line |
| T01 | 1/5 | **True** | — |
| T38 | 1/5 | **True** | — |

**Is the model right? Two from each side, checked against the schema and the reference.**

*Complete-reference — B06.* Says: *"The table `sales_region` has no column indicating whether
a region belongs to the home market or export market."* **The claim is literally true** — the
block documents `country_code` as "Country the area sits in", never as a home/export flag, and
the reference filters `country_code = 'HOM'`, a literal absent from the corpus. **The
conclusion is still wrong**: `country_code` holds exactly one distinct value, so the filter is
vacuous and `SELECT sales_region_id, region_name FROM sales_region` returns the same 60 rows.
C0 answered it; C1 refused it with the whole table in context. **True premise, wrong
conclusion — a C1 defect.**

*Complete-reference — T08.* Says: *"The `field_representative` table is missing from the
schema, so representatives who have done nothing cannot be listed."* **False.** The reference
drives the population from `quarterly_target_plan` LEFT JOIN `rep_quarter_summary` — both
retrieved. `field_representative` is not needed. The model invented the requirement. Note what
this is: at C0 the same false belief made it *drive from* `field_representative` and return
251 against 211; at C1 the table's absence turns the identical belief into a refusal.
**One stable false belief, two symptoms, selected by how much context it was shown.**

*Incomplete-reference — R03.* Says: *"The table `producer` is missing the producer name
column."* **Correct.** `producer` was not retrieved and the answer needs `producer_name`.
Genuine insufficiency detection, scored as failure.

*Incomplete-reference — B01.* Says: *"The `trade_party` table is missing a column that
explicitly identifies trade channel or business type."* **The action is right; the reason is
fabricated.** `trade_party` was never retrieved — the model is asserting a fact about a table
it cannot see. It reached "cannot answer" without noticing the table was absent.

**Net.** The dominant effect is correct insufficiency detection (4x concentration), which
argues C3's gate is partly free. The secondary effect is real and is C1's: complete context
read as insufficient, on 5 questions, 18 records. And on both sides the *stated reason* is
unreliable — one fabricated requirement, one fabricated fact about an unretrieved table — so
a sufficiency gate built on the model's own explanation would inherit that.

#### Register retrieved 1/49

C0 put the trap register in all 275 prompts; C1 retrieves it for one question. Under the
stated policy the register competes as an ordinary chunk and loses at k=5. **C1 is therefore
measured on a materially different corpus from C0**, and this is the first candidate
explanation for any accuracy drop that survives the reference-complete conditioning — though
here the conditioning already accounts for the drop, so the register is not needed to explain
it.

#### Pre-registration held

The 16 reference-incomplete questions were named before the run and all 16 scored zero. The
instruction that scheduled this run named **R02, T30 and B06** as structurally excluded; all
three are reference-complete and were corrected out of the list in advance. B06 did lose its
majority-pass — as a **generation failure**, with complete references, which is a different
finding and is labelled as one.


### C2 pre-registration — stated before the generation run, 2026-08-07

Frozen manifest `eval/stage5/manifests/C2.json`, sha `13656859b159`, **k=10** (C1 used 5), same budget 6500, column narrowing ON, order hash `6146ae72add9` — equal to C0's and C1's.

**C2 moves two things against C1 and the confound is stated, not hidden**: column narrowing *and* a deeper fused ranking. That is deliberate — narrowing that does not buy more tables is only a cost saving, and recall would be C1's by construction. The isolating comparison is free and reported beside the result: C2 restricted to k=5 retrieves exactly C1's tables.

**Reference-complete: 36/49**, against C1's 33/49. Narrowing converted **3** questions from incomplete to complete: B01, T26, T35. Regressions (complete at C1, incomplete at C2): **none**.

The reference-incomplete set under C2's own manifest — measured under C2, not inherited:

| question | missing reference tables | in the 13? |
|---|---|---|
| R01 | trade_party, visit_activity | — |
| R03 | producer | yes |
| T02 | territory_assignment_history | yes |
| T04 | product_sku, visit_activity | — |
| T05 | trade_party | — |
| T06 | account_product_performance, account_target_plan | — |
| T09 | invoice_line, portfolio, vintage | — |
| T11 | territory, territory_assignment_current | — |
| T16 | order_line | — |
| T20 | sales_organization, territory, territory_assignment_current | yes |
| T25 | label, product_sku, vintage | — |
| T31 | producer | yes |
| T40 | party_contact_permission, trade_party | yes |

**Register retrieved: 5/49** (C1: 1/49). Narrowing frees enough budget that the register wins a slot more often; it still competes as an ordinary chunk under the stated policy.

**Baselines this run is measured against**: accuracy C0 48.6% / C1 33.1%; false refusals C0 0 of 245, **C1 53 of 245** — C1 is the refusal baseline now, and the omission marker (`- (N further columns omitted)`) is a stated risk of raising it further, watched not tuned. Falsifier membership unchanged and corrected: the 13 zero-pass and the 5 borderline, by name.


### C2 measured — narrowing bought recall and cut refusals, and lost a question to a dropped column

Run file `eval/runs/stage4/C2_raw.jsonl`, 275 calls, 0 errors, order hash `6146ae72add9`,
manifest sha `13656859b159`, k=10, column narrowing on, same 6,500 budget.

| | C0 | C1 | C2 |
|---|---|---|---|
| answerable | 48.6% | 33.1% | **34.7%** |
| contested 16 | 7/16 | 36.2% | **37.5%** |
| reference-complete | 49/49 | 33/49 | **36/49** |
| rate on the complete set | 52.8% | 49.1% | **47.2%** |
| rate on the incomplete set | 36.9% | **0.0%** | **0.0%** |
| false refusals | 0/245 | 53/245 | **20/245** |
| register retrieved | 49/49 | 1/49 | 5/49 |
| prompt tokens | 8,811,550 | 1,453,470 | 1,639,290 |
| cost | $2.707 | $0.485 | **$0.548** |

**Narrowing converted headroom into recall, as predicted.** Reference-complete 33 → 36;
B01, T26 and T35 crossed from incomplete to complete, and **nothing regressed the other
way**. The pre-registration held exactly.

**And it cut refusals by 62%**, 53 → 20, which was the opposite of the stated risk. The
omission marker was expected to *raise* refusals by advertising an incomplete schema; instead
the refusal rate fell on both sides of the split:

| | C1 | C2 |
|---|---|---|
| refusal rate, reference-complete | 10.9% | **6.1%** |
| refusal rate, reference-incomplete | 43.8% | **13.8%** |

The 4x concentration on incomplete-reference questions at C1 narrows to 2.3x at C2. Reading
that with the recall gain: most of C1's refusals were the model correctly detecting tables it
did not have, and giving it three more complete contexts plus a shorter, denser block removed
most of the trigger. **The marker did not teach the model to refuse.**

**Accuracy still sits 13.9 points below C0**, and the conditioning says why in the same shape
as C1: on the 13 questions whose references are still missing, C2 scores **zero, every
question, every run**. The complete-set rate (47.2%) is inside C0's band on the same set
(52.8%) but did not improve on C1's 49.1% — narrowing bought *coverage*, not *quality*.
**Both of those comparisons sit below what this design can resolve.** The detection floor is
**10–12 questions — 20 to 24 percentage points — at 80% power**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1); **it is computed at n=49 pairs and
this complete set is 36 questions, so the figure is indicative here and not exact.** "Inside
C0's band" and "did not improve on C1" are therefore statements about the instrument, not
findings that the three configurations score the same.

**Cost went UP against C1** — $0.548 vs $0.485 — because k=10 spends the saved tokens on more
tables rather than banking them. That is the intended trade and it is a 4.9x reduction against
C0, not the 5.6x C1 achieved. If the goal were minimum cost, C1 at k=5 wins; if it is recall
per token, C2 does.


#### T37's three acts, and what they do to the falsifier population

The same question, three configurations, three different outcomes — each with a measured
cause, none of them about what the model knows:

| config | result | why |
|---|---|---|
| **C0** | 0/5 | `PASS_WRONG_SHAPE` in 4 of 5 — **the result was right**; the shape assertion rejected the path. It joined `visit_activity` and got the correct count |
| **C1** | 4/5 | only the sanctioned path was in context — `rep_quarter_summary` retrieved, `visit_activity` not — so the tempting alternative was simply absent |
| **C2** | 0/5 | narrowing dropped `completed_visit_count`, the column the reference sums; the model fell back to `visit_count`, which is trap 36 |

**T37 never demonstrated a knowledge limit.** Its outcome tracked which tables and which
columns happened to be in the prompt. It entered "the 18 that pass on no model" because it
scored zero on every model — an **outcome-defined** membership, not a diagnosed one.

**At least two of the thirteen zero-pass questions are shape artifacts rather than knowledge
limits: T18 and T37**, both `PASS_WRONG_SHAPE` at C0 — right result, rejected path. That is
2 of 13 known; the remaining eleven were genuine wrong results at C0 and none has moved.

> **Footnote the falsifier population carries from here on.** The prediction is stated over
> the 18, and the 18 were selected by outcome across three models. Outcome-selection cannot
> distinguish *the model does not know this* from *the grader does not accept this route*.
> A future firing on a member that was `PASS_WRONG_SHAPE` at C0 is weaker evidence than a
> firing on one that was `FAIL_WRONG_RESULT`, and should be reported with that distinction
> attached rather than as a bare count.

#### The falsifier un-fired, and the reason is a C2 defect

**T37 went 4/5 at C1 to 0/5 at C2**, all five `FAIL_WRONG_RESULT`. The C1 hypothesis — that
C1 helped by not retrieving `visit_activity` — **is wrong**: `visit_activity` is absent from
C2's context too. Measured cause:

> **C2's narrowing dropped `completed_visit_count` from `rep_quarter_summary`.** Two columns
> of twenty were omitted and one was the measure the reference uses. The model fell back to
> `visit_count` — which is trap 36 — on all five runs.

None of the four keep-criteria saved it. It is not a key and not a date; the question ("How
many different accounts did our reps see this quarter?") contains no token matching
`completed_visit_count`; and the 50%-or-8 floor was already satisfied at 18 of 20, so the
top-up never reached it. **The floor protects against narrowing too far, not against
narrowing the wrong column** — and on a wide block a floor of 50% still permits dropping the
one column that answers the question.

This is the exact risk stated in the plan before the run: *dropping the right measure column
converts a wrong-column failure into a guaranteed failure*. It is recorded as measured, not
tuned away — no criterion was added afterwards to rescue T37, because a keep-rule fitted to a
question that failed is a rule fitted to the answer key.

**So the C1 falsifier firing is now doubly unexplained.** C0 got T37's result right and was
rejected on shape; C1 passed it; C2 fails it on a dropped column. The one thing measured
across all three is that T37's outcome is driven by which columns and tables happen to be in
context, not by anything the model knows. Its membership in "the 13 that pass on no model"
was always an artifact of the shape assertion.


#### C2's verdict — a measured negative result, and it is closed

| | C1 | C2 | direction |
|---|---|---|---|
| reference-complete | 33/49 | **36/49** | better |
| false refusals | 53/245 | **20/245** | better |
| answerable pass rate | 33.1% | 34.7% | flat, and **-13.9 against C0** |
| complete-set pass rate | 49.1% | **47.2%** | worse |
| cost | $0.485 | $0.548 | worse |

**Narrowing improves retrieval and damages generation.** It found three more complete
reference sets and cut refusals by 62%, and on the questions where retrieval already
succeeded it scored *lower* than C1 — because the mechanism that saves tokens is the same
mechanism that can remove the answering column (**D19**, measured on T37, where
`completed_visit_count` was one of two columns dropped from twenty).

**As implemented, at this budget, the trade is negative.** The retrieval gains do not reach
the pass rate, and the generation loss is caused by the narrowing itself rather than by
anything upstream.

> **C2 stands as a measured negative result and is closed. No C2 variant runs unless D19's
> trigger fires** — and D19's trigger requires the keep-rule to be redesigned against the
> whole question set and measured on all 49, not repaired against T37. A criterion invented
> after seeing which question failed is fitted to the answer key, and v4 is the standing
> measurement of what that costs: 19 points, for a rule aimed at one metric in isolation.

---


### C3 dry run — gate and expansion measured before any API call, 2026-08-07

Graph built from `docs/schema.md`'s declared joins: **103 edges, 8 self-loops, 40 tables**,
`calendar_date` degree 2. The negative control is asserted, not assumed — the DDL carries
**99** FOREIGN KEY constraints and **zero** touching `calendar_date`, so a build from
`duckdb_constraints()` would sever exactly the edges expansion exists to traverse.
`eval/stage5/fkgraph.py` fails the build if either number moves.

#### The gate, as calibrated — a poor classifier, reported as measured

Thresholds from the **answerable distributions only**; the 6 DECLINE questions were held out,
so the matrix below is a test rather than a fit.

```
theta_nm = 8.2398  (5th pct of bm25_top)      theta_ag = 0.1111  (25th pct of agreement)

labels over 55:   CAN_ANSWER 9    PARTIAL 45    NO_MATCH 1
NO_MATCH recall on the 6 DECLINE:  0/6   (D01 D03 D04 D05 -> PARTIAL, D02 D06 -> CAN_ANSWER)
false NO_MATCH on the 49:          1     (T40)
```

**The gate does not classify. It labels 45 of 55 `PARTIAL` and fires `NO_MATCH` exactly once
— on an answerable question.** Its one decline is a false one. The structural signals
available before a model call do not separate "the corpus cannot answer this" from "retrieval
returned a mediocre set": D01–D06 retrieve plausible-looking connected table sets, because the
tables they name *exist* — what is missing is a column or a concept, which the FK graph and
BM25 scores cannot see.

**Not tuned.** The thresholds were fixed before measurement and are left alone. Iterating them
against the six DECLINE questions would fit the decline path to the answer key, which is
exactly what v4 measured the cost of. The finding is that this signal set is insufficient, and
that is reportable as it stands.

#### Expansion — 4 of 30 missing tables recovered, 0 of 16 questions completed

| | |
|---|---|
| missing (question, table) pairs at C1 | **30** |
| recovered by one-hop expansion | **4** — T09 `product_sku`, T25 `label`, T40 `trade_party`, R01 `trade_party` |
| questions made reference-complete | **0 of 16** |
| added tokens | median 238, max 2,113 |

Every recovery was partial: no question got *all* its missing tables, so none crossed to
complete and none can convert to a pass.

#### Which hop failed — three buckets over the 26 UNRECOVERED pairs

The approval asked for topology vs policy. The policy bucket splits again under measurement,
and the second half is a flaw in the expansion ranking rather than in the corpus.

**30 missing pairs = 4 recovered + 26 unrecovered.** An earlier version of this table counted
the 4 recovered pairs among the failures and reported RANKING as 11; corrected below, and
`eval/stage5/c3_dryrun.py` now asserts the three buckets plus the recovered count sum to the
total rather than leaving the arithmetic to prose.

| bucket | n | what it means | can C3 fix it? |
|---|---|---|---|
| **recovered** | 4 | expansion admitted the table | — |
| **TOPOLOGY** | 9 | no FK partner of the missing table was retrieved | **No** at one hop |
| **BUDGET** | 10 | partner retrieved, table was a candidate, **no room left** | Only by changing the budget |
| **RANKING** | 7 | partner retrieved, **room existed**, out-ranked | **Yes** — the policy, not the corpus |

**TOPOLOGY (9).** All four tables the approval flagged behave as predicted. Degree-2 tables
are reachable only if fusion already retrieved one of their two partners:
`territory_assignment_history` (T02), `territory_assignment_current` (T11, T20),
`sales_organization` (T20) all hang off `field_representative`/`territory`, neither retrieved.
`product_hierarchy_flat` (T26) has **degree 1** — its single partner `product_sku` was absent,
so nothing could reach it.

**BUDGET (10).** C1's base fill leaves a median of **1,008 tokens** of headroom, and **11 of
49 questions have under 500** — less than one median table block (598). `producer` costs 238
and would have recovered T31 and R03; both had 203 and 227 tokens left. B01 had **3**.

**RANKING (7) — the bucket that indicts the design I proposed.** These tables fit and were
passed over:

```
T40  party_contact_permission   323 tok, 2,127 headroom, candidate rank 16
T09  portfolio                  179 tok, 1,467 headroom, candidate rank  8
T09  vintage                    435 tok, 1,467 headroom, candidate rank  2
T04  vintage                    435 tok, 1,263 headroom, candidate rank  3
T11  territory                  527 tok,   821 headroom, candidate rank  2
```

**Bridge-score-first ranking systematically deprioritises exactly the tables A2 says matter.**
The under-documented seven are small and peripheral — degree 1–2 — so they bridge nothing and
lose to hub tables that connect many components. The policy was designed to repair
disconnected sets, and it does; it was not designed to reach leaves, and it does not.

#### The degraded seven, with the interval and not without it

```
(question, table) pairs needing one of the seven : 7
retrieved before expansion                       : 3/7
retrieved after expansion                        : 3/7    Wilson 95% [0.16, 0.75]
   (a binomial interval on a proportion, n=7 — not a config-vs-config difference,
    so the fixed-question/clustered distinction does not apply to it)
```

**Expansion moved the degraded-seven metric by zero.** `portfolio` (T09) and
`party_contact_permission` (T40) sat in the RANKING bucket with room to spare; `producer`
(T31, R03) sat in the BUDGET bucket, 238 tokens against 203 and 227 of headroom. The interval
spans **59 points on n=7** — the caveat carried in from `build_map.md` was the right one, and
a point estimate here would be reporting noise.


### C3 pre-registration — stated before any generation call, 2026-08-07

**No C3 manifest is frozen and no generation has run.** The dry run measured the gate and the
expansion policy on C1's frozen retrieval; both underperform, and freezing a manifest now
would pre-register a configuration already measured not to work. The pre-registration below
therefore states what C3 *would* be measured on, and the falsifier it would carry, so the
decision to run or to redesign is made against a written expectation either way.

**Falsifier — from C3's own accounting, not C1's or C2's.** If C3 runs as designed, its
reference-complete set is C1's 33 **unchanged**: expansion completed 0 of the 16 incomplete
questions, so C3's manifest would carry the same 33/49 with 4 extra tables in 4 contexts.
The falsifier clauses stand as written — three or more of the 18 at majority-pass, or any of
the 13 measured at zero — with the membership unchanged.

> **T18/T37 footnote, carried.** Both were `PASS_WRONG_SHAPE` at C0 — right result, rejected
> path — so their zero-pass membership is outcome-defined rather than a knowledge limit. A
> C3 firing on either is weaker evidence than a firing on a `FAIL_WRONG_RESULT` member and is
> reported with that distinction attached, never as a bare count.

**The prediction, from what is measured rather than from hope:**

> **C3 as designed will not move the pass rate, and the reason is now measured rather than
> predicted.** Completeness is the mechanism by which retrieval converts to accuracy — at C1,
> reference-complete questions scored 49.1% and incomplete ones scored **0.0%, all 16, all
> five runs**. Expansion completed **none** of the 16. With completeness flat at 33/49, the
> expected pass rate is C1's 33.1% plus noise.
>
> **The two directions that would disprove this**, both stated in advance:
> 1. The four partially-recovered contexts (T09, T25, T40, R01) pass anyway — meaning a
>    question can be answered without every table its reference uses, which would say the
>    reference sets are wider than the questions need.
> 2. The added tables **cost** passes on questions that were already complete — the D19
>    mechanism in reverse: wider context, more plausible wrong paths. C0's 32k prompt is the
>    existence proof that more context can lower accuracy, and the four expanded contexts are
>    the only places C3 differs from C1, so any loss there is attributable.
>
> Either outcome is a finding. What would *not* be a finding is a headline delta over 49,
> which cannot separate these.

**Refusal accounting.** Gate declines (`NO_MATCH`, no API call) are counted and reported
**separately** from model refusals and never pooled with them: C0 0/245, C1 53/245, C2 20/245
are model refusals; a gate decline is a different event with a different cause. As calibrated
the gate would decline exactly one answerable question (T40) and none of the six DECLINE
questions — a guaranteed loss of one question and no gain.


### C3 redesign — pre-registered before measurement, 2026-08-07

Three decisions taken on the dry run's evidence. **The decision criterion is fixed here,
before the redesign is measured**, so the outcome cannot be read after the fact:

> **A C3 generation run happens if and only if the redesign makes at least 3 questions newly
> reference-complete.** Fewer than 3, and C3 closes as a measured null with the dry-run
> tables as its writeup. **Completeness is the target. The pass rate is not consulted, not
> optimised against, and not looked at until after the run/no-run decision is made.**

#### 1. Expansion ranking — leaf-reach, replacing bridge-only

The dry run showed bridge-score-first deprioritising exactly the tables A2 says matter:
peripheral, thinly documented, degree 1–2, so they bridge nothing and lose to hubs.
`party_contact_permission` sat at candidate rank 16 with 2,127 tokens of headroom.

New ranking, by principle:

1. **adjacency count** to the retrieved set — how many retrieved tables point at it. Evidence
   of relevance that does not require the candidate to be lexically findable.
2. **cost ascending** — under a hard budget, cheap candidates maximise coverage per token.
3. **bridge score** — demoted to a tiebreak; repairing disconnection is still worth something.
4. fused rank, then chunk id, for determinism.

> **Honest statement of the fitting risk.** I already know the degraded seven are among the
> smallest blocks, so "cheap first" is not an a-priori choice — it is informed by the
> measurement it will be judged against. The guards are that the rule is stated before it is
> run, applied uniformly to all 49 rather than per question, contains no table name or
> question id, and is judged against a criterion fixed above. That is weaker than a genuine
> a-priori design and is recorded as such.

#### 2. The gate — NO_MATCH abandoned, and what remains is a headroom check

`NO_MATCH` is removed from C3. Measured basis: **0/6 recall on the held-out DECLINE
questions, and its single firing was a false decline on an answerable one (T40).**

**The mechanism, and it is not a threshold problem.** The signals available before a model
call are **table-grained**: which table blocks scored, whether they interconnect, how the
rankers agree. The six DECLINE questions fail on **column-grained or concept-grained
absences** — the tables they name exist and retrieve cleanly, and what is missing is a column,
a value, or a relationship the warehouse does not model. A table-grained signal set cannot
observe a column-grained absence. Re-thresholding cannot fix a signal that does not measure
the thing.

This sits beside the constraint that produced it: the model's refusal *text* was the only
column-grained signal available and it is unusable, measured — T08 invented a dependency on
`field_representative` it did not have, B01 described the contents of `trade_party`, a table
it was never shown. So C3 has no admissible route to a sufficiency verdict: the structural
signals are the wrong grain, and the model's explanation is unreliable.

> **What remains is named honestly: C3's gate is a budget-headroom check, not a sufficiency
> classifier.** It decides whether there is room to expand, nothing more. No `CAN_ANSWER` /
> `PARTIAL` / `NO_MATCH` label is emitted, no question is declined by structure, and the
> matrix rows for those labels are retired rather than left reading as if a classifier exists.

#### 3. Reserve-for-expansion

The BUDGET bucket was 10 of 30 misses: C1's base fill leaves a median of 1,008 tokens and
**under 500 on 11 of 49**, so expansion frequently had nowhere to go. `producer` costs 238
and T31 had 203 left.

Policy: **base fill stops at `BUDGET - RESERVE`; expansion spends the reserve.**
`RESERVE = 1,200` gemini-est ≈ two median table blocks (median 598), fixed here before
measurement. Unspent reserve is not returned to the base — the base set is frozen at its
smaller size either way, so the comparison is clean.

**The cost is stated in advance and must be measured, not assumed**: a smaller base fill can
drop a reference table that C1 retrieved. The measurement therefore reports **both**
directions — questions made complete by expansion, and questions made incomplete by the
smaller base — and the net is what the ≥3 criterion is applied to.


### C3 redesign measured — 1 newly complete, criterion not met, C3 closes

Measured 2026-08-07 against the criterion fixed **before** the measurement.

```
reserve 1,200   base cap 5,300   budget 6,500   k=5   ranking: leaf-reach

reference-complete   C1 33/49  ->  redesign 34/49
  newly complete      1   T16
  newly INCOMPLETE    0   —          (the reserve cost nothing)
  net                +1

CRITERION: run iff >= 3 newly reference-complete   ->  1  ->  NO RUN
```

**C3 closes as a measured null.** No generation run, no manifest frozen, no API call. The
pass rate was not computed and did not enter the decision, as pre-registered.

Two of the three changes did what they were meant to. **Reserve-for-expansion cost nothing**
— zero questions regressed from the smaller base fill, against a stated risk that it might —
and expansion now admits a median of 3 tables where before it admitted none. **The degraded
seven moved 3/7 to 4/7** (`portfolio` recovered for T09), Wilson 95% [0.25, 0.84] — a binomial
interval on a proportion at n=7, to which the fixed-question/clustered choice does not apply:
still an interval spanning 59 points, still not a result.

#### Why `producer` misses for the third time, and it is the ranking's turn to be at fault

`producer` costs 238 and was a candidate for both questions that need it. Measured:

```
R03  added label(632) + product_sku(743) = 1,375 of reserve; 142 left. producer at rank 3.
T31  added sales_region(391) + product_sku(743);             142 left. producer at rank 3.
T40  added trade_party(1,586) + territory(527);               14 left. p_c_permission rank 4.
```

In all three the wanted table is an **adjacency-1 leaf** costing 238–323, sitting behind
adjacency-2 and adjacency-3 candidates costing 527–1,586 that consume the reserve first.

**Bridge-first failed for this reason and adjacency-first fails for the same reason.** Both
put a relevance proxy ahead of cost, and every relevance proxy available — bridge score,
adjacency count, fused rank — is a measure of how *central* a table is. The tables retrieval
misses are peripheral by construction: that is what makes them lexically unreachable, and it
is what places them below the cut of any centrality-ordered list. **A ranking that orders by
centrality cannot prioritise the periphery. Two designs have now demonstrated it.**

#### What this says about C3 as a component

FK expansion is not the mechanism the incomplete set needed. Of C1's 30 missing
(question, table) pairs, **9 were unreachable at one hop at all** — no FK partner retrieved,
including `product_hierarchy_flat` at degree 1 — and the rest sit behind a reserve that any
centrality-ordered ranking spends on hubs. Expansion completed **1 of 16** questions after
redesign, and completeness is the only channel through which retrieval reaches accuracy:
at C1, complete questions scored 49.1% and incomplete ones scored **0.0%, all 16, all five
runs**.

Stage 5's arc is stated once, in **Stage 5 — closing summary** below. It is not restated
here: an earlier version of this paragraph ended the stage a second time and did so with a
claim the later measurement refuted — that *every* ordering the pipeline can compute is a
centrality measure. Dense retrieval is not, and the closing summary carries the corrected
mechanism together with the counter-measurement that stops it becoming "retrieval does not
work".


## Stage 5 — closing summary, recorded 2026-08-07 before the C4 measurement

**C1 is cheap and lossy. C2's narrowing trades generation for coverage. C3's expansion cannot
reach what fusion misses.**

**The mechanism, corrected.** An earlier version of this summary said "every ordering the
pipeline can compute is a centrality measure". That is refuted by the pipeline's own
measurement and is withdrawn: **dense retrieval is not centrality-bound** — on the seven
deliberately under-documented tables it reaches median rank **2 of 40**, and rank 1 on three
of seven. The corrected statement:

> **The lexical and graph orderings are centrality-bound; the dense ordering is not; and
> RRF's equal weighting re-buries what dense finds.** BM25 scores vocabulary overlap, which
> the seven lack by design (median rank **34 of 40** — anti-informative, not merely weak). FK
> expansion ranked by bridge score and then by adjacency count, both centrality proxies, so
> adjacency-1 leaves of 179–343 tokens sat behind hubs of 527–1,586 that consumed the reserve.
> Dense reads the seven correctly. Fusion then averages a correct ranker with a blind one and
> lands at median **10**, which is how the tables the corpus was built to hide end up outside
> the budget.

**And the counter-measurement, because the corrected story is not "use dense alone":**

```
strict reference-complete, k=5 + budget:   RRF fused 33/49    dense only 30/49
dense-only wins  3  (T31, T35, B01)        dense-only loses  6  (T01, T08, T23, T27, T30, T38)
```

**RRF earns its keep overall** — it is 3 questions ahead, and it loses twice as often as it
wins when replaced by dense alone. The defect is specific: equal weighting is wrong for the
population where one ranker is blind by construction, and right almost everywhere else. That
is a targeted fix (D21), not a replacement, and it is why the ending is one sentence and not
"retrieval does not work".

| config | measured | cost vs C0 |
|---|---|---|
| **C1** | 33.1%, reference-complete 33/49, incomplete set **0.0%** all 16 all 5 runs | 5.6x cheaper |
| **C2** | 34.7%, complete 36/49, refusals 53 -> 20, but complete-set rate 49.1% -> 47.2% (D19) | 4.9x cheaper |
| **C3** | **not run** — 1 newly complete against a pre-registered 3; gate 0/6 on held-out DECLINE | $0 |

### The C4 distinction, and why it is not simply the fourth negative

**A cross-encoder is the first NON-centrality ordering in the pipeline.** It scores a
(question, table-block) pair directly rather than ranking a table by how well-connected or
how well-described it is. That is exactly the failure mode C1–C3 share, so C4 is not another
instance of it — it is the one component whose ordering principle differs.

**But a reranker cannot admit what the candidate list does not contain.** It reorders fusion's
returns; it does not search. So C4's viability is a property of fusion's output that can be
measured for **$0, before any C4 code exists**.

> **PRE-REGISTERED, before the measurement is run.** For every reference table that
> budget-fill did not admit — C1's 16-question missing set plus the degraded-seven misses —
> report its raw fusion candidate rank, and its BM25-only and dense-only ranks.
>
> **C4 is planned only if >= 5 of the missed reference tables sit within fusion's top-15 for
> their own question.** Close enough that a pairwise scorer could plausibly lift them past
> centrality-favoured hubs and into the budget.
>
> **Below 5, C4 closes as a measured null at $0**, with the rank table as its writeup: a
> reranker cannot admit what the candidate list does not contain, and the finding would be
> that fusion does not merely mis-order the missed tables — it does not return them.


### C4 go/no-go measured — criterion met 23 of 30, C4 is planned

Measured 2026-08-07 against the criterion fixed before it ran. Fusion ranks over 40 table
chunks; window top-15; 30 missed (question, table) pairs at C1.

```
within fusion top-15: 23 of 30      CRITERION: >= 5  ->  PLAN C4
median rank of a missed table:  fusion 9   bm25 13   dense 13
```

**The missed tables are on the list a reranker would see** — median fusion rank 9 of 40, and
23 of 30 inside the window. Fusion does not fail to *return* them; it fails to rank them
above the centrality-favoured hubs that consume the budget. That is precisely the failure a
pairwise scorer addresses, and it is why C4 is not the fourth instance of C1–C3's mechanism.

**This reverses the scepticism recorded at C3's close.** That note reasoned that a
cross-encoder "reranks the same centrality-ordered candidate list" and asked for C4's
justification to be restated. The reasoning was sound and the premise was wrong: the list
contains the targets. Measured, not argued.

The seven outside the window: T25 `product_sku` (16), T09 `invoice_line` (17), T25 `vintage`
(23), T04 `product_sku` (24), T11 `territory_assignment_current` (24), T09 `portfolio` (25),
T40 `party_contact_permission` (31). **A reranker cannot help these** and they bound C4's
ceiling in advance.

#### The finding underneath it: RRF is destroying dense's correct answer

Every (question, table) pair whose reference needs one of the seven under-documented tables:

| q | table | bm25 | dense | fusion |
|---|---|---|---|---|
| T09 | portfolio | 35 | 14 | 25 |
| T31 | producer | 34 | **3** | 12 |
| T40 | party_contact_permission | 37 | 22 | 31 |
| R03 | producer | 34 | **1** | 10 |
| B02 | producer | 8 | **1** | 3 |
| B07 | portfolio | 2 | **1** | 1 |
| B07 | producer | 5 | **2** | 3 |

```
degraded seven (7 pairs)   median:  bm25 34   dense  2   fusion 10
  fusion worse than dense alone on 6 of 7 pairs
the other 33 (72 pairs)    median:  bm25  3   dense  4   fusion  3
  fusion worse than dense alone on 7 of 72 pairs
```

**On the under-documented tables BM25 is not merely weak, it is anti-informative** — median
rank 34 of 40, near the worst position available — because those tables were built with terse
descriptions and therefore have no vocabulary to match. **Dense reads them correctly**: median
rank 2, and rank 1 on three of seven. **RRF then averages a correct ranker with a blind one
and lands at 10.**

This is A2's hypothesis confirmed from the opposite direction. A2 asked whether the seven are
unreachable by lexical search; they are. What the measurement adds is that they are *reachable
by dense retrieval*, and that the fusion step is what loses them. On the other 33 tables
fusion costs nothing (worse than dense on 7 of 72), so the damage is specific to exactly the
population the corpus was built to expose.

**Not acted on in the session that found it.** A weighted or per-query-adaptive fusion is an
obvious candidate and would be a change to C1's retrieval, judged against a measurement that
already showed which tables it needs to lift. That is the D19/D20 error. Parked as **D21**
with its own trigger and its own pre-registration requirement.


### C4 pre-registration — committed before any C4 measurement, 2026-08-17

**Input, fixed:** the reranker's candidate set is `BM25 top-15 ∪ dense top-15` per question,
deduped, table chunks only. Median 21 candidates of 40. No fusion weight is changed (D21 stays
parked and independent), no table is named, and fusion's rank is retained **only** as the
tie-break inside the reranked list. `_preamble` and `_register` are never reranked and never
evicted, so `register_retrieved` keeps its C1/C2 meaning.

**Ceiling, verified not assumed:** 27 of the 30 C1-missed pairs are inside the union. Three are
absent from *every* union and are named in advance — **T04 `product_sku`, T11
`territory_assignment_current`, T40 `party_contact_permission`** — so those three questions can
never complete under C4. **Completeness ceiling = 33 + (16 − 3) = 46/49.**

**Prediction:** reranking lifts peripheral reference tables above hub tables into budget, and
completeness lands materially above C1's 33/49.

> **GENERATION-RUN CRITERION: run iff completeness ≥ 38/49** — five or more questions
> recovered, the same bar C3 failed at 1. Below 38, C4 closes as measured with no generation
> call.

**Falsifier**, from C4's own frozen manifest: the 13 zero-pass and 5 borderline by name, with
the **T18/T37 footnote** carried — a firing on a member that was `PASS_WRONG_SHAPE` at C0 is
weaker evidence than one on a `FAIL_WRONG_RESULT` member and is reported with that distinction
attached, never as a bare count.

**Refusal baseline** for comparison: C1 53/245, C2 20/245. **C4 has no decline path** — no
gate, no `NO_MATCH` — so any refusal is the model's own and directly comparable.

**Degraded-seven reporting rule:** the metric is exercised on **3 tables across 6 questions**,
95% CI [0.25, 0.84] at C1. C4's result is reported with that n **inline on the same line**,
never as a bare fraction.

#### Both branches of the completeness→pass question, named before either can be rationalised

The stage's open question is whether completeness converts. Both outcomes are publishable and
both are written down now:

> **BRANCH A — completeness ≥ 38/49 AND the recovered questions pass.** Retrieval reaches the
> periphery *and it converts*. This would be **the first positive retrieval result of stage 5**,
> after C1 (−15.5), C2 (−13.9) and C3 (not run). It would mean the missing tables were the
> binding constraint all along and that a non-centrality ordering is what finds them.
>
> **BRANCH B — completeness ≥ 38/49 AND the pass rate does not move.** Retrieval is
> **exhausted as an accuracy lever**. The recovered tables were never the constraint, which
> confirms the stage-4 knowledge-shaped finding — three models across two labs failing the same **[OVERTURNED 2026-08-23 — see "OVERTURNED" in this file's stage-4 section; the diagnosis is corrected, this line is left as written.]**
> 18 with the entire schema in the prompt — and leaves **C5 exemplars as the only remaining
> mechanism** in the matrix that supplies new information.

Branch B is the outcome the standing prediction expects (*C1–C4 move 0 of the 18*). Naming it
in advance is what stops it being reported as a disappointment rather than as the confirmation
it would be. Branch A would be a **correction** to that prediction, recorded as one.

#### Two errors inside this pre-registered block, corrected beside it and not in it

The block above is pre-registered text and is left byte-for-byte as it was committed at
`29fd1fd`. Both errors were found by the cold certification at `f7518e2`
(`docs/validator_stage5_tick.md`) and are recorded here rather than edited away.

- **The degraded-seven reporting rule quotes the wrong interval.** It states "95% CI
  [0.25, 0.84] at C1". MEASURED: Wilson 95% for **3/7 is [0.16, 0.75]**; **[0.25, 0.84] is
  Wilson(4/7)**, which is the *C3-redesign* figure from 350 lines earlier, not C1's. C1's
  degraded-seven measurement is 3/7 and its interval is [0.16, 0.75] — which is what this file
  prints at the C3 dry run and again at C4's result. The reporting *rule* — carry the n inline,
  never a bare fraction — was honoured; the number attached to it was the wrong config's.
- **Branch B's wording claims more than Branch B can establish.** It reads "Retrieval is
  **exhausted as an accuracy lever** … leaves **C5 exemplars as the only remaining mechanism**".
  A run over 49 hub-adjacent-recovering questions cannot establish either. The corrected
  statement of the branch, applied wherever Branch B is reported: **table-level recall is
  exhausted as an accuracy lever on hub-adjacent questions, and C5 exemplars are the next
  mechanism.** D21 and value sampling remain live and are not retired by this stage. A branch
  named in advance still has to be stated at the level its measurement can carry, and this one
  was not — which is a pre-registration defect, not a result defect.


### C4 measured, and four things recorded BEFORE the generation run — 2026-08-18

#### 1. The result is ON the bar, not over it

```
completeness  C1 33/49  ->  C4 38/49        criterion: run iff >= 38/49
```

**38 against a bar of 38.** One question fewer and C4 closes as a measured null with no
generation call at all. The criterion was fixed in advance precisely so a marginal result
could not be argued either way after the fact — it is honoured, and the marginality travels
with every conclusion drawn from the run. **Any statement of the form "C4 showed X" inherits
"on a completeness result that cleared its threshold by zero."**

#### 2. The degraded seven: zero recovery, and three orderings have now failed on them

```
3/7 -> 3/7 pairs   (n = 7 pairs, 3 tables, 6 questions)   95% CI [0.16, 0.75]
  T09 portfolio  missed    T31 producer  missed
  R03 producer   missed    T40 party_contact_permission  missed
```

**`producer` is inside the union for both T31 and R03 and the cross-encoder still ranks it
below 10 — while dense alone ranks it 1 and 3.** The reranker had it on the list, saw it, and
scored it low.

| ordering | what it does to the seven |
|---|---|
| **RRF fusion** | re-buries them — dense median rank 2, BM25 median 34, fused 10 |
| **FK expansion** | cannot rank them — adjacency-1 leaves lose to hubs under every centrality proxy |
| **cross-encoder** | does not score them highly — on the list, ranked below the cut |
| **dense alone** | **finds them** — median rank 2 of 40, rank 1 on three of seven |

**Three orderings have now failed on the same seven tables, and dense-alone is the only one
that finds them.** This is C4's actual contribution to the record, and it is **not what the
prediction anticipated**: C4 was predicted to lift the periphery, and it lifted a different
set. The population A2 built the corpus to expose is untouched.

#### 3. Branch A/B scope — stated before the run, because the run cannot answer the question

The five recovered questions — **B01, T02, T06, T26, T35** — are **hub-adjacent**. Their
missing tables were `trade_party`, `territory_assignment_history`, `account_target_plan`,
`account_product_performance`, `product_hierarchy_flat`, `ambassador_coverage_month`: ordinary
well-described tables that fusion happened to rank below the budget cut.

> **Whatever the generation run shows about those five, it does NOT answer whether reaching
> the under-documented periphery converts to passes.** That question is untouched by C4 — the
> periphery was never reached — and passes intact to **D21**, whose population is exactly
> `producer` at rerank rank >10 inside the union while dense ranks it 1 and 3.

Branch A and Branch B are therefore both scoped: they resolve whether *hub-adjacent*
completeness converts, not whether *peripheral* completeness converts.

#### 4. Two estimate corrections, both mine to have caught earlier

- **Runtime: 46 minutes, not "minutes."** The plan estimated ~2,900 forward passes and called
  it minutes on CPU. The pass count was right; the throughput assumption was not, because this
  machine has **one core** and `nproc` was never checked before the estimate was published.
- **Blocks over 512 tokens: 25 of 40, not 20.** The 20 came from a cl100k proxy; the real
  wordpiece tokenizer of the model actually being used says 25. The truncation audit used the
  real tokenizer, so its conclusion stands — but the figure quoted in planning was wrong by
  five blocks and was quoted as if measured.


## BRANCH B — stage 5's central result, measured 2026-08-18

C4 ran, 275 calls, $0.545, order hash `6146ae72add9`, graded against its own frozen manifest
`ec0581609ae9`.

```
                        C0        C1        C2        C4
answerable            48.6%     33.1%     34.7%     39.6%
reference-complete    49/49     33/49     36/49     38/49
cost                  $2.707    $0.485    $0.548    $0.545
```

**The result is the conditioned split, not the headline:**

| | n | C4 | C0 on the identical questions |
|---|---|---|---|
| reference-complete | 38 | **51.1%** | **51.1%** |
| reference-incomplete | 11 | **0.0%** | 40.0% |

> **TABLE-LEVEL RECALL buys nothing further on hub-adjacent questions AT THIS RESOLUTION.**
> On the 38 reference-complete questions C4 and C0 both score **97 of 190 records — 51.1%**,
> at five times less cost. **That is an exact count identity, not a demonstration of
> equivalence**: the paired 95% CI is **[−10.7, +10.7]** (no committed producer), 17 of the 38
> questions moved in both directions, and this design cannot resolve a difference smaller than
> **10–12 questions — 20 to 24 percentage points — at 80% power.**

**What that claim is, and is not.** It is a statement about *table-level recall*: giving the
model every table its reference query uses **buys nothing further that this design could
detect** on these questions — the floor being 10–12 questions of 49. It is
**not** a statement that a retrieved fragment is equivalent to the whole corpus — the B02/B06
correction below is the counter-example, where a convention documented on an unretrieved block
decides the answer.

**Aggregate parity is not pairwise equivalence.** The 97/190 identity is a **net**:

```
per-question deltas   +18 / -18 passes, across 17 of the 38 questions
paired 95% CI         [-10.7, +10.7] points on the 190-record base
                      (a PAIRED interval, not clustered; NO committed producer)
gained  T01 1->5  T15 1->5  T17 3->5  T36 3->5  T07 4->5  T03 2->3  T08 0->1  T37 0->2  B08 1->2
lost    B02 5->0  B06 5->1  T23 4->2  T22 2->0  T39 2->0  T27 5->4  T30 5->4  T06 2->1
```

**"Indistinguishable in aggregate" is fair; "equivalent" is not** — and "indistinguishable"
here means *below this design's 20–24 pp resolution*, not *shown to be the same*. Nearly half the questions
moved, in both directions, and the interval is wide enough to contain a ±10-point true
difference. The two numbers matching to the decimal is arithmetic, not identity of behaviour.

**Completeness converted below parity, and the headline delta is not all of its doing.**
+5 questions complete (33→38), +6.5 points (33.1%→39.6%). **The arithmetic was stated wrong
and is corrected here:**

```
the five recovered (T02 T06 T26 T35 B01)   11 of 25 = 44.0%,  not the prevailing 51.1%
  B01 5   T35 5   T06 1   T02 0   T26 0
C1's own 33 complete questions             C1 81/165  ->  C4 86/165   +5 records
five questions at 51.1% predicts           38.3%,  not 39.6%
```

Five recovered questions at the prevailing rate accounts for **+5.2 of the +6.5 points**. The
remaining **+5 records came from the 33 questions whose retrieval did not change** — generation
churn, not conversion. The earlier form, *"+6.5 points — the arithmetic of adding five
questions at the prevailing ~51% rate"*, attributed the whole delta to the five and gave them a
conversion rate they did not achieve. **Two questions got their missing tables and still scored
0/5** (T02, T26), which is the fact the parity phrasing hid.

**Two further corrections to how that was first stated.** "Lost 0" is true at **question level
only**; at **pair level C4 lost reference tables C1 had** — `T04` lost `label`, `T05` lost
`invoice_line`, `T16` lost `sales_order`. And **10 of the 11 gained passes come from just two
questions**, B01 (0→5) and T35 (0→5), **both of which C0 also passes 5/5**. So the gain is
retrieval catching up to C0 on two questions, not retrieval reaching anything new. The falsifier did not fire: 1 of the 18 at
majority-pass against a threshold of 3, and none of the 13 zero-pass.

> **Table-level recall is exhausted as an accuracy lever on hub-adjacent questions.** The
> tables retrieval was failing to deliver on *those* questions were never the binding
> constraint — supplying them buys the questions that were already answerable and no more.
> This is consistent with the stage-4 knowledge-shaped finding (three models, two labs, **[OVERTURNED 2026-08-23 — see "OVERTURNED" in this file's stage-4 section; the diagnosis is corrected, this line is left as written.]**
> ~3,500 reasoning tokens, all failing the same 18 with the whole schema present).
>
> **The broad form — "retrieval is exhausted as an accuracy lever" — is withdrawn.** It was
> one level more general than the measurement. It stood here from `db8a589`, and from `807dd9a`
> it stood **beside** the narrow form 34 lines above it, neither marked as superseding the
> other — the two-endings defect this stage had already named once, reproduced by a correction
> that added the right statement without retiring the wrong one. Two things retrieval could
> still move were never
> tested: **the periphery** (3/7 → 3/7, n = 7 pairs, 95% CI [0.16, 0.75]; no configuration has
> ever put `producer` in front of T31 or R03, while dense alone ranks it 3 and 1) and **corpus
> representation** (varied exactly once, on one block, in A4 — and it made things worse).
>
> **C5 exemplars are the NEXT mechanism, not the only one.** They are motivated by what is
> measured: the same 18 fail under every config and every model tried, and T17/T27 give a
> specification that is already sitting in two committed run files. They are **not** the only
> remaining source of new information — **D21** (dense-weighted or per-query-adaptive fusion,
> whose population is exactly the periphery C4 failed to reach) and **value sampling**
> (`eval_limitations.md` entry 11: `SELECT DISTINCT` is one of only two routes to R03, T12,
> T31 and T40, whose reference literals appear **zero** times in `schema.md`) both supply new
> information and neither is an exemplar. **Both stay live parked work. This stage does not
> retire them, and saying "the only remaining mechanism" retired them by assertion.**

**Two caveats travel with this result and are not separable from it:**

1. **The 38 met its bar by zero margin.** The pre-registered criterion was ≥38/49 and the
   measurement was exactly 38. One question fewer and C4 closes as a null with no generation
   call. Every conclusion above inherits that marginality.
2. **The periphery was never reached.** The degraded seven went **3/7 → 3/7**, zero recovery
   (n = 7 pairs, 3 tables, 6 questions, 95% CI [0.16, 0.75]). The five questions C4 recovered
   were **hub-adjacent**. So this result says nothing about whether reaching the
   under-documented periphery would convert to passes — **that question is untouched and
   passes intact to D21**, whose population is `producer` sitting inside the union at rerank
   rank >10 while dense alone ranks it 1 and 3.

**False refusals: 30 of 245** (C1 53, C2 20, C0 0), across 11 questions, with no decline path
in C4 — these are the model's own. **Register retrieved 1/49.**

**Majority-pass losses vs C0: 7.** Four are retrieval misses (T04, T05, T16, R01); three are
generation failures with complete references (T23, B02, B06).

**One anomaly, surfaced rather than buried inside "not fired":** `T01` moved **1/5 → 5/5**.
It sits in the borderline five, so it triggers no clause. The other four borderline questions
all fell (T06 2→1, T11 2→0, T22 2→0, T39 2→0), so the set is roughly flat overall — which is
what the Poisson-binomial arithmetic said to expect. Recorded because a question going from
one pass in five to five of five deserves naming, not because it disproves anything.

## Stage 5 — the arc

**C1 retrieval is cheap and lossy** — 6× fewer tokens, accuracy unchanged where references
are complete, 0% where they are not. **C2 column narrowing improves retrieval and damages
generation** (D19: it dropped `completed_visit_count`, the column its own reference sums).
**C3 FK expansion cannot reach what fusion misses** — topology 9, budget 10, ranking 7 of 26
unrecovered — and structural sufficiency gating has no admissible route: 0/6 on the held-out
DECLINE questions, because the signals are table-grained and the absences are column-grained,
while the only column-grained signal available (the model's own explanation) is measured
unreliable. **C4 reranking recovers hub-adjacent tables and not the periphery**, and on the 38
questions where it delivered every reference table it scores what C0 scores on the same 38 —
97/190 both ways. The five questions it recovered converted at **11/25 = 44%**, below the
prevailing rate, and two of them (T02, T26) got their missing tables and still scored 0/5.
Four configs, ~$2 of generation, one mechanism throughout.

## CORRECTION — B02 and B06 are retrieval confounds, not belief failures

**The stage-6 flag written above this line was wrong and is replaced.** It said B02 and B06
"fail with complete references under C0, C1, C2 and C4 — four configs, everything present"
and put them at the front of the belief audit. Measured:

```
        B02    B06
C0      5/5    5/5      <- passes, with the whole schema
C1      0/5    0/5
C2      0/5    1/5
C4      0/5    1/5
```

**They pass at C0.** Three retrieval configs, not four, and the failure appears only when the
corpus is fragmented — which makes them the *opposite* of what was flagged.

**The mechanism is corpus representation, measured:**

```
schema.md:418   - country_of_origin — VARCHAR(3) —          <- description EMPTY
schema.md:125   trade_party.country_code   ... as a three-letter code.
schema.md:606   sales_region.country_code  ... as a three-letter code.

C0 wrote:  WHERE country_of_origin = 'ITA'     PASS
C4 wrote:  WHERE country_of_origin = 'Italy'   FAIL
```

`producer.country_of_origin` carries **no description at all**. The three-letter-code
convention exists only on `trade_party` and `sales_region` — and **B02's retrieved context
contains neither**, under C1 (`product_hierarchy_flat, depletion_measurement, producer,
label, _preamble`) or C4. C0 had the whole file, saw the convention, and wrote the code. Every
retrieval config saw a bare `VARCHAR(3)` and wrote the country name. B06 has the same shape:
`'HOM'` appears nowhere in the corpus and C0's route reached it through `trade_party`.

> **B02 and B06 are removed from the belief audit's front rank.** They demonstrate no false
> belief about the schema. They demonstrate that a convention documented on one block governs
> a column on another, and that fragmenting the corpus severs it. An exemplar would teach the
> wrong lesson here; the finding belongs to retrieval, not to stage 6.


## A4 — the register check C1 pre-registered and nobody ran. Pre-registered 2026-08-18

`docs/assumptions.md` A4 has been open since before C1: *"Report, per config, whether the
register was in the retrieved context"*, because register presence confounds every C1–C4
delta. It was reported — and never **tested**.

```
register retrieved:   C0 49/49    C1 1/49    C2 5/49    C4 1/49
```

**Every retrieval config was measured on a corpus that carries the trap annotations almost
never, against a baseline that carried them always.** That is a live confound in all three
retrieval results, and the B02/B06 correction just demonstrated the general mechanism —
content on an unretrieved block deciding an answer.

**Configuration: C4R.** C4's frozen retrieval, unchanged, with `_register` **pinned into
context for every question**. Nothing else moves — same union, same cross-encoder scores,
same budget-ordered hard stop, same order hash. The register is added before budget-fill so
it is never evicted; the remaining budget fills as C4 did. One run, 55 × 5, slot A, ~$0.55.

Same frozen-manifest discipline: `manifests/C4R.json`, its sha in every record, completeness
computed under C4R's own config.

#### Both branches, stated before the run

> **BRANCH R1 — pinning the register recovers questions.** Corpus representation is a **live
> lever**, and Branch B narrows further: what is exhausted is table-level recall, while *what
> the corpus says about the tables* still moves accuracy. Stage 6 would then **not** be the
> only remaining mechanism — a representation-aware retrieval config would be a real
> candidate, and D21 gains a sibling.
>
> **BRANCH R2 — it recovers nothing detectable** (a −3.0 point net, against a 20–24 pp floor). A4 **closes measured** rather than open. Branch B
> stands as restated, and stage 6 opens with the register confound **eliminated rather than
> assumed** — which is worth $0.55 on its own, because every C1–C4 number currently carries
> it as an unmeasured caveat.

**Measured at freeze, before the run: pinning costs 4 questions of completeness — 38 → 34.**
The register is 1,070 gemini-est tokens, roughly two median table blocks, and under the same
hard stop it evicts tables. So C4R is not a clean "add the register" test; it is "add the
register, lose four reference sets". Recorded here rather than discovered in the result.

**The conditioning is what separates the two effects**, and it is why the run is still worth
$0.55: comparing C4R against C4 **on the questions complete in both** isolates the register's
contribution from the eviction cost. A bare headline would confound them completely.

Reported conditioned on `reference_complete`, as standing, plus false refusals against C1's
53 / C2's 20 / C4's 30, and cost from `prices.py`.

**What this run cannot settle:** it pins one specific block. A null result closes the
*register* confound, not the general question of corpus representation that B02/B06 raise —
those turn on a convention sentence in `trade_party`, not on the register.


## A4 — CLOSED MEASURED, 2026-08-18. The register redistributes and nets to a difference below this design's resolution

C4R = C4's frozen retrieval with `_register` **pinned for every question** (49/49 against
C4's 1/49). 275 calls, $0.527, manifest `2ae03b26e92d`, order hash unchanged.

**The conditioned contrast — the 34 questions reference-complete under both configs**, which
was chosen as the read *before* the run because pinning was measured at freeze to evict four
reference sets:

```
C4    86/170 = 50.6%
C4R   81/170 = 47.6%        delta  -5 records,  -3.0 points
```

**Branch R2.** Pinning recovers nothing **that this design could detect** — the net is −3.0
points against a detection floor of 20–24 points, so no effect was found, which is not the same
as none existing. **A4 closes measured**, and every C1–C4 number sheds
the register confound as *eliminated* rather than assumed — the annotations were absent from
almost every retrieval prompt, and supplying them changes nothing on net.

### The churn is the finding, not a footnote

The net of −5 conceals **16 of the 34 questions moving, in both directions**. All 16, C4 → C4R
— the first published version of this table named twelve and read as an enumeration:

| gained (8) | lost (8) |
|---|---|
| T34 2→5 · B08 2→5 · B06 1→4 · T03 3→5 | **T17 5→0** · **T27 4→0** · T15 5→1 · T23 2→0 |
| T22 0→2 · T30 4→5 · T37 2→3 · T21 0→1 | T36 5→3 · T35 5→3 · B07 5→4 · T08 1→0 |

The four restored here are **T21 0→1** and **T37 2→3** gained, **T08 1→0** and **B07 5→4**
lost. None changes the −5 net or the count in the sentence above it; the table simply was not
the set it appeared to be.

**T17 went from 5/5 to 0/5 and T27 from 4/5 to 0/5, with complete references throughout.**
Adding 1,070 tokens of trap annotations to a context that already held every table the
reference needs destroyed two questions the model had been answering perfectly.

> **The correct statement is: the ambiguity register redistributes accuracy at question level
> and nets to noise. It is NOT "the register does not matter".** Nearly half the conditioned
> set moved. A configuration that changes the outcome of 16 of 34 questions is doing
> something substantial; what it is not doing is improving the total.
>
> **"Nets to noise" carries the same detection floor as the net it describes** — 10–12
> questions, 20 to 24 percentage points, at 80% power
> (`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1), **computed at n=49 pairs while
> this conditioned set is 34 questions, so the figure is indicative here and not exact.** The
> net of −5 is not shown to be zero; it is shown to be smaller than this design can see.

**False refusals 30 → 52** across 16 questions, with no decline path in either config — see
the standing finding below, of which this is the fourth instance.

### C4R's falsifier fired, on T37, and went unreported for one commit

MEASURED. `python3 eval/stage5/summary.py eval/runs/stage4/C4R_raw.jsonl C4R`:

```
clause 1 — >=3 of the 18 at majority-pass: 1 -> ['T37']   not fired
clause 2 — any of the 13 zero-pass at majority: ['T37']   DISPROVED    T37 3/5
```

The A4 write-up reported the conditioned contrast, the churn, false refusals and cost, and
omitted the falsifier entirely. C4R's unconditioned rate is also recorded here for the first
time: **33.9% (16.6/49, runs 16/16/19/15/17), −14.7 points against C0.** The conditioned read
was the pre-registered one and remains the result; that is not a reason for the headline and
the falsifier to be absent.

**T37 across every config measured in stage 5**, re-graded from the committed run files:

```
C0 0/5     C1 4/5  FIRES     C2 0/5     C4 2/5     C4R 3/5  FIRES
```

**This is the second falsifier firing of stage 5, not the third** — both are clause 2, both are
T37, at C1 and at C4R. A count of three does not survive the run files: C2 put T37 at 0/5 and
C4 at 2/5, neither of which reaches majority. T37 has four recorded *acts* (the three at
`#### T37's three acts` plus this one), and two of them are firings.

> **T18/T37 footnote, carried — and this is the third time it has done work.** T37 was
> `PASS_WRONG_SHAPE` at C0: the right result by a rejected path. Its membership in the 13
> zero-pass is therefore **outcome-defined, not a knowledge limit** — it entered the set
> because the grader refused its route, not because the model lacked anything. A falsifier
> firing on T37 is the weakest firing available: it can be produced by a config that changes
> which *route* the model takes without changing what it knows, which is precisely what C1 did
> (it removed `visit_activity` and with it the alternative route) and what pinning 1,070 tokens
> of trap annotations can do again. **Both stage-5 firings are on the one member whose
> membership was always an artifact, and neither is evidence that retrieval moved knowledge.**
>
> This is the argument for scoring the falsifier over the **eleven genuine `FAIL_WRONG_RESULT`
> members** as well as over the 13. Not changed here — the population is pre-registered and
> stage 5 is closed. Recorded as the thing stage 6's own falsifier should not inherit.

## STANDING FINDING — anything that raises the model's doubt about sufficiency costs answerable questions

Four independent measurements, four different mechanisms, one direction:

| # | change | effect on false refusals | denominator |
|---|---|---|---|
| 1 | **v4 decline-rule rewrite** — one prompt rule reworded | **0 → 128** | of 245; answerable rate 48.6% → 29.4% |
| 2 | **C1 context change** — whole schema replaced by retrieved fragments | **0 → 53** | of 245 |
| 3 | **slot B reasoning model** — same prompt, more deliberation | **0 → 1** | of **49** — one run, not five |
| 4 | **C4R register pinned** — trap annotations added to every prompt | **30 → 52** | of 245 |

**Row 3 previously read "lost 5 questions slot A passes, including B06 by refusal" — a
question-loss count under a column of refusal counts.** Slot B's measured false-refusal effect
is **1 of 49** (B06), the figure this file already records in the false-refusal baseline table.
The other four questions slot B lost (T35, T17, T36, T23) are wrong answers, not refusals, and
they belong to the slot-B comparison, not here. **Instance 3 is the weakest of the four and is
now stated in the same units as the other three.** The direction of the finding is unaffected —
rows 1, 2 and 4 are three independent measurements over 245 records each — but a table that
reports a different quantity in one row is not four measurements of one thing.

Nothing links these but the direction. A rule edit, a context reduction, a model swap, and a
context *addition* all raise refusals on questions that are answerable. The register case is
the sharpest, because the added text does not remove information — it tells the model what
the schema gets wrong, and the model responds by declining more often.

> **Design consequence: any component whose output can be read as "this may be insufficient"
> should be assumed to cost answerable questions until measured otherwise.** The false-refusal
> line is reported on every config for this reason and is never pooled into the decline metric.

**Direct warning for C6.** The verification loop is a fifth instance of this shape by
construction: it asks the model to check its own answer, which is an explicit invitation to
doubt. C6 must report false refusals against the config it wraps, and a C6 that improves
verification accuracy while depressing the answerable rate is a regression, not a trade — the
same rule C3's gate was held to.

## Stage 6's first cases: T17 and T27, replacing B02 and B06

B02 and B06 were flagged and withdrawn — they are retrieval confounds (empty description,
convention on an unretrieved block). **T17 and T27 replace them as the belief audit's leading
cases, and they are cleaner than anything previously available:**

- **complete references under both C4 and C4R** — nothing was removed
- **5/5 → 0/5 and 4/5 → 0/5 on a context *addition* alone**
- the addition is a known, bounded, 1,070-token block whose content is enumerable

> **What does the model believe after reading the ambiguity register that it did not believe
> before?** That question is answerable from evidence already committed — the C4 and C4R
> responses for T17 and T27 sit side by side in two run files, same question, same reference
> tables, one block of text apart. It is exactly the false-belief statement the belief audit
> (`docs/assumptions.md` A5) exists to produce, and it is the specification for which exemplar
> to write.

## Stage 6's falsifier population — the eleven, adopted 2026-08-19 before C5 pre-registers

**This section owns stage 6's falsifier population.** It is settled here, before C5's
pre-registration is written, so the population cannot be chosen after seeing what C5 moves.
Stage 5's own population is not amended — it is pre-registered, it is closed, and every stage-5
number was scored against it.

> **ADOPTED: stage 6 scores its falsifier over the ELEVEN genuine `FAIL_WRONG_RESULT` members
> of the 18 — R03 T02 T08 T12 T20 T21 T26 T31 T33 T38 T40.**
>
> **T21 footnote, added 2026-08-22 after the equivalence audit. T21 STAYS IN, and is reachable.**
> Unlike every other member it produces the right entity repeatedly and is not credited: 10
> records match the reference exactly and are refused on shape, and 31 more are adjudicated
> equivalent because they return the same representative by `full_name`. T12 and
> T26 produce a right result under **no config at all**. The footnote is the same shape as
> T18/T37's — reported by name so the distinction cannot be lost — but T21 differs from them
> in that it **counts**, because its failures are genuine `FAIL_WRONG_RESULT`, which is what
> the population was defined over. Owner of the numbers: `docs/equivalence_audit_result.md`.
>
> **T18 and T37 are reported separately, by name, every run, and NEVER count toward a firing.**
> Both were `PASS_WRONG_SHAPE` at C0 — the right result by a rejected path — so their
> membership in the zero-pass set is **outcome-defined, not a knowledge limit**. A movement on
> either says the grader accepted a different route, which is not what an exemplar is being
> tested for.

### Why: both stage-5 firings were on T37, and both are route changes

Stage 5's falsifier fired twice in five configs. Re-graded from the committed run files:

```
       C0    C1    C2    C4    C4R
T37   0/5   4/5   0/5   2/5   3/5      <- clause 2 fires at C1 and at C4R
T18   0/5   0/5   0/5   0/5   0/5
```

Neither firing was a knowledge result, and both mechanisms are measured rather than supposed:

- **C1.** T37 went 0/5 → 4/5 because C1 **did not retrieve `visit_activity`**, removing the
  alternative route the model had been taking. C0 already produced the right result and was
  rejected on shape. Retrieval added no knowledge; it removed a choice.
- **C4R.** T37 went 2/5 → 3/5 on a **context addition alone** — 1,070 tokens of trap
  annotations, same frozen retrieval, same reference tables.

**A member that can be moved by removing a table or by adding a paragraph of annotations is
not measuring what the falsifier is for.** Stage 6 asks whether an exemplar teaches the model
something it did not know. T37 answers a different question — whether the grader accepts the
route it happens to take — and it will keep answering it loudly, because it is the single most
volatile question in the set.

### What the eleven have actually done — 275 question-runs, five configs

MEASURED, re-graded from `C0_raw_v3`, `C1_raw`, `C2_raw`, `C4_raw`, `C4R_raw`:

```
eleven questions x 5 runs x 5 configs = 275 question-runs
passes: 2          T08 1/5 at C4      T21 1/5 at C4R
majority-pass:  none, at any config, ever
```

**Two passes in 275.** T37 alone produced **nine** across the same configs. Removing the two
shape artifacts removes 82% of the movement in the population while removing 15% of its
members — which is what "the falsifier is measuring the wrong thing" looks like when it is
counted rather than argued.

### The threshold has to be recomputed, and here is the arithmetic

**Clause 1's "three or more" was chosen for a different population and does not transfer.**
The 0.25 line it was set against came from the *borderline five* (T01 T06 T11 T22 T39), whose
noise is the only thing that could fire clause 1 under the null — and the borderline five are
not in the eleven. Carrying "three" across without recomputing would repeat W8 exactly: a
threshold asserted rather than computed.

Null: exemplars change nothing, so each question keeps the pass probability now measured over
**25 runs** (five configs × five runs), not the 5 or 7 stage 5 had. Clopper-Pearson 95% upper
bounds, `P(majority) = P(X≥3), X ~ Bin(5, p)`:

```
                          95% upper p    P(majority)
nine questions at 0/25       0.1129         0.0121
T08 and T21 at 1/25          0.1761         0.0412

Poisson-binomial over the eleven:
  exactly 0  0.8241     P(>=1 of 11) = 0.1759   <- "any of the eleven"
  exactly 1  0.1615     P(>=2 of 11) = 0.0144
  exactly 2  0.0137     P(>=3 of 11) = 0.0007
```

**"Any of the eleven at majority-pass" is admissible on its own at 17.6%** — under the 0.25
line this repository set when clause 1's threshold was chosen, and it was **not** admissible in
stage 5, where the same trigger over the 13 on a 7-run bound gave 0.97. The trigger did not get
stronger; **the evidence under it did.** Twenty-five runs of nobody passing is a much tighter
bound than seven, and it is evidence stage 5 produced and never banked.

> **RECOMMENDED for C5's pre-registration, not adopted here — C5 pre-registers its own
> criterion in its own commit, and this section does not get to pre-empt it:** a single clause,
> *any of the eleven reaching majority-pass*, at a computed null of 0.176. If C5 wants a
> stricter test, `>=2 of 11` is 0.0144. Whichever is chosen, **state the null with it** —
> that is the whole lesson of W8, and this section exists so the arithmetic is already on the
> page when the choice is made.

**Two things this does not do.** It does not amend stage 5, whose numbers stand as scored. And
it does not make T18 and T37 disappear — they are reported by name every run, because a shape
artifact moving is still information about the grader, and the reason they were excluded is
worth being able to check against what they subsequently did.

> **Do not implement this in `eval/stage5/summary.py`.** That script carries
> `THE_13`/`BORDERLINE_5`/`THE_18` and is the reporter every stage-5 number was produced by;
> editing its population would silently restate C1, C2, C4 and C4R against a set they were
> never scored on. **Stage 6 gets its own reporter with `THE_ELEVEN` and a separate
> `SHAPE_ARTIFACTS = [T18, T37]` line**, and stage 5's reporter is left alone. Nothing is
> built here — this is the decision, recorded before C5's pre-registration, not the code.


## C5's exemplar corpus — six classes, and why one was dropped, 2026-08-19

The belief audit (`docs/belief_audit.md`) found seven classes covering twelve (a)-class
questions. **One is excluded from the exemplar corpus by scope decision, before any exemplar
is authored.**

### The exclusion: register-induced beliefs

**C5 is measured against C4, and the register is not in C4's context** (retrieved 1/49 at C4,
49/49 at C4R). An exemplar correcting a belief that exists only at C4R would repair a problem
the measured configuration does not have — and would make any C5 gain partly a repair of
stage 5's own register policy rather than a measurement of what exemplars do.

- **Class 7 — over-filtering a population the question described (T17) — drops entirely.**
  Its only instance is register-induced: T17 is 5/5 at C4 and 0/5 at C4R, and the belief
  appears in no other context.
- **Class 2 — aggregate substituted for the fact table — is kept, on T11 and T37.** Both
  persist across all five configs. **T27's instance is register-induced and does not motivate
  the exemplar**, even though it is the clearest single specimen in the project.

### The six classes, and which can move the falsifier

| class | belief | questions | in the ELEVEN |
|---|---|---|---|
| 1 | current-state table substituted for a history table | T02, T21, T01 | **T02, T21** |
| 2 | aggregate substituted for the fact table | T11, T37 | **none** |
| 3 | wrong population drives the row set | T08, T06 | **T08** |
| 4 | a business word mapped to the wrong hierarchy level | T20, T38 | **T20, T38** |
| 5 | a natural-language identifier used as a primary key | T33 | **T33** |
| 6 | a measure column chosen by name rather than by definition | T26, T39 | **T26** |

**Five of the six classes can move the falsifier; class 2 cannot.** Its members are T11 (in
the 18, not in the eleven) and T37 (a shape artifact that never counts toward a firing). Class
2's exemplar is therefore measured on questions outside the falsifier population, and a gain
there is reported as a gain on the 18 — never as a firing. Stated now so it is not read as one
later.

The five classes that can move it cover **all 7** addressable members exactly.

## T27 — a documented trap taught a wrong lesson, traceably

Recorded as its own finding because it is the strongest evidence in this project that
annotating a trap can create a different error.

```sql
C4  (4/5)   SELECT count(*) FROM visit_activity v JOIN calendar_date c
              ON v.visit_date = c.calendar_date
            WHERE v.status = 'COMPLETED' AND c.month_start_date = <last month>

C4R (0/5)   SELECT sum(completed_visit_count) FROM rep_quarter_summary
            WHERE plan_quarter_code = ... AND month_number = ...
```

Same question — *"How many visits actually happened last month?"* — same frozen retrieval,
same reference tables, complete under both. **The only difference between the two contexts is
1,070 tokens of ambiguity register.**

**The causal row is identifiable.** Register row 15:

> *Plan population vs actuals population — `quarterly_target_plan` has every rep with a quota;
> `rep_quarter_summary` only reps who did something.*

The row is a warning about **populations**. The model drew from it that `rep_quarter_summary`
is where *actuals* live, and answered a **month**-grained question from a **quarter**-grained
table. **A warning about population produced a grain error.** The annotation was accurate; the
inference from it was not, and the trap the row documents is not the trap the model then fell
into.

T17 is the same shape at lower resolution: after the register it added a `party_type` filter
the question never asked for, 5/5 → 0/5.

> **What this bears on:** any future decision to put explanatory annotations in a prompt. The
> register was written to describe traps to a human reader. Supplied to a model it functions
> as instruction, and the model generalises from it in ways the text does not license. This is
> distinct from the standing sufficiency-doubt finding — no refusal is involved; the model
> answers confidently, from the wrong table.


## C5 PRE-REGISTRATION — committed before any exemplar is authored, 2026-08-19

Written before the corpus exists, so nothing here can be shaped by what the exemplars turn
out to say. The belief audit's split is fixed (`docs/belief_audit.md`), the register-induced
exclusion is fixed above, and the authoring session is cleared and has not run.

### Falsifier

> **DISPROVED IF any of the ELEVEN reaches majority-pass under either C5 arm** — R03 T02 T08
> T12 T20 T21 T26 T31 T33 T38 T40.
>
> **Null: 0.176**, computed over 25 runs per question (five configs × five runs) in *Stage 6's
> falsifier population* above — nine questions at 0/25 and two at 1/25, Clopper-Pearson upper
> bounds, Poisson-binomial over the eleven. Below this project's 0.25 line. The null is stated
> with the criterion, which is the whole lesson of W8.
>
> **T18 and T37 are reported by name every run and NEVER count toward a firing.**

### Ceiling — 7 of 11, from the (b) count, before the run

**R03, T12, T31 and T40 cannot be moved by any exemplar.** They need `PANEL_PROVIDER_A` or
`GRANTED`, string literals absent from `docs/schema.md`; an exemplar supplies a worked query,
not a value. **So C5's maximum on the falsifier is 7 of 11**, and a result of 7 would be a
complete success rather than a partial one.

**A further bound, measured:** of the six exemplar classes, **five can move the falsifier and
one cannot.** Class 2 (aggregate substituted for the fact table) has no member in the eleven —
T11 is in the 18, T37 is a shape artifact. **A gain on class 2 is a gain on the 18, never a
firing**, and is reported as such.

### Both branches, named before either can be rationalised

> **BRANCH E1 — exemplars supply the missing distinction.** One or more of the eleven reaches
> majority-pass. This would be **the first accuracy gain of the project** — C1 −15.5, C2
> −13.9, C3 not run, C4 +6.5 entirely from arithmetic on newly-complete questions — and it
> would confirm the knowledge-shaped diagnosis **together with its remedy**. Recorded as a **[OVERTURNED 2026-08-23 — see "OVERTURNED" in this file's stage-4 section; the diagnosis is corrected, this line is left as written.]**
> correction to the standing prediction that C1–C5 move 0 of the 18.
>
> **BRANCH E2 — exemplars behave like every other context addition.** Redistribution, net
> flat, no firing. The four-measurement sufficiency-doubt pattern becomes **five**, and the
> conclusion is that this corpus's failures are not reachable by *any* prompt-side
> intervention measured in this project — retrieval, narrowing, expansion, reranking,
> annotation or worked example. That is a stronger and more useful claim than a small gain,
> and it is the outcome the standing prediction expects.

### False refusals — predicted explicitly, and upward

Baselines: **C0 0 / C1 53 / C2 20 / C4 30 / C4R 52** of 245.

An exemplar is additional context in exactly the category that has cost answerable questions
**every time it has been measured** — a rule rewrite (0→128), a context reduction (0→53), a
model swap (−5 questions), a context addition (30→52).

> **PREDICTED: C5 raises false refusals above C4's 30.** A C5 that gains on the eleven while
> raising refusals is reported as a **trade**, not a win, and the conditioned read decides
> which it is.

### The two arms, and the expected relationship

| arm | budget | tables | what it isolates |
|---|---|---|---|
| **C5-b** | 6,500 **+ the exemplar block's cost** | identical to C4's | the exemplar's effect, retrieval held constant — the clean test |
| **C5-a** | 6,500, unchanged | evicted to make room | whether the exemplar can be **afforded** — the deployable config |

Both run. ~$1.10 together.

> **Expected relationship, stated in advance: if C5-b gains and C5-a does not, the exemplar
> works and the budget cannot carry it.** That is a publishable finding about deployment, not
> a null — and it is the outcome stage 5 makes most likely, because pinning 1,070 tokens at
> C4R evicted four reference sets and moved 16 of 34 questions.

### Reporting, as standing

Pass rate **conditioned on `reference_complete`**; the eleven by name with their per-question
counts; T18/T37 separately; false refusals against all five baselines; register-retrieved rate;
cost from `eval/prices.py`; `question_order_hash` = `6146ae72add9` in every record.

Stage 6 gets **its own reporter** with `THE_ELEVEN` and `SHAPE_ARTIFACTS`. `eval/stage5/summary.py`
is not touched — it carries `THE_13`/`BORDERLINE_5`/`THE_18` and is the script every stage-5
number was produced by.


## C5's exemplar corpus — and the gate caught two of six blind

The cleared session authored six exemplars, one per surviving class, into
`eval/stage6/exemplars.json`. It never read `eval/reference/`, `eval/gold_spec.py`,
`docs/gold_questions.md`, `eval/blind_input.md`, `eval/runs/` or `docs/known_traps.md` — the
prompt (`docs/c5_authoring_prompt.md`) forbids all six and instructs the session to stop
rather than open one.

### The independence claim is demonstrated, not asserted

**Two of the six failed the disjointness assertions on the first run:**

| exemplar | what it collided with | how it was found |
|---|---|---|
| **EX4** | reproduced the **executed result** of a reference query | `test_stage6.py` [2] — results compared by execution, not by text |
| **EX6** | its **question** overlapped a gold question beyond the token ceiling | `test_stage6.py` [3] |

**Both were rewritten blind.** The verifier reports pass or fail and which exemplar to
rewrite — never what it collided with. The author did not learn which reference EX4 had
reproduced, nor which gold question EX6 resembled, and could not have: it cannot read either
file.

> **This is the difference between asserted and demonstrated independence.** A corpus that
> passed the gate first time would show only that nothing was caught. A corpus where the gate
> caught two collisions, the author fixed them without seeing the answer key, and the rewrite
> then passed — that is the mechanism working end to end. EX4 in particular is the case the
> gate exists for: a query written in good faith, about a subject the author chose freely,
> that happened to compute exactly what an evaluation question computes.

### A residual assumption, found on review and narrowed

EX4's rewrite filtered `territory_code LIKE 'ACR-%'`. **The pattern was correct** — 22 of 22
ACR territories matched, all 18 AMB excluded — but `docs/schema.md:260` documents only that
*"the first segment is ACR for account-rep territories and AMB for ambassador territories"*.
**The separator is not documented anywhere in the corpus.**

`LIKE 'ACR%'` returns the identical 22 rows and assumes only what the corpus states, so the
exemplar was narrowed to it. An exemplar whose lesson is *reach a level explicitly rather than
by assuming a word maps to one* should not itself rest on an undocumented string convention —
which is the B02 failure mode exactly: a convention that governs a column while being
documented somewhere the reader may not see.


### C5 pre-registration addendum — the block's cost, measured before the runs

The corpus exists, so the two arms' budgets are now numbers rather than a formula.

```
exemplar block   6 exemplars, 4,083 chars, 956 cl100k, 1,079 gemini-est

C5-b   budget 6,500 + 1,079 = 7,579   tables IDENTICAL to C4's   complete 38/49
C5-a   budget 6,500 unchanged          evicts to make room        complete 34/49
```

**The block costs 1,079 tokens. The ambiguity register cost 1,070.** Within nine tokens, and
the consequence is identical: **C5-a loses exactly four reference sets, 38 → 34, the same four
C4R lost.** That is not a coincidence to be remarked on afterwards — it is a measured
prediction available now, and it sharpens the expected relationship already on record:

> C4R added 1,070 tokens at a fixed budget, lost 4 reference sets, and moved 16 of 34
> questions for a net of −5. **C5-a adds 1,079 tokens at the same fixed budget and loses the
> same 4.** If C5-a comes back flat or negative while C5-b gains, the eviction is the reason,
> and the finding is that the exemplar works and the budget cannot carry it — stated before
> either run.

`rules_hash` differs for C5 by design: **C5a/C5b carry nine rules where C0–C4R carry eight.**
The added `exemplars` rule *is* the intervention, so an unchanged rules_hash would mean the
intervention had not been applied. C0's 275 prompt hashes are re-verified unmoved (0 of 275).


# STAGE 6 — C5 measured. Branch E2, with the mechanism retracted

## 1. Branch E2, measured — and the exclusion was load-bearing

```
                  C0      C4     C5-b    C5-a
answerable      48.6%   39.6%   32.7%   33.9%
falsifier         —       —    not fired  not fired
```

> **None of the eleven moved under either arm — and `T37`, excluded from the population in
> advance as a shape artifact, reached majority-pass under both (C5-a 4/5, C5-b 5/5) and at
> C4R (3/5).** Had T37 been counted, stage 6 would report a firing. The exclusion was
> pre-registered before C5's criterion was written, on measured grounds — T37 was
> `PASS_WRONG_SHAPE` at C0, right result by a rejected route — and it decided the sign of the
> stage's result. **A reader must see both facts together.** `T18`, the other excluded
> artifact, stayed 0/5 everywhere.

**C5-b is the clean arm**: retrieval identical to C4, budget extended by exactly the block's
1,079 tokens, so the exemplars are the only variable.

```
on C5-b's 38 reference-complete questions:
  C4   97/190 = 51.1%     C5-b  79/190 = 41.6%
  -18 records,  clustered 95% CI [-44, +8]     <- spans zero
                fixed-question   [-27.4, -8.6]  <- EXCLUDES zero  (the declared default)
```

**The clustered interval spans zero; the fixed-question interval does not.** Under
`docs/estimator_target.md`'s declared default — fixed-question, committed `786ab86` before this
number moved — C5-b − C4 is **[−27.4, −8.6]**, which excludes zero, so **the loss is
established**. The clustered figure answers a different question (a fresh draw of questions from
a population the frozen 49 were never drawn from) and is retained for any claim that generalises
beyond them. This repository computed exactly this clustered interval for C4-against-C0 one
stage ago and did not compute it here until the close audit asked for it.

### The inversion is withdrawn

The conclusion previously read *"eviction was cheaper than the exemplars"*, comparing **−18 on
38 questions** against **−5 on 34**. **That is not a comparison.** The four questions in C5-b's
set but not C5-a's include two of C5-b's three largest losses:

```
excluded from C5-a's set:  B01  5/5 -> 1/5      T01  5/5 -> 0/5
                           T02  0/5 -> 0/5      T06  1/5 -> 5/5
```

On the **common 34**: C5-b −13, C5-a −5, **difference −8, clustered 95% CI [−23, +7]**;
**no fixed-question interval is committed for this pair**. The interval spans zero. **The
pre-registered relationship did not invert; it was not resolved.** The arms are not
distinguishable on this evidence — a −8 record difference against a detection floor of 10–12,
so the comparison sits below the resolution of the instrument rather than showing equivalence.

## 2. Two predictions wrong

**Prediction 1 — false refusals would rise above C4's 30.** They **fell**: C5-b 26, C5-a 24.
The loss is not refusal-shaped, and this does not extend the sufficiency-doubt pattern to five.

**Prediction 2 — divergence would mean the exemplar works and the budget cannot carry it.**
The arms did not diverge measurably — the difference is far below the 10–12 question detection
floor — so the question is open rather than answered either way.

## 3. The mechanism — RETRACTED, nothing put in its place

An earlier version of this conclusion offered a third explanation: that imitation is strong
and indiscriminate, and worked examples act as a structural template rather than as knowledge.
**It is retracted. It was refuted by a null the session that proposed it did not run.**

```
metric applied to C5-b (exemplars added):    losses 4/9    gains 5/5
THE NULL — C4 -> C4R, 1,070 tokens, ZERO exemplars:
                                             losses 3/8    gains 6/7
```

**A context addition containing no exemplars at all produces the same direction pattern.** The
metric was not detecting imitation of exemplars; it was detecting whatever any context addition
does to query shape.

Three further defects in the metric, all in the committed script:

- it selects the nearest exemplar **by the C5-b shape**, then scores C4 against that same
  exemplar — the treatment picks the target the control is judged on
- an **unparseable C4 response scores 0 similarity**, so any question where C4 refused counts
  as movement toward an exemplar. One gain was counted that way
- it reads **run 1 only**, discarding four fifths of the evidence

And the specimen does not survive either. **T01's quoted similarity, 0.529 → 0.667, does not
reproduce** — the committed script gives 0.500 → 0.643. More importantly the story was wrong:
**T01 fails `FAIL_ERROR` in all five C5-b runs on a hallucinated column**, `Binder Error: Table
"v" does not have a column named "territory_id"`. It did not adopt an exemplar's shape and drop
a join. It invented a column that does not exist.

**What survives as unexplained, not as evidence:** a residual mean similarity shift under
C5-b. **The single value is +0.0253**, measured on the intersection of all seven configs'
parseable question sets (n=28) — the one basis on which every config is scored on the same
questions. On that basis **C5-a reaches +0.0310 and C5-b does not lead**, so the "largest of
any config" claim made earlier is withdrawn. The metric gives three different answers on three
defensible question sets and its superlative inverts between them; `eval/stage6/imitation_null.py`
prints all three. Recorded in `docs/assumptions.md` W10. It is not a finding and no claim rests
on it.

**Nothing replaces the retracted explanation.** The measured position is that C5 cost accuracy,
the loss is not refusal-shaped, and why is not established.

## 4. The stage-6 headline

| intervention | config | moved the eleven | accuracy |
|---|---|---|---|
| table retrieval | C1 | no | −15.5 |
| column narrowing | C2 | no | −13.9 |
| FK graph expansion | C3 | **not measured — no generation run** | — |
| cross-encoder rerank | C4 | no | −9.0 |
| register annotation | C4R | no | −14.7 |
| worked exemplars | C5 | no | −15.9 / −14.7 |

**C3 has zero generation records.** It closed at its pre-registered $0 criterion — 1 newly
reference-complete against a bar of 3 — so it is *not measured* on the eleven, and an earlier
version of this table asserted a measured negative for it. Five configs were measured on the
eleven, not six.

> **Five prompt-side interventions were measured against the eleven and none moved any of
> them. A sixth, C3, closed before generation. A seventh is untested: supplying the actual
> column values.**

**Value sampling is prompt-side, and the earlier framing was wrong.** It was described as
"outside the prompt". It is not — a value-sampling step reads `SELECT DISTINCT` from a column
and puts the result **in the prompt**, exactly as retrieval puts table blocks there. It is the
one prompt-side intervention this project has not tried.

**It is also not needed by most of the population.** Four of the eleven — R03, T12, T31, T40 —
require a literal absent from the corpus. **The other seven do not**, and the interventions
above failed on those seven for reasons value sampling cannot address:

```
need an absent literal :  R03 T12 T31 T40          (4 — value sampling is the untried remedy)
do not                 :  T02 T08 T20 T21 T26 T33 T38   (7 — untouched by six interventions)
```

**A result on the four would not generalise to the seven**, and any future claim about value
sampling must be stated over the four.

**The knowledge-shaped diagnosis stands.** Three models across two labs fail the same eleven
with the entire schema present, and five measured prompt-side interventions have not moved
them.

> **OVERTURNED 2026-08-23.** That sentence was written without access to what the models
> deliberated, and the traces refute it: of 21 failures, 6 show a missing fact and 9 show the
> discriminator reached and argued out of or dropped. **In two-thirds of the failures the
> model was not missing the knowledge.** The second clause — five interventions moved nothing
> — stands unchanged. See "OVERTURNED" in this file's stage-4 section, which owns the
> correction, and `docs/reasoning_traces.md`, which owns the measurement.

**Stage 6 is closed pending a cold session's tick. Nothing is ticked here.**


## What writing a checklist at the close actually cost — measured, 2026-08-21

`CLAUDE.md` now requires a stage's exit checklist to be written before its first measurement.
The evidence for that rule is stage 6's own checklist, audited against itself.

**Five of its nine items name a correction that had already been made.** They were not
predictions a stage-7 author could have written in advance; they were the session's own
errors, restated as tests it would pass:

| # | item | the correction it names |
|---|---|---|
| 1 | the retracted imitation finding appears nowhere live | W10 — written the same day |
| 2 | every C5 interval is stated with its number | the clustered CIs, added after the close audit asked |
| 3 | T37's majority-pass is stated beside "the eleven did not move" | added after the close audit |
| 6 | no config is credited with a measured result it lacks | C3's row, corrected the same day |
| 7 | the value-sampling population is four, not eleven | the framing error, corrected the same day |

**Three were pre-statable** — they follow from the stage's design rather than its mistakes:

| # | item |
|---|---|
| 4 | stage 6 has its own reporter; stage 5's untouched |
| 8 | dollar figures recomputable from committed constants |
| 9 | a cold session reviews stage 6 |

Item 5 (exemplar independence demonstrated) sits between: the mechanism was designed in
advance, but "two of six were caught and rewritten blind" could only be written afterwards.

> **A checklist written at the close scores 5 of 9 on things already fixed.** It cannot fail,
> because each item was authored knowing its answer. That is not a checklist; it is a summary
> wearing one's clothes — and it is why the rule added to `CLAUDE.md` today is about *timing*
> rather than about content.

Stage 7's checklist is written before anything of stage 7 exists, which is the first
opportunity to test whether the rule changes what gets written.


## C7 — CLOSED AT $0. The budget was near-saturated, which settles C2's ambiguity

C7 would have been C4's reranked ranking with whole table blocks at ~10,000 tokens instead of
6,500 — no narrowing, no value sampling. It existed to separate two things C2 left tangled:
**did column narrowing hurt, or is five tables simply not enough?**

**It does not run.** The arithmetic answers the question it was built to ask.

```
 budget   complete   chunks med   ctx med    exact?
   6500      38/49            6      5912    yes
   8000      39/49            7      7520    no  (4 hit the stored cap)
  10000      40/49           10      9382    no  (29 hit the stored cap)
  12000      41/49           10      9781    no  (44 hit the stored cap)
```

**Completeness moves +2 at 10,000 — 38 → 40 of 49.**

**Stated as a bound, not a point.** C4's frozen manifest stores the reranked order truncated
to 10 entries per question, so these figures are **exact at 6,500 and lower bounds above it**;
at 10,000, 29 of 49 questions exhaust the stored order before they exhaust the budget. The
exact figure would cost one ~46-minute cross-encoder pass at $0. **It was deliberately not
spent**, because a lower bound is sufficient for the decision: the bound can only move
*up*, and the reasoning below does not turn on whether it is 40 or 42.

**Why the run is not worth making.** C4 already matches C0 **to the digit** on the
reference-complete set — 97/190 = 51.1% against 51.1%. Adding tables to a set that already
converts at parity predicts roughly **+1 question**, against a **minimum detectable effect of
10–12 questions at 80% power** — about a tenth of what this design could see — and it would be measured against the same eleven that
five interventions have not moved.

### What it does settle, and this is the point of recording it

> **The 6,500 budget was near-saturated at five tables.** Raising it by more than half —
> 6,500 → 10,000, median 6 chunks → 10 — buys **two questions of completeness**. The budget
> was not the binding constraint at C4.
>
> **Therefore C2's loss was not caused by having too few tables.** C2 narrowed columns to fit
> more tables in, scored −13.9 against C0 and −1.9 against C4 on the complete set, and the
> open question was whether the narrowing hurt or whether the extra tables simply never
> arrived. They would have arrived and they would not have helped: the tables C2 was buying
> room for are worth ~2 questions at best. **The loss belongs to the narrowing itself**, which
> is D19 — narrowing dropped `completed_visit_count`, the column its own reference sums.

That was the ambiguity C7 existed to remove, and the arithmetic removed it. **A configuration
that answers its question before it runs is the cheapest possible outcome**, and it is the
third time in this project — C3 closed at its criterion, C7 closes at its arithmetic.

**Cost: $0.** Nothing was generated, nothing was frozen, and the manifest truncation that
bounds the figure is recorded rather than worked around.


## C6 PRE-REGISTRATION — committed before the config is built, 2026-08-21

C6 appends the distinct values of low-cardinality columns to each retrieved table's block.
Everything else is identical to C4: same frozen retrieval, same rules, same hard-stop policy.

### The selection rule

> **Sample a column's distinct values if it is `VARCHAR`, is not a primary or foreign key, is
> not date-flagged, and has between 1 and 12 distinct values.**

Question-independent and corpus-general, computed from `duckdb_columns()` and
`docs/column_inventory.csv` alone — no `gold_spec`, no `eval/reference/`, no `known_traps.md`.

**Why 12 is not a tuned parameter.** The distinct-count histogram over the 205 non-key VARCHAR
columns has a hard gap: **zero columns at 13, 14, 15, 16 or 17.** Any threshold from 12 through
17 selects the identical 119 columns. The cut sits in an empty region of the corpus's own
distribution — it is not a number chosen, it is a number the data leaves free.

Boundary choices, stated: `1 ≤ distinct` because a column with no non-null values has nothing
to sample; **`distinct = 1` is kept**, because a single-valued column is informative and
`sales_region.country_code` having exactly one value is the fact B06 turned on; keys excluded
because an id list is noise; date columns excluded because models get date *arithmetic* wrong,
not date *values*.

**Coverage was checked AFTER the threshold was fixed**, and is reported rather than designed
for: `depletion_measurement.data_source_name` (3 distinct, includes `PANEL_PROVIDER_A`) and
`party_contact_permission.permission_state` (4 distinct, includes `GRANTED`) both fall inside.
**That is fortunate, not inevitable** — a rule justified on the gap could have missed them, and
had it done so that would have been the finding rather than a reason to move the threshold.

### Budget: extend, do not evict

```
selected     119 columns, 36 tables, max 10 per table
added        median +458 tokens per question, max +729
budget       7,229 = 6,500 + max add        retrieval IDENTICAL to C4
```

19 of 49 would exceed 6,500 if values were added at C4's budget. Eviction would confound the
measurement — C5-a and C4R both demonstrated what evicting reference sets costs — so the
budget extends by exactly the maximum addition.

### Ceiling — four questions, and it does not generalise

**C6 addresses R03, T12, T31 and T40** — the four of the eleven blocked by literals absent from
`docs/schema.md`. **It cannot touch the other seven** (T02 T08 T20 T21 T26 T33 T38), whose
beliefs are about tables, grains and measure columns rather than values.

> **A result on the four does not generalise to the seven.** Any claim about value sampling
> must be stated over the four, and a "C6 works" headline computed over the eleven or the 49
> would be the wrong denominator.

### The T40 confound, stated in advance

**Slot B already reached T40's result by guessing**, enumerating
`permission_state IN ('ACTIVE','GRANTED','OPTED_IN','PERMITTED','CONFIRMED','ALLOW')` and
scoring `PASS_WRONG_SHAPE` — the right rows by a rejected route. **`PANEL_PROVIDER_A` was never
guessed by any model at any config.**

> So a **T40 recovery is partly a guessable literal, not purely the sampling.** R03, T12 and
> T31 are the clean test. If C6 recovers only T40, that is materially weaker evidence than if
> it recovers any of the other three, and it is reported that way.

### Falsifier

> **DISPROVED IF any of the ELEVEN reaches majority-pass** — R03 T02 T08 T12 T20 T21 T26 T31
> T33 T38 T40 — **null 0.176**, unchanged from C5's, computed over 25 runs per question.
>
> **T18 and T37 are reported by name every run and NEVER count toward a firing.** T37 reached
> majority-pass under both C5 arms; the exclusion is load-bearing and was pre-registered.

### False refusals

Baselines C0 0 / C1 53 / C2 20 / C4 **30** / C4R 52 / C5a 24 / C5b 26. **Predicted: at or
below C4's 30.** Value sampling adds facts rather than instructions or examples, so the
sufficiency-doubt mechanism should not fire — and C5's exemplars, the closest comparison,
*lowered* refusals. A rise above 30 would be a finding against that reasoning.

### Both branches

> **BRANCH V1 — values recover one or more of the four.** The corpus gap was the constraint on
> those questions, and the fix is cheap, standard and question-independent. It would be the
> first accuracy gain of the project, scoped explicitly to the four.
>
> **BRANCH V2 — they do not.** The absent literal was **not** the constraint even on the
> questions defined by it, and the diagnosis narrows again: those four fail for a reason that
> survives being handed the exact value the reference filters on.

Reported conditioned on `reference_complete`, as standing.


## C6 MEASURED — Branch V2. The literal was supplied, used, and was not the constraint

Run file `eval/runs/stage4/C6_raw.jsonl`, 275 calls, order hash `6146ae72add9`, manifest
`c2da4ae94f32`. Retrieval identical to C4; budget 7,229; the only change is a `**Values**`
block appended to each retrieved table's chunk.

```
                 C0      C4      C6
answerable     48.6%   39.6%   38.0%
falsifier        —       —    not fired
complete set   51.1%   51.1%   48.9%      (93/190 vs 97/190, -4, CI [-27,+19])
```

**None of the eleven moved. R03, T12, T31 and T40 are all 0/5**, as at every prior config.

> **QUALIFIED 2026-08-22 by the equivalence audit. Both sentences stand permanently; neither
> replaces the other.**
>
> **Under strict grading, none of the eleven moved.** That is how stage 6 was scored and it
> remains the scored result.
>
> **Under equivalence adjudication restricted to the correct temporal instant, T21 moved:
> C5-a 3/5 and C5-b 5/5, against 0/5 at the C0 baseline — and strict grading concealed it.**
> The candidates use the reference's own table, window and instant and return the same
> representative by `full_name`.
>
> **The unrestricted adjudicated number is not usable.** Of the 27 records rule E1 newly
> admits, **18 ask about the wrong instant** — the start of the current month rather than of
> May — and are right only because the same representative held the territory on both dates.
> They satisfy the shape gate because `check_shape` never evaluates date arithmetic
> (`docs/eval_limitations.md` 13). Counting them, T21 reaches majority-pass at baseline too
> and the comparison says nothing.
>
> **E1 was NOT amended to refuse them.** The defect was found in the output of the very run E1
> gates, and a rule edited to fit an outcome it has already seen is not a rule. Both numbers
> are reported; the amendment is a separate, later decision.
>
> **What E1 corrects is the QUESTION, not the grader.** T21 asks "who" and never names the
> output attribute; the v2 amendment that added "give me the rep id" to 17 questions missed it
> (`docs/eval_limitations.md` 15). `harness.normalize` compared the values it was given.
>
> **What the exemplars changed, both halves together.** All five C5-b candidates take the
> `valid_*` half-open window at 1 May — EX1's taught idiom — where C4's use `is_current` or
> `effective_*` and none uses `valid_*`. **And no exemplar projects a surrogate id**; all six
> project human-facing attributes. The corpus that taught the right route taught the rendering
> strict grading punishes. Neither sentence is usable without the other.
>
> Owner of these numbers: `docs/equivalence_audit_result.md`.

### The literal was supplied and used, and the questions still failed

**This is the result, and it is sharper than a null.** The values reached the prompt and the
model took them:

```
R03  used 'PANEL_PROVIDER_A' in 5/5 C6 runs   (C4: 0/5)
T12  used 'PANEL_PROVIDER_A' in 5/5 C6 runs   (C4: 0/5)
T31  used it in 0/5 — refused
T40  used it in 0/5 — refused
```

**T12 is the cleanest case in the whole stage.** Its references were complete, it filtered
`data_source_name = 'PANEL_PROVIDER_A'` correctly on all five runs — and it failed anyway,
summing `raw_bottle_count` where the reference sums `supplier_value_reporting`.

> **The absent literal was masking a second, independent error.** The belief audit recorded T12
> as *"two false beliefs"*; value sampling fixed one and the other was waiting underneath. A
> question blocked by a missing value is not thereby a question that a value fixes.

**R03** used the literal too and returned 97 rows against a reference of 95: `producer` is
still not retrieved, so the corpus gap was never its only obstacle either.

**Branch V2 holds. The absent literal was not the constraint** — not even on the questions
defined by being blocked by it. The diagnosis narrows again.

### An error in this pre-registration, found after the run

The ceiling was pre-registered as **four** questions. **It should have been three.**

> **A value block attaches to a table only if that table was retrieved.** T40 needs
> `party_contact_permission.permission_state`; the rule selects that column, but
> `party_contact_permission` **is not in T40's retrieved set** at C4, so the value never
> appeared in T40's prompt. C6 could not have moved T40 under any outcome.

Measured: reachable in principle **3 of 4**. The pre-registration said the ceiling was four and
named the T40 guessing confound, but did not check whether the value would reach the prompt at
all. **The check that was missing is one line — "is the blocking column's table in the
retrieved set?" — and it was available before the run.** Recorded rather than quietly
recomputed: the stated ceiling was wrong, in the direction that flattered the config.

### Two refusals on tables that were present

**T31 refused with "The table depletion_measurement is missing"** — and
`depletion_measurement` is the third chunk in its own context, carrying the value list it
needed. **T40 refused** for a table genuinely absent. The first is confabulation about the
prompt's own contents, the same class as C1's T08 and B01 (`docs/build_map.md`, the gate
constraint): **the model's account of what it was given is unreliable in both directions.**

### False refusals rose, against an explicit prediction

```
C0 0 · C1 53 · C2 20 · C4 30 · C4R 52 · C5a 24 · C5b 26 · C6 42
```

**Predicted at or below C4's 30. Measured 42.** The reasoning was that values add *facts*
rather than instructions or examples, so the sufficiency-doubt mechanism should not fire. It
fired anyway — 12 questions refuse at least once, including T31 refusing a table it was shown.
**That is the fifth measurement in the pattern, and the first where the added content was pure
fact.** The prediction is recorded as wrong rather than reframed.

**Cost $0.583** (`eval/prices.py`). Conditioned read: complete set 48.9% against C4's 51.1% (−4 records, **clustered** CI
[−27, +19], spans zero; **no fixed-question interval is committed for this pair**); incomplete set 0.0%, as at every config since C1.
**Spanning zero here is a resolution limit, not a negative result:** the detection floor is
**10–12 questions — 20 to 24 percentage points — at 80% power**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1), **computed at n=49 pairs while
this complete set is 38 questions, so it is indicative for this comparison and not exact.**
Nothing here shows C6 and C4 score the same; the comparison is below the floor either way.

### What C3 inherits

Stated here so the next session starts from measurement rather than from this conversation.

- **A2 is answered and C3's justification is restored.** Fusion recall on the seven
  under-documented tables is **42.9%** at C1's configuration, against 80% elsewhere — about
  **57 points of headroom**, not the ~5 an earlier instruction assumed. The metric is stated
  over seven tables but exercised on **three across six questions** (`producer` ×4,
  `portfolio` ×2, `party_contact_permission` ×1); the other four are needed by no question.
  Expect a wide interval on any recall delta.
- **The gate constraint** above: structure only, never model explanations.
- **Refusal baselines**: C0 0/245, **C1 53/245**, **C2 20/245**. C3's `NO_MATCH` path is a
  decline path, and v4 is the standing warning about what a permissive one costs.
- **The open question C3 exists to answer**: at C1 the reference-incomplete set scored
  **0.0%, 16 questions, all five runs**; at C2, **0.0% on 13**. Does FK expansion close any
  of that set? The misses are named per question in each frozen manifest.
- **Falsifier discipline**: C3 pre-registers its own reference-complete membership from
  **its own frozen manifest**, measured under C3's configuration. Nothing inherited from
  C1's or C2's manifests — the sets differ between configs and inheriting one would report
  a retrieval miss under the wrong config's accounting.
- The `question_order_hash` condition (`6146ae72add9`) and the fingerprint guard apply
  unchanged.

### The baseline was measured with a trap register in the prompt

`docs/schema.md` ends at line 1397 with `# Ambiguity register` — 15 rows naming each trap
class, where it lives, and how wrong the wrong answer is, plus a closing paragraph on two
more. Measured: **3,789 characters, 3.0% of the corpus**, and it is in **every** C0 prompt,
because C0 puts the whole file in.

It is not decoration. Of the 14 questions wrong in all five runs, it names the needed fact
outright for **6** and partially for **2 more**:

| named outright | register row |
|---|---|
| T19 | row 11 — vacant posts by `_OPEN` suffix on `representative_code` |
| T08 | row 15 — plan population has every rep with a quota, actuals only those who did something |
| T38 | row 12 — `level_3_*` is a district for one team and a region for the other |
| T21 | row 8 — three overlapping validity pairs that disagree |
| T26 | closing paragraph — non-vintage releases carry a null `vintage_year` |
| T25 | closing paragraph — `label_name` values share leading words |

Partial: T02 (rows 8 and 14), T12 (row 9). Not named at all: T10, T14, T33, T31, T40, R03.

**The register stays.** It is frozen corpus, it was present when 48.6% was measured, and
every config is measured under the same conditions. Removing it would invalidate the
baseline rather than clean it up.

**What stage 5 must report.** C1–C4 retrieve *fragments* of `schema.md`. Whether the chunker
returns the register — as one chunk, split across chunks, or not at all — changes what the
model is told independently of retrieval quality. A configuration that silently drops it is
not "retrieval with less context"; it is a different corpus.

Two documents required a register policy and neither stated one. **Stated here, once, as the
policy:**

> **The ambiguity register is IN the corpus for C1–C4. Retrieval treats it as any other
> chunk — it is neither pinned into context nor excluded — and every run reports whether it
> was retrieved.**

Held **constant across C1–C4**, and reported beside every number. If C1 loses accuracy
against C0, the first question is whether the register was retrieved, not whether retrieval
worked. Its effect on the baseline is a condition recorded in `docs/eval_limitations.md`
entry 9; this is the operating instruction.

### The context budget, from measurement — 6–7k, not 4k

**This section owns the stage-5 context budget.** Every "~4k" elsewhere is superseded.

**Method.** Per-block `cl100k` token counts via a real tokeniser, scaled to Gemini-equivalent
by the factor the provider's own `prompt_tokens` implies for the whole prompt. Measured in
`docs/validator_stage5_entry.md` §2. A flat chars-per-token ratio was checked against it and
is **not** good enough at block level: `cl100k` density varies 3.82–4.84 chars/token across
the 40 blocks, a 27% spread, so a flat ratio errs up to ±10% on a single block. *(A tokeniser error bound, not a statistical
interval — no inferential target applies.)* The
Gemini-equivalent column is **REASONED** (it assumes the two tokenisers agree on *relative*
block density); the `cl100k` column is measured.

Distribution over the 40 table blocks:

| | cl100k | ~Gemini |
|---|---|---|
| min | 154 | 173 |
| 25th pct | 387 | 436 |
| **median** | **531.5** | **598** |
| mean | 631 | 710 |
| 75th pct | 718 | 808 |
| **max** | **1,470** | **1,654** |
| sum, all 40 | 25,238 | 28,401 |

Largest: `quarterly_target_plan` 1,654 · `depletion_measurement` 1,648 · `invoice_line` 1,601
· `trade_party` 1,572 · `visit_activity` 1,530 · `channel_target_plan` ~1,494. Then a cliff
to `tasting_event` 861. **Six blocks above 1,300; the other 34 below 900 — an 11-fold
spread**, which is the first thing a fixed-size chunker gets wrong.

Non-table items: preamble **2,105** (larger than any table block), ambiguity register
**1,070** (larger than 34 of the 40 blocks), rules **351**.

Two of the seven under-documented tables are among the five *smallest* blocks — `portfolio`
159 and `producer` 203 (cl100k). Cheap to retrieve, and per A2 hard to reach.

**Reference sets.** Tables per reference query: min 1, **median 1**, mean 1.65, **max 5**
(T04, T09). Table *count* is a poor proxy for cost: T05 and R01 reach ~3,100 tokens on two
tables, because three of the five largest blocks are common join targets. Reference-table
tokens at perfect retrieval with zero false positives: min 229 (B02), median 1,326, mean
1,511, **max 3,837 (T04)**.

**How many of the 49 cannot fit 4,000 tokens even at perfect retrieval:**

| what is in context | over 4,000 |
|---|---|
| reference tables only | **0 of 49** |
| + rules (351) | **1 of 49** — T04 |
| + rules + register (1,070) | **7 of 49** — R01, T04, T05, T06, T09, T20, T25 |

Under the register policy above the register is neither pinned nor excluded, so the third row
is the case whenever it happens to be retrieved. **Two of those seven — T06 and T20 — are in
the 18 the prediction is stated over**; the rest are in the contested 16.

> **Correction to the source, found while adopting it.** `docs/validator_stage5_entry.md`
> §2.4 gives **8 of 49** including **T02**, and "three of them in the 18". T02 does not
> belong. Its reference touches two tables, not three: `visit_activity` and
> `territory_assignment_history`. The third is a false positive on `SELECT ... h.territory_id
> AS territory` — the column **alias** `territory` is also the name of a real table, and the
> extractor counted the alias as a retrieved block. Same defect inflates T01 by the same
> ~500 tokens (T01 does not cross 4,000 either way). Swept all 49 with sqlglot: **exactly
> two questions alias a column with a real table's name, T01 and T02, and no others.**
> Removing T02 gives **7 of 49** and **two in the 18**. Every other question in the heaviest
> ten reconciles to within 3% between the two methods, which is what isolated these two.

**The worst case, computed rather than asserted.** Overhead is measured, not estimated: the
provider's own `prompt_tokens` minus the 31,755 schema segment gives **rules + question +
framing = 288–332 tokens** across all 49 (median 297), which agrees with the validator's
independent 351 for the rules alone.

```
                       tables   overhead   register     total
  T04  (5 tables)       3,837        294      1,070     5,201   <- worst case
  T06  (3 tables)       3,474        310      1,070     4,854
  T09  (5 tables)       3,587        296      1,070     4,953
  T25  (4 tables)       3,407        296      1,070     4,773
```

**Therefore the working budget is 6–7k.** Its floor clears the computed worst case by ~800
tokens — that headroom is the allowance for retrieval false positives, which perfect-retrieval
arithmetic does not price. At 4k a retriever that makes no mistakes still cannot fit 7 of the
49, a ceiling imposed by the budget rather than the ranker, and it would be invisible in a
pass rate.

Both bounds have now been computed. The 4k figure was carried for two stages without anyone
multiplying it out, and the 6–7k that replaced it was stated in the same breath as that
finding and was itself uncomputed for one commit. See `docs/assumptions.md` W9.

**Cost framing corrects to ~5–7× cheaper than C0's 32k, not 8×.**

A3 (chunk boundaries on table boundaries) is compatible with a 4k context for the median
question and not for the top decile. Whether that is solved by a larger budget, a sub-table
chunk that breaks A3, or accepted truncation is stage 5's decision; the sizes are not.

**Chunk boundaries (`docs/assumptions.md` A3), copied here because this is where a stage-5
builder will read it:**

> Assert at stage 5 that **every chunk boundary falls on a table boundary**. A table block
> split across two chunks returns half a table's columns and degrades retrieval for reasons
> that have nothing to do with the ranking function. The register is a single 3,788-character
> block at the end of the file and is subject to the same rule — split it and the trap
> annotations arrive without the traps they annotate.

### What resampling can and cannot reach

`eval/stage4/self_consistency.py`, run over the same v3 responses, bounds the
alternative lever. Scoring **result only** (no shape assertion), over 49 questions:

```
per-run pass     [26, 27, 28, 28, 28]
mean             27.40  = 55.9%
majority of 5    30     = 61.2%
any run correct  35     = 71.4%   <- ceiling for any resampling strategy

unanimously right  20
unanimously wrong  14
split              15
```

14 of 49 are wrong in every one of five runs. No resampling strategy reaches those;
only better information does, which is the case for C5. Majority voting is worth
+2.6 questions on result, and it costs five calls per question to get them.

---

## Discriminator census — the eleven are not one failure

**MEASURED 2026-08-22** over the 8 current five-run logs (C0 v3, C1, C2, C4, C4R, C5a, C5b,
C6), 40 records per question.

```
T12   0/40 PASS     35 FAIL_WRONG_RESULT,  5 FAIL_ERROR
T26   0/40 PASS     35 FAIL_WRONG_RESULT,  5 FAIL_ERROR
T21   1/40 PASS     10 PASS_WRONG_SHAPE, 16 FAIL_WRONG_RESULT,
                     7 DECLINE_INCORRECT,  6 FAIL_ERROR
```

**T12 and T26 never reach the right result under any config. T21 reaches it repeatedly and is
not credited** — 10 records match the reference and are refused on shape, 14 more return the
same representative named rather than keyed. The three sit in the same falsifier population
and are not the same phenomenon: two are answer failures, one is a grading interaction.

An earlier statement of this census read "T12 0/47, T26 0/47 vs T21 32/40". Those figures do
not reproduce; the measured ones are above. The claim they were making — that T21 discriminates
where the other two do not — does hold.

T26's 0/40 has a corpus cause, recorded at `docs/eval_limitations.md` entry 14.

---

## Falsifier criterion — corrected form, adopted 2026-08-22

**This section owns the criterion's form.** The equivalence audit exposed a defect in it.

As written, every falsifier in this project reads *"DISPROVED IF any of the ELEVEN reaches
majority-pass"*. That form is **non-differential**: it asks whether a member passes under the
configuration, never whether it passes *more than it does with no intervention at all*. The
defect was invisible while the eleven passed nowhere. Under equivalence adjudication counting
all admissions, T21 reaches majority-pass at the **C0 baseline** — so the criterion is
satisfied by a configuration that does nothing, and a firing would carry no information about
the intervention that supposedly caused it.

> **ADOPTED, for every measurement from here on: a firing requires majority-pass under the
> configuration AND NOT majority-pass under C0, on the same question, scored the same way.**
> Both halves are stated in the pre-registration, with the null, per W8.

**STAGES 5 AND 6 ARE NOT RESCORED AGAINST THIS.** The criterion changed *after* they closed,
and scoring a closed stage against a criterion written later is exactly what the
pre-registration discipline exists to prevent — it is the same defect as a checklist written
at the close, and this repository has recorded that lesson twice already. Stage 5's and stage
6's numbers stand as scored, under the criterion in force when they were scored. What the
audit produces is a **qualification** recorded beside them, not a re-scoring: see
`docs/equivalence_audit_result.md`.

The correction also does not retro-justify anything. It makes future firings harder, never
easier, and no past firing is reinterpreted by it — there were none.

---

## C5n — the neutral-text control. PRE-REGISTERED 2026-08-24, before the run

**This section owns C5n's criterion.** It is committed before any generation call, in its own
commit, with the criterion text in this diff.

### What it tests

`docs/validator_deep_dive.md` §6(e): *is C5-b's loss a property of EXEMPLARS, or of any ~1.1k
token insertion at that position?* C4R does not answer it — measured, C4R's text lands at
**81.3%** into the prompt against C5-b's **4.8%**, perturbs retrieval on **53 of 55** questions
against 0, and its prompt averaged **61 tokens smaller** than C4's. It is a substitution, not
an insertion.

C5n replaces the exemplar block with **1,129 provider-measured tokens of fact-free wine-trade
prose** at the same position, with retrieval held identical.

### Held constant, each verified before this commit

```
rules_hash(C5n) == rules_hash(C5b)   f73bfb7a4601b83f      the only variable is the block string
retrieval                            0 of 55 chunk differences vs C4
context total                        +1129 on all 55, single-valued
block size                           1129 REAL provider tokens, == the exemplar block's,
                                     constant across questions (counted by the provider,
                                     not by the cl100k proxy, which is 151 high on this
                                     prose and 50 low on the exemplar SQL)
block content                        no SQL shape, no schema identifier, and no more
                                     question-like than the exemplar block (5 vs 5)
```

### THE HONEST PRECONDITION, stated first

**C5-b's own loss is −18 records on 38 reference-complete questions, clustered 95% CI
[−44, +8] — spanning zero.** *(Recorded 2026-08-28: under the declared fixed-question default
the same difference is **[−27.4, −8.6]** and does not span zero. This block is left as
pre-registered; the correction is stated beside it, not inside it.)* The effect this controls
for is not itself established **under the clustered target**. C5n can
remove one of two explanations or fail to; **it cannot confirm an exemplar effect.**

### The decision rule

Compare each arm's delta from C4 on the questions where `C4.json` reports
`reference_complete == true` — the population named by computable definition, not by a count
(**W11**), read from the manifest at scoring time.

- **C5n's delta lands inside C5-b's CI** → "exemplars specifically" is **UNSUPPORTED**. A
  same-size, same-position insertion of unrelated prose does the same thing. 6(e) resolves
  against the exemplar reading and W10's retraction gains a second leg.
- **C5n flat against C4 (delta within ±5 records — a pre-registered decision threshold, not an
  estimated interval) while C5-b is −18** → the loss is
  **EXEMPLAR-SPECIFIC**. 6(e) resolves for it, and the template hypothesis — currently
  *unmeasured, not disproven* — becomes measurable for the first time.
- **Neither** → **UNRESOLVED**, both intervals reported. Given C5-b's CI this is the most
  likely outcome, and saying so in advance is the point.

### Falsifier, in the corrected differential form

> **DISPROVED IF any of the ELEVEN reaches majority-pass under C5n AND NOT under C0** — R03
> T02 T08 T12 T20 T21 T26 T31 T33 T38 T40 — **null 0.176**. The differential clause is the
> correction made after stage 6 closed; stages 5 and 6 are not rescored against it.
> **T18 and T37 are reported by name every run and never count.**

### False refusals, predicted explicitly

Baselines C0 0 / C1 53 / C2 20 / C4 **30** / C4R 52 / C5a 24 / C5b 26 / C6 42.
**Predicted: C5n lands between 26 and 30.** Five of six measured insertions raised refusals
above C0. If inert prose does too, the refusal cost is **positional**, not about what the text
says — which would be a finding in its own right.

### Ceiling, stated before the run

C5n changes no information available to the model. **It cannot make any question newly
answerable**, and a gain on the eleven would be evidence of noise or of a position effect, not
of knowledge. The interesting outcomes are all losses or flatness.

**Cost: 275 calls, ~$0.55.**

---

### C5n — MEASURED 2026-08-24. Branch 1 fired: "exemplars specifically" is UNSUPPORTED

**Cost $0.643**, not the ~$0.55 predicted — a 17% miss, and almost exactly C5-b's $0.647. The
$0.55 figure was carried from an older estimate and not recomputed; recorded as wrong rather
than rounded away.

**The gate passed on live records before runs 2-5 were launched:**

```
prompt_tokens delta C5n - C4 : 1129 on all 55 questions
prompt_tokens delta C5b - C4 : 1129 on all 55 questions
```

The control block and the exemplar block cost the provider **exactly the same**, question for
question. That was the one quantity the experiment had to hold constant.

**The result, on the 38 questions where `C4.json` reports `reference_complete`:**

```
                    answerable /245          complete /190      delta vs C4
C0                  119   48.6%              97
C4                   97   39.6%              97                   —
C5b (exemplars)      80   32.7%              79                 -18   TARGET=CLUSTERED       [-44, +8]     spans 0
                                                                      TARGET=FIXED-QUESTION  [-27.4, -8.6] EXCLUDES 0
C5n (inert prose)    88   35.9%              88                  -9   CI [-28, +10] spans 0
                                        C5b - C5n:                -9   CI [-34, +16] spans 0
```

> **Both targets declared on C5-b − C4** *(restated 2026-09-02 under `docs/estimator_target.md`
> §1; the row above previously carried one unlabelled `CI` and named no target, which that file
> says is not publishable)*. **FIXED-QUESTION is the declared default** — *given these 38
> questions, how much of the difference could be run-to-run sampling?* — and it gives
> **[−27.4, −8.6]**, which excludes zero. **CLUSTERED** asks *what a redraw of the question set
> from a population would show*, so it is the estimator for **a claim generalising beyond these
> 49**, and it gives **[−44, +8]**, which spans zero. **Neither is the more secure number
> without qualification:** the fixed-question half-width is **downward-biased** by Jensen even
> though the variance estimate feeding it is unbiased, and **23 of these 38 questions are
> degenerate under both configs and contribute exactly zero to it**, so on this comparison — the
> one whose verdict the choice decides — its bias direction is toward **false exclusion**
> (`eval/stage6/summary.py`, `fixed_question_interval` docstring, *"BIAS OF THE HALF-WIDTH"*).
> **The C5n − C4 and C5b − C5n rows are deliberately left unrestated here**: this restatement
> covers C5-b − C4 only, and their bare `CI` must not be read as fixed-question.

> **An insertion containing no exemplars, no SQL, no schema identifier and no fact about the
> data — same position, same 1,129 tokens, retrieval identical — reproduces HALF of C5-b's
> loss.** Nine records of the eighteen.

**Pre-registered branch 1 fires:** C5n's delta lands inside C5-b's CI — **the CLUSTERED
interval, which is the one the pre-registration above named**; the pointer is made explicit here
only because the row now carries two — so **"exemplars
specifically" is unsupported.** Assumption **6(e) resolves against the exemplar reading**, and
**W10's retraction gains its second leg**: the first was a null with zero exemplars reproducing
the imitation *pattern*; this is a null with zero exemplars reproducing half the *loss*.

**What this does NOT establish, and the limit is the same shape as W10's.** ~~Every interval
here spans zero, including C5n's own.~~ **Corrected 2026-09-02, while declaring the targets on
this page and not silently replaced:** that sentence holds **under the CLUSTERED target only**.
Under the declared **FIXED-QUESTION** default, **C5-b − C4 is [−27.4, −8.6] and does NOT span
zero**. The two intervals the rest of this paragraph actually turns on — C5n − C4 and
C5-b − C5n — **do** span zero under **both** targets, as the paragraph itself states below, so
**nothing in the conclusion changes**; only the sweeping premise was wrong. Refuting an
attribution needs only that the effect be
**non-specific to exemplars**, which this shows. Establishing that the loss is **positional**
would need an effect that is itself established, and −9 with clustered CI [−28, +10] — or
fixed-question **[−18.6, +0.6]** — is not, under either target. **The arms
are not distinguishable from each other** (−9, clustered CI [−34, +16]; fixed-question
**[−18.2, +0.2]** — spans zero under both targets, so this conclusion does not turn on the
choice). **"Not distinguishable" is bounded by a floor as well as by those intervals:** this
design cannot detect a difference smaller than **10–12 questions — 20 to 24 percentage points —
at 80% power** (`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1), and
`docs/eval_limitations.md` **26** puts C5n − C4 at **~6× below** it. **That floor is computed at
n=49 pairs while both comparisons here are over 38 questions, so it is indicative for them and
not exact**; no MDE at n=38 has been computed in this repository. **Neither pair is shown to be
equal — each is shown to be smaller than this instrument can see.** The honest statement is that
the exemplar attribution is dead and no replacement is licensed.

**Falsifier: NOT FIRED.** All eleven at **0/5** under C5n, so the differential clause was never
even reached. **T37, the shape artifact that never counts, reached 4/5 under C5n against 0/5 at
C0** — the same behaviour it showed under both C5 arms, now under a block containing no SQL at
all, which is further evidence it is measuring the grader rather than the model.

**PREDICTION WRONG — the second time on refusals.** Predicted 26-30; **measured 21**, below C4's
30 and below C5-b's 26 and below every insertion config except C2's 20. Stage 6 predicted a
rise and got a fall; this predicted a narrow band around C4 and got a further fall. **Two
pre-registered refusal predictions, both wrong in the same direction.** The standing story —
that added context drives refusals up — does not survive: **the least informative insertion
yet measured produced the second-lowest refusal count.**



---

## C0-R — the baseline without the register. PRE-REGISTERED 2026-08-24, before the run

**This section owns C0-R's criterion.** Committed before any generation call, in its own
commit, with the criterion text in this diff.

### What it tests

Every retrieval config since C1 has been measured against a baseline whose prompt contains the
**ambiguity register** — 26 lines of trap annotation at the end of `docs/schema.md`. C4R
measured what happens when the register is *pinned into a retrieved context*; nothing has ever
measured what the baseline owes to it. If the register is carrying part of C0's 48.6%, then part
of what stage 5 called a "retrieval deficit" is **register loss**, not retrieval loss.

C0-R is C0 with `docs/schema.md` truncated at line 1396 — which removes the register and
nothing else, **measured: 3,789 chars, 951 cl100k tokens, 3.4% of the prompt**. Same rules
(`rules_hash 55daa89c5b026f2d`, identical to C0), same grader, same question order, 55 x 5.

**The corpus is not edited.** `docs/schema.md` is frozen; the truncated string is passed as
`corpus_override`, exactly as every retrieval config passes its retrieved fragments.

### The decision rule, with the threshold stated

Slot A's measured single-run dispersion at C0 v3 is **22-25 of 49 = 44.9%-51.0%** (mean 48.6%).
**This is an observed range over five runs, not a confidence interval and not an inferential
target** — `docs/stage4_design.md` states as much.

- **INERT — C0-R's 5-run mean lands INSIDE [44.9%, 51.0%].** The register does nothing at
  full-schema scale. The C0 baseline hardens: it is not resting on trap annotations, and
  stage 5's deficit is retrieval's, whole.
- **MATERIAL — C0-R's 5-run mean lands OUTSIDE that band.** Part of the C1-C4 deficit is
  register loss rather than retrieval loss, and **the headline becomes a pair of baselines** —
  every "retrieval scores N points below the baseline" sentence acquires "which baseline".

**Stated limitation of the threshold.** That band is the range of five *single runs*, not a
confidence interval on a *mean*. A mean is a tighter statistic than the runs it averages, so a
mean landing just inside the band is weaker evidence of inertness than the same value would be
as a single run. The clustered 95% CI on the C0-R-minus-C0 difference is reported beside the
verdict and is the number to prefer where the two disagree. The band is used because it was
pre-registered and is what the instruction named; the CI is reported because it is better.

### Falsifier, differential form

> **DISPROVED IF any of the ELEVEN reaches majority-pass under C0-R AND NOT under C0** — null
> 0.176. **T18 and T37 reported by name every run, never counted.**

### Refusals — predicted, with the track record attached

C0 refuses **0** of the answerable set. C0-R removes text and adds none, so the prediction is
**C0-R stays at or very near 0 (<= 2)**.

**Attached honestly: my last two refusal predictions were both wrong, in the same direction.**
Stage 6 predicted a rise and refusals fell; C5n predicted 26-30 and measured 21. Two failures
in the same direction mean the model behind these predictions is not reliable, and this
prediction is recorded as low-confidence rather than presented as a considered forecast.

### Ceiling

C0-R can only *remove* information. It cannot make a question newly answerable except by
removing a sentence that was misleading the model — which, given the corpus-as-active-cause
finding and the measured **~1 in 6 false rate among the corpus's hard checkable claims**
(`docs/validator_sideways.md`), is a live possibility rather than a rhetorical one. **A gain is
therefore an admissible outcome here**, unlike at C5n.

**Cost: 275 calls, ~$2.71.**

---

### C0-R — MEASURED 2026-08-24. The band says MATERIAL; the CI says not established; the DIRECTION inverts the hypothesis

**Cost $2.623** against ~$2.71 predicted — the first cost prediction in this project to land close.

```
C0    per-run [22, 23, 24, 25, 25]   mean 23.8/49 = 48.6%
C0-R  per-run [27, 23, 27, 27, 23]   mean 25.4/49 = 51.8%
```

**Pre-registered threshold: 44.9%-51.0%. C0-R's mean is 51.8% — OUTSIDE. Branch MATERIAL.**

**But the pre-registration also said which number to prefer when the two disagree, and they
disagree:**

```
C0-R minus C0, all 49:  +8 records   clustered 95% CI [-11, +27]   SPANS ZERO
                                     fixed-question   [-3.7, +19.7]  SPANS ZERO (default)
                        moved 17 of 49 (down 9, up 8)
```

Per the pre-registered text — *"the clustered 95% CI ... is the number to prefer where the two
disagree"* — **the effect is NOT established.** The band verdict is recorded because it was
pre-registered and it is what fired; the CI is recorded because it is the better statistic and
it does not support a claim in either direction. **Both stand.**

**NOT ESTABLISHED IS NOT ZERO, and the floor says by how much.** This comparison is over **all
49 questions**, which is the n the detection floor was computed at, so it applies here exactly:
**10–12 questions — 20 to 24 percentage points — at 80% power**
(`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1), with
`docs/eval_limitations.md` **26** putting C0-R − C0 at **~7× below** it. A +8-record difference
that far inside the floor is **uninformative, not negative**: this run does not show that
removing the register does nothing, and no sentence anywhere should read it that way.

### The direction inverts the hypothesis the run was commissioned on

The MATERIAL branch was written expecting the register to be *carrying* part of C0's score, so
that removing it would **lower** the baseline and part of stage 5's "retrieval deficit" would
turn out to be register loss.

**Measured, removal RAISES the baseline by 8 records.** If that direction is real, the
consequence runs the opposite way: a register-free baseline is *higher*, so the retrieval
configs are **further** below it, not closer. The deficit does not shrink — it grows. **No
sentence about the retrieval deficit should be softened on the strength of this run**, and the
"pair of baselines" framing, if it is ever adopted, makes C1-C4 look worse rather than better.

This is the outcome the pre-registration's ceiling note admitted in advance: *"A gain is
therefore an admissible outcome here"*, because the corpus misleads the model and **~1 in 6 of
its hard checkable claims is false** (`docs/eval_limitations.md` 19). The register is 26 lines
of trap annotation; the measured point estimate is that the baseline is better off without it.

### The rest

- **Falsifier NOT FIRED.** No member of the eleven reaches majority-pass under C0-R.
- **T37 1/5 under C0-R against 0/5 at C0** — reported by name, never counted.
- **Refusals 0, predicted <= 2. HELD** — the first refusal prediction in three to survive,
  and the one made with the least confidence.
- **Dispersion widened**: C0-R's runs span 23-27 against C0's 22-25, and its maximum exceeds
  C0's maximum. With five runs that is an observation, not a finding.

**What must not be said on this evidence:** that the register hurts the baseline. The point
estimate says so; the interval does not. What *can* be said is that **the register is not shown
to be inert, and nothing here licenses treating C0 as resting on it.**



---

## Slot C at C4 and C5-b — PRE-REGISTERED 2026-08-24, before the run. The last measurement.

**This section owns the criterion.** Committed before any generation call, in its own commit.

### What it tests

**Every delta in this project is one model.** C1, C2, C4, C4R, C5a, C5b, C6, C5n and C0-R were
all generated by `gemini-3.5-flash-lite`. Slot C (`glm-4.7`, a different lab and training
lineage) has run **C0 only** — 55 questions, one run. So every sentence of the form *"the
pipeline does not beat the baseline"* rests on a single model's behaviour, and nothing has
tested whether the **sign** of that gap is a property of the pipeline or of slot A.

One run of slot C at **C4** and at **C5-b**, ~$2, is the cheapest test of that.

### The measured slot A deltas the run must reproduce in sign

```
slot A, 5 runs:   C0 48.6%   C4 39.6%   C5b 32.7%
                  C4  - C0  =  -9.0 points
                  C5b - C0  = -15.9 points
                  C5b - C4  =  -6.9 points

slot C, 1 run:    C0 51.0%   <- the baseline the two new runs are measured against
```

### The decision rule

Both new runs are **single runs**, so the unit is the **sign of the delta**, never its size.

- **BOTH deltas negative** — C4 below C0 and C5-b below C4 on slot C as on slot A. **The
  single-model concern is bounded at one observation each.** The "pipeline does not beat the
  baseline" sentences stand unqualified, and the bound is stated as what it is: one run, not a
  replication.
- **EITHER delta flips sign** — C4 at or above slot C's C0, or C5-b at or above slot C's C4.
  **A model qualifier goes on every one of those sentences**, everywhere they appear, and the
  headline becomes "on slot A" rather than a general claim.

**Threshold, stated because a sign test on one run needs one.** A delta of **0.0 points
(exactly equal)** counts as **flipped**, not as agreeing — the null being tested is that the
pipeline is worse, so equality does not support it. Slot C's C0 is 25/49; a C4 or C5-b run
scoring 25 or higher flips.

### What one run can and cannot do, stated in advance

**Cannot:** establish a slot C effect size, produce an interval, or replicate slot A. One run
has no dispersion, and slot C's own C0 has none either — the comparison is single-run against
single-run on both sides.

**Can:** falsify the generality of the sign. A sign that flips on the first cross-lab
observation is strong evidence the claim was model-specific; a sign that holds is weak evidence
that it is not, and **the asymmetry is the point.** This run is worth ~$2 because of what a
flip would cost, not because agreement would prove much.

### Falsifier and refusals

> **DISPROVED IF any of the ELEVEN reaches majority-pass** — with one run, "majority" is
> **1/1**, so a single pass by any member fires it. Null is correspondingly weaker and the
> clause is reported, not treated as a strong test. **T18 and T37 by name, never counted.**

**Refusals: no prediction.** Three have been made, two were wrong in the same direction, and the
one that held was made with the least confidence. The number is reported without a forecast,
and that absence is deliberate rather than an oversight.

### Model verification, per the standing rule

`glm-4.7` is checked against the live catalogue **and** by a real call before the run, and an
overload is retried at least three times before any conclusion is drawn about the id.

**Cost: 110 calls, ~$2.** **After this run, measurement stops.** Anything that surfaces is
parked with a trigger, unread and unactioned.

---

### Slot C at C4 and C5-b — MEASURED 2026-08-24. The sign HOLDS. The falsifier fires, weakly.

**Cost $1.132** against ~$2 predicted. `glm-4.7` verified present in the live catalogue (9
models listed) **and** by 110 real calls, zero retries, zero errors.

```
slot C, 1 run each:   C0 25/49 = 51.0%    C4 21/49 = 42.9%    C5b 20/49 = 40.8%

   C4  - C0  =  -4 records   NEGATIVE — agrees with slot A
   C5b - C4  =  -1 record    NEGATIVE — agrees with slot A
   C5b - C0  =  -5 records   NEGATIVE — agrees with slot A

slot A, 5 runs:  C4-C0 -9.0 pts (-4.4 rec)   C5b-C4 -6.9 pts (-3.4 rec)   C5b-C0 -15.9 pts
```

**Pre-registered branch: BOTH DELTAS NEGATIVE.** No sign flipped, and the threshold was set so
that equality would have counted as a flip. **The single-model concern is bounded at one
observation each**, and it is stated as exactly that: **one run, not a replication.** The
"pipeline does not beat the baseline" sentences stand unqualified.

**Read the sizes only as a note, never as a result.** Slot C's C4-C0 (-4) sits close to slot A's
(-4.4 records), but its C5b-C4 is **-1** against slot A's **-3.4**. Single runs on both sides,
no dispersion on either — the criterion was sign-only for that reason and the sizes are recorded
without inference.

### The falsifier fires, and the pre-registration said it would be weak

> **T21 passes at slot C under BOTH C4 and C5-b** — genuine `PASS`, shape gate included. With
> one run "majority" is 1/1, so a single pass fires the clause.

This was written into the pre-registration before the run: *"with one run, 'majority' is 1/1, so
a single pass by any member fires it. Null is correspondingly weaker and the clause is reported,
not treated as a strong test."* **It is reported as fired and it is not treated as a strong
test.** One observation at 1/1 is not evidence a member has moved; the eleven's own null (0.176)
was computed over 25 runs per question.

**What is worth noting is WHICH member.** T21 is the question the equivalence audit showed is
*reachable* and grading-grain-affected — 31 records across six configs return the right
representative by name, and its strict failures at slot A's C4 were `PASS_WRONG_SHAPE` (x2) and
`FAIL_ERROR` (x3), never a wrong answer. A different lab passing it outright is consistent with
that reading and adds nothing to the knowledge-shaped question either way.

**T37 also passes at slot C's C5-b**, and **T18 is `PASS_WRONG_SHAPE` at both** — both reported
by name, both never counted, as at every config.

**Refusals: 7 at C4, 5 at C5-b. No prediction was made**, deliberately: three had been made,
two were wrong in the same direction, and the absence was recorded in advance rather than
after.



---

**`STATUS.md` is the authority on current state.** This document holds the plan and the
predictions; where the two disagree about what is true right now, `STATUS.md` wins.
