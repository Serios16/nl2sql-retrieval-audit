# Measured result — stage 4, config C0, model A

Companion to `stage4_c0.md`, which was committed before any generation call and **has not been
edited**. This file records what actually happened.

Run: 55 questions × 5 runs = **275 calls**, `gemini-3.5-flash-lite`, config C0 (full
`docs/schema.md`, no retrieval), primary anchor `2026-07-24`, build fingerprint
`28da15637304c7b63e0b8e410baa787b` (aarch64). Zero errors, zero retries, 275/275 calls
reported usage. `model_version` returned `gemini-3.5-flash-lite` on every call.

---

## Headline

| | |
|---|---|
| **Pass rate, 49 answerable, primary anchor** | **mean 15.4/49 = 31.4%**, range 14–18 (28.6%–36.7%) |

> **Re-grade note.** 31.4% is the figure at the build this run was generated against
> (`28da1563…`). Re-graded against the current build it is **31.8%** — B03 run 4 moved
> when D11 #4 (`delisted_date` tied to `is_active`) closed. The figure below is left as
> published; the correction is booked in `db/README.md`, which owns the run-log
> inventory. `eval/stage4/report.py` now refuses this pairing without `--allow-mismatch`.

| Decline, reported separately | **3/6 = 50.0%**, identical in all five runs |
| Counterfactual, discriminating subset | **42/42 primary passes held**, on the **19-question** discriminating subset |

Per run: 15, 15, 15, 14, 18 of 49. Plus 1–2 `PASS_WRONG_SHAPE` per run, which are **not**
counted as passes.

The counterfactual subset is 19, not 47 and not 49: 21 questions discriminate at all, minus
T14 and T33, which the portability test declares non-portable. Every primary pass on those 19
also passed at anchor `2027-01-24`. **No candidate was caught hardcoding** — but the check only
covers 19 of 49, and only 15 of the 31 scalar questions (`docs/eval_limitations.md` entry 5).

Pooled outcomes over all 5 runs (answerable only, n = 245):

```
  FAIL_WRONG_RESULT     120 (49.0%)
  PASS                   77 (31.4%)
  DECLINE_INCORRECT      31 (12.7%)   model refused an answerable question
  FAIL_ERROR             11 ( 4.5%)   candidate SQL did not execute
  PASS_WRONG_SHAPE        6 ( 2.4%)
```

By category, pooled:

```
  BASELINE         19/40  = 47.5%
  TRAP             58/190 = 30.5%
  RETRIEVAL_HARD    0/15  =  0.0%
```

## Variance across the five runs

```
  mean 15.4/49 (31.4%)   min 14   max 18
  flip count (outcome not constant across all 5 runs): 18 of 49
    B03 R02 T02 T03 T07 T08 T10 T11 T12 T13 T17 T19 T20 T23 T28 T31 T36 T40
  intersection-of-5 (passed in every run): 11/49 = 22.4%
  union-of-5        (passed in ≥1 run)   : 20/49 = 40.8%
```

**18 of 49 questions are not stable across runs**, against a headline that moves by only 4
points. The stable core is 11 questions; 9 more pass sometimes. Sampling parameters are
deprecated and unset, so this is observed dispersion under the provider's default sampler, not
a confidence interval, and no error bar is attached.

## Traps

38 trap questions, one per trap in the register (trap 24 is a DECLINE, trap 32 has no
question). A trap question passing means the trap was avoided.

```
  avoided per run: 11, 11, 11, 11, 14   mean 11.6 of 38
  avoided in at least one run: 16 of 38
  avoided in all five runs   :  8 of 38
```

## Extraction policy, measured offline

Re-extracted all 275 recorded responses with first-fenced-block and with last-fenced-block:

```
  responses with a fenced block  : 165 of 275
  responses with >1 fenced block :   0
  first-block != last-block      :   0   <-- disagreement count
```

**Zero disagreement: the choice never mattered on this run.** No response contained a second
fenced block, so there was no draft for last-block to prefer. Note that the harness's
`extract_sql` takes the *first* block (`_FENCE.search`), while `stage4_design.md` D-4 specified
the last; that divergence is real, was not reconciled by changing code, and is measured here to
be immaterial. See the note in D-4.

## Cost

From the API's own token counts — 275 of 275 calls reported usage, so this is a total over
complete data:

```
  prompt tokens      8,807,530  x $0.30/M  =  $2.642
  completion tokens     22,701  x $2.50/M  =  $0.057
  thinking tokens            0  (0 calls reported any)
  ------------------------------------------------------
  TOTAL                                        $2.699     vs settled $2.76  (-2.2%)
```

Mean prompt 32,027 tokens/call against the 32,042 predicted in D-8 — **0.05% out**. Mean
completion 83 tokens, below the 150 assumed, which is the whole of the gap to $2.76.

Latency: mean 909 ms, min 670, max 2,165.

---

## The prediction: wrong, and wrong in a way it did not anticipate

`stage4_c0.md` predicted **26/49 (53%), range 18–33**. Measured **15.4/49 (31.4%), range
14–18**. The result falls **below the predicted range entirely** — the top of the measured
range only just touches the bottom of the predicted one.

The trap prediction held: predicted 16 of 40 avoided unaided (range 10–24), measured mean 11.6
of 38 per run, 16 avoided in at least one run. That is inside the range.

**The prediction's stated diagnosis for a low score was also wrong.** It said: "Score below 18.
Then the failure is probably mechanical — output contract or date convention — not
comprehension." Measured:

- **Date convention: fully obeyed.** 0 of 275 candidates used a date literal; 147 used
  `CURRENT_DATE` and 128 needed no date expression.
- **Output contract: obeyed.** Only 6 of 245 answerable outcomes were `PASS_WRONG_SHAPE`
  (2.4%).

So the failure is **not** mechanical. It is `FAIL_WRONG_RESULT` at 49% — the model writes
clean, executable, correctly-shaped, correctly-dated SQL that returns the wrong number. The
prediction was wrong about the level and wrong about the reason, and both are recorded here
rather than amended above.

Two things the prediction did not consider at all:

- **31 refusals on answerable questions** (12.7% of outcomes), across 9 distinct questions —
  T09, T38, T39, R03 refused in all five runs. The `decline` rule gave the model a sanctioned
  way to refuse, and it used it on questions that are answerable. The prediction assumed
  refusal would only matter on the 6 DECLINE questions.
- **RETRIEVAL_HARD scored 0 of 15.** The prediction expected 1–2 of 3 per run.

**On the "if the baseline scores high" framing:** it did not. The blind session had the same
full schema and avoided all 40 traps; this model, with the same corpus and no execution
access, avoided a mean of 11.6 of 38. That gap is the measurement stage 4 exists to produce —
the corpus is sufficient, and single-shot reading of it is not what the blind session was
doing.
