# Plan: four repeat days of the two controls

Written 2026-12-18 and committed, alone, before any model is called for it. Nothing below
changes after that. If something has to, the change is a new commit to this file, made before
the day it affects, and the report says what changed and why.

No model was called to write it. Every number in it comes from `reports/second_run_result.md`,
`reports/corrected_grading.md` and `runs/second_run/`.

## The question

The two runs disagree. The full schema (C0) passed 119 of 245 attempts in the first run and
102 of 245 on 2026-12-16, the day of the second run; Rerank at 6,500 (C4) passed 97 and 99.
So the full schema led by 22 in the first run and by 3 in the second.

**Is the first run's full-schema score, 119 of 245, typical of this model on these prompts, or
was it not?** And, measured over more than one day: does the full schema lead Rerank?

## What is run

- **Setups:** C0 (full schema) and C4 (Rerank at 6,500, from its saved retrieval result
  `retrieval/manifests/C4.json`). Nothing else: no C7, C8 or C9, no Repair.
- **Model:** `gemini-3.5-flash-lite`. Sampling parameters are not set. The client is the
  second run's, unchanged, with the thinking setting of `docs/predictions/second_run_addendum_2.md`,
  section 2.
- **Prompts:** the second run's, word for word. Before the first call of each day the runner
  checks that every one of the 55 prompts of C0 and of C4 has the hash of the first run's saved
  log for that question (`runs/generation/C0_raw_v3.jsonl`, `runs/generation/C4_raw.jsonl`), as
  the second run did. If one differs, nothing is called that day.
- **Questions:** the 55 gold questions, in the pinned order (order hash `6146ae72add9`).
- **Runs:** 5 per setup per day. A run is the 55 questions asked once.
- **Order within a day:** interleaved rounds, as in the second run. Round 1 is run 1 of C0 (the
  55 questions in the pinned order), then run 1 of C4; round 2 is run 2 of C0, then of C4; and
  so on to round 5.
- **Retries:** only a transport failure is retried, at most twice, and the second run's rules
  for transport failures apply unchanged (`docs/predictions/second_run_addendum_2.md`, section
  1), except that no day is restarted (see "A failed or partial day").
- **Logs:** one file per setup and day, `runs/repeat_days/<date>/C0.jsonl` and
  `runs/repeat_days/<date>/C4.jsonl`. They are committed unedited after the fourth day.

## The days and the hour

| Day | Date (UTC) | Weekday | Start (UTC) |
|---|---|---|---|
| 1 | 2026-12-19 | Saturday | 23:14 |
| 2 | 2026-12-20 | Sunday | 23:14 |
| 3 | 2026-12-21 | Monday | 23:14 |
| 4 | 2026-12-22 | Tuesday | 23:14 |

- **The hour** is the second run's: it started at 23:14 UTC on 2026-12-16
  (`runs/second_run/README.md`). Time of day is held constant; the weekday is not.
- **Why not 2026-12-18.** This file is pushed on 2026-12-18 before 23:14 UTC, but a day's run
  also needs the runner, its tests and the full check, which are made after this file. The
  first day on which the run can be made sure to begin after all of that is 2026-12-19.
- **The run is started unattended**, by a scheduler, from one committed version of the code.
  If it hasn't started by 23:29 UTC, it is not started that day.
- A day's run took about 7 minutes of model time on 2026-12-16 (C0 234 s, C4 166 s, summed
  latency). A day whose run crosses midnight UTC belongs to the date it started.

## The five days

The analysis uses five days: **2026-12-16** (the second run: the first answers in
`runs/second_run/C0.jsonl` and `runs/second_run/C4.jsonl`; its Repair answers and its other
setups are not used) and the four days above. The first run is not one of the five: it is
what they are compared with.

## The rule

All counts are on the 49 answerable questions unless a line says otherwise.

**Rounds used.** A round of a day is **complete** when C0 and C4 each have an answer to all 55
questions in that round. A record whose every attempt failed in transport is not an answer.
Only complete rounds are used; the records of an incomplete round are reported as unused. A day
is **full** when all 5 of its rounds are complete.

**Measures**, each for C0 and for C4:

1. **Per-day passes:** the passes of each day, out of 49 × its complete rounds (245 on a full
   day), with the fixed-question 95% interval around them, computed as in
   `docs/predictions/second_run_addendum_2.md`, section 5.
2. **The range and the spread between days,** over the full days only: the lowest and the
   highest per-day passes (the range), their difference, and the sample standard deviation of
   the per-day passes (denominator: the number of full days minus one).
3. **Inside or outside.** The first run's score lies **inside** the range when lowest ≤ score ≤
   highest, both ends included; otherwise **outside**. The scores are **119** for C0 and **97**
   for C4. The report says by how many passes a score outside lies beyond the nearest end.
4. **Per-day lead:** C0 − C4 on each day, and the number of full days on which C0 passes more
   than C4.
5. **The pooled lead:** C0's passes minus C4's, summed over every complete round of the five
   days. Its **clustered 95% interval** is `clustered_ci` of `reports/paired_comparison.py`,
   on the 49 per-question differences of the pooled pass counts. Its fixed-question interval
   (`fixed_question_interval` of the same file, with the number of pooled rounds as the number
   of runs) is given beside it and decides nothing.
6. **The same on the 27 unchanged questions** (`reports/held_out_list.json`): measures 1 to 5
   with 27 questions in place of 49 (135 attempts on a full day). The first run's scores there
   are 70 of 135 for C0 and 64 of 135 for C4.

**Verdicts.**

- **V1, is 119 typical?** Given when there are at least 3 full days, otherwise "not enough full
  days" and no verdict. 119 inside C0's range: **typical**. Outside: **not reproduced**.
- **V2, is 97 typical?** The same for C4 with 97.
- **V3, the lead over five days,** on the 49: the clustered interval excludes zero and the lead
  is above zero: **the full schema leads**; excludes zero and the lead is below zero: **Rerank
  leads**; includes zero: **no lead shown**.
- **V4, the same on the 27,** with 70 and 64 in place of 119 and 97 for V1 and V2.

## What each outcome will be taken to mean

Written before any of the four days has run.

- **119 inside the range (typical).** The first run's full-schema score is within the
  variation of this model on these prompts across the five days. The difference between the
  first run and 2026-12-16 is then read as day-to-day variation of the size measure 2 shows,
  and the first run is not called unusual.
- **119 outside the range (not reproduced).** No full day came as high (or as low) as the first
  run. The first run's 119 is not used as the full schema's figure; the five days' figures are.
  Two limits, stated now: this can't say why (the model, the thinking setting of the second
  addendum, section 2, or the first run's day; the runs can't tell them apart), and it is weak
  evidence on its own. If the first run's day were simply one more day like the five, it would
  lie outside their range by chance with probability 2 in 6, one in 6 above and one in 6
  below. The report gives the distance beyond the nearest end beside the verdict.
- **The same two readings for C4 and 97.** If both scores are inside, the two runs'
  disagreement on the lead (22 against 3) is read as day-to-day variation. If 119 is outside
  and 97 inside, the first run's lead of 22 is not taken as typical, because its full-schema
  side is not.
- **A lead whose clustered interval includes zero (no lead shown).** Over five days, these 49
  questions can't show the full schema ahead of Rerank, or behind it, beyond what the choice of
  questions explains. The report gives the half-width of the interval as the smallest lead
  these data could have shown. It does not say the two are equal.
- **A lead whose clustered interval excludes zero.** Over the five days the setup that leads
  does so beyond what the choice of these questions explains. It says nothing about other
  models, schemas, days or questions.
- **Whatever the outcome,** the headline's figure for the lead is the pooled lead with its
  clustered interval, and the single-day figures of the two runs are quoted beside it.
- **When the 27 and the 49 disagree,** the report says so and the headline gives both. The 49
  decide the headline's lead.

## Grading

Every answer is graded twice, as in `reports/corrected_grading.md` and the second run:
**original** (the grader as published) and **corrected** (the corrected reference queries for
T17, T26 and T40, and the decline rule "stated cause" for D01, D02 and D06). Every verdict
above is read under the **original** key. The corrected figures are given beside every
original one and change no verdict; under the corrected key the first run's scores are 118 of
245 for C0 and 92 for C4 (69 and 59 of 135 on the 27).

## A failed or partial day

- **No day is rerun, resumed or replaced because of its result,** nor for any other reason
  within this plan. The runner refuses a date that already has a log folder, a date not among
  the four above, and a fifth new day.
- **A day that makes no request** (the machine is off, the run doesn't start by 23:29 UTC, the
  pre-flight fails, the model isn't in the provider's list) is a failed day. It is reported, it
  has no data, and it is not replaced.
- **A day that stops early** (the cap, 5 questions in a row failed in transport, a crash) is
  kept as it is. Its complete rounds enter measures 1, 4 and 5. It is not a full day, so it
  doesn't enter the range. A question whose every attempt failed in transport is not asked
  again: its round is incomplete.
- **A replacement day** needs a new commit to this file before that day, approved by the
  repository's owner, within the total cap.
- **With fewer than 3 full days** among the five, V1, V2 and V4's range verdicts are not given;
  V3 and V4's pooled leads are, over the complete rounds there are, and the report says how
  many.

## The caps

- **4.00 US dollars on any one day, 16.00 in total.** A day's cap is the lower of 4.00 and
  16.00 minus what the earlier repeat days spent.
- The spend is counted as in the second run: from the token counts the provider reports, at
  the prices in `reports/costs.py`, thinking tokens added to output, with the charging rules of
  `docs/predictions/second_run_addendum.md` applied within the day's folder. Before every
  request the runner compares the day's spend with the day's cap; at the cap it makes no
  further request. One reply can take the spend past the cap; the overshoot is at most one
  reply.
- **The estimate:** 3.25 dollars a day (C0 2.71, C4 0.54, the second run's cost for these two),
  13.00 for the four days. A day whose replies cost more than about 23% above that is stopped by
  the cap, and is then a partial day.

## What couldn't be fixed in advance

- **The weekday.** The four days are a Saturday to a Tuesday; 2026-12-16 was a Wednesday. Only
  the time of day is held constant.
- **The model behind the id.** The provider can change it without changing its name. The
  model version string it returns is reported for each day.
- **The order within a round.** C0 always goes first, as in the second run. Not randomised.
- **Days are not independent draws.** Five consecutive days, one hour each. The range and the
  spread describe these five days, not every day.
- **The first run's settings.** Its records don't say whether thinking was requested (second
  addendum, section 2). The five days all use the second run's setting.
