# Plan: the second run

Written and committed before any model is called for it, and before the retrieval results of
the new setups are built. Nothing below changes after that. If something has to, the change
is a new commit to this file, made before the step it affects, and the report says what
changed and why.

Every number in this file comes from the saved first-edition answers in `runs/generation/`,
from the saved retrieval results in `retrieval/manifests/`, or from
`reports/retrieval_recall.md`. No model was called to write it.

## What is fixed

- **Model:** `gemini-3.5-flash-lite`, the first edition's main model. Sampling parameters are
  not set, as before.
- **Prompt:** the same eight prompt rules, word for word (`generation/rules.py`: role,
  dialect, read_only, date_convention, output_contract, decline, schema, question). Only the
  schema text placed in the prompt differs between setups.
- **Questions:** the 55 gold questions as they are, 49 answerable and 6 to decline, asked in
  the pinned order (order hash `6146ae72add9`). No question is reworded or added.
- **Schema text:** `warehouse/schema.md` as it is. Its known false sentences stay
  (`warehouse/documentation_errors.md`).
- **Runs:** 5 per setup. A run is the 55 questions asked once.
- **Database:** the reference build, fingerprint `f8f97ef80d95314acbe461458bece08c`, build date
  2026-07-24.
- **Retries:** only a transport failure is retried, at most twice. A refusal, an empty answer
  or a truncated one is an answer.

## The setups

| Code | Setup | What goes in the prompt |
|---|---|---|
| C0 | Full schema, rerun | The whole schema document. The first edition's C0, run again as a same-day control. |
| C4 | Rerank at 6,500, rerun | The first edition's C4, from its saved retrieval result `retrieval/manifests/C4.json`, run again as a same-day control. |
| C7 | Rerank at 13,000 | C4's selection rule with one change: the token budget is 13,000, not 6,500. |
| C8 | Lexical search alone | The lexical (BM25) ranking of all 42 chunks, filled to 6,500. No dense search, no fusion, no reranking. |
| C9 | Dense search alone | The dense ranking of all 42 chunks, filled to 6,500. No lexical search, no fusion, no reranking. |
| C0 + Repair, C4 + Repair | Repair on the two controls | See "Repair". |

The fill is the first edition's, unchanged, in all of C7, C8 and C9: chunks enter in rank
order, the fill stops at the first chunk that doesn't fit, and the first chunk always enters.
The prompt overhead of 297 tokens counts against the budget. Tables go in whole. In C8 and C9
the preamble and the pitfalls register are chunks like any other and enter at their rank, as
in the first edition's Top-5. The dense search is the published one, not the windowed variant
of the recall report. In C7 they keep the place C4 gives them.

The retrieval result of each new setup is built once, before any call, saved as
`retrieval/manifests/C7.json`, `C8.json` and `C9.json`, and never rebuilt during the run.

## Repair

Repair is one extra step on the two controls. It answers one question: how much of the gap
could a system close by reading its own error messages?

- **When it applies.** To a first answer that isn't a decline (it doesn't contain the words
  CANNOT ANSWER), contains text, and whose SQL fails to execute: one of the grader's safety
  gates refuses it, or the database raises an error when it runs. The database is opened
  read-only and the statement goes through the same gates as in grading. An empty answer gets
  no Repair. An answer that runs and returns the wrong result gets no Repair either: knowing
  that it is wrong would need the reference result.
- **It doesn't know which questions should be declined.** The rule above reads the answer
  only, never the question's category, so it applies to all 55 questions alike.
- **What is sent back.** One second call, never a third. The second prompt is the first
  prompt, byte for byte, followed by this block, with the model's first answer and the error
  filled in:

  ```
  Your previous answer was:

  {first answer}

  It could not be run. The error was:

  {error}

  Answer the question again, following the same rules.
  ```

  The error is the first line of the database's error message, or the gate's reason for
  refusing the statement.
- **What it never sees.** The reference query, the reference result, the grade, or anything
  else derived from the answer key.
- **What is graded.** The second answer takes the place of the first. If it fails too, it is
  graded as a failure. If it declines, it is graded as a decline.
- **What is reported.** For each control: the pass rate before (the first answers) and after;
  how many first answers failed to execute; how many second answers ran; how many passed.

## How it runs

- **Same day, interleaved.** Run 1 of every setup, then run 2 of every setup, and so on, in
  the order C0, C4, C7, C8, C9. Every setup is therefore sampled across the same stretch of
  the day, and if the run stops early every setup has the same number of complete runs. The
  Repair calls are a separate pass, made after all first answers are saved, so they can't
  affect a first answer. If the run crosses midnight UTC or is resumed on another day, the
  report says so and gives the time of the first and the last call.
- **Before the first call**, each of these must hold or nothing is called:
  - the prompt of every question in C0 and in C4 has the same hash as in the saved first-
    edition log (`C0_raw_v3.jsonl`, `C4_raw.jsonl`), so a control differs from its saved run
    in nothing but the day;
  - the built database has the fingerprint above;
  - the model id is in the provider's list of models.
- **Logs.** One file per setup in `runs/second_run/`, and one per Repair pass. They are
  tracked from the first record. Nothing is written to `runs/generation/`: the full check
  counts the files there.

## The spending cap

The cap is **10.00 US dollars** for the whole second run, Repair included. The cost is
computed after every call from the token counts the provider reports, at the prices in
`reports/costs.py`, with thinking tokens added to output. A call that reports no token counts
is charged as the dearest call seen so far in its setup. Before each call the runner adds up
everything saved in `runs/second_run/`; if the total has reached the cap it stops and calls
nothing more.

If the cap stops the run, only the runs that are complete for all five setups are analysed.
The records of an unfinished run stay in the logs and are reported as unused.

The estimate, from the saved runs' token counts: about 5.6 dollars (C0 2.71, C4 0.55, C7 about
1.1, C8 and C9 about 0.55 each, Repair about 0.1). The dry run gives a closer figure. The cap
doesn't move with it.

## Grading

Every saved answer is graded twice and both are reported side by side, as in
`reports/corrected_grading.md`:
- **original:** the grader as published;
- **corrected:** the corrected reference queries for T17, T26 and T40, and the decline rule
  "stated cause" for D01, D02 and D06.

The predictions below were derived under the original grading, because the finding they come
from was. They are judged under the original grading. The corrected figures are reported
beside them and don't change a verdict.

## Drift: has the model changed since the first edition?

The two controls exist to answer this. Each is compared with its saved first-edition run, on
the 49 answerable questions: C0 with `C0_raw_v3.jsonl` (119 passes of 245), C4 with
`C4_raw.jsonl` (97 of 245).

- **The measure:** passes in the rerun minus passes in the saved run, with both intervals (see
  "Comparisons").
- **The rule:** a control has drifted if the fixed-question 95% interval of that difference
  excludes zero. That interval is the narrower of the two and errs toward calling drift.
- **How small a drift it can see:** if a rerun varies from run to run as its saved run did,
  the interval is about ±12 passes for C0 (4.9 points) and about ±10 for C4 (4.0 points). A
  smaller change can't be told from noise, and "no drift" means no more than that.
- **Also reported, without a rule:** the model version string the provider returns, the
  decline counts, and the answerable questions the model refused.

**If either control drifts:**
- the report says so first;
- no saved first-edition run is used as a baseline for a new setup;
- the predictions below are still judged as written, and the report adds that they were made
  from a first edition the model no longer reproduces.

**Whether or not it drifts,** every new setup is compared with the same-day controls, never
with a saved run. The saved figures are quoted beside them.

## Predictions for C7, C8 and C9

**The finding they come from.** In the first edition, Rerank (C4) retrieved every needed
table for 38 of the 49 questions. On those 38 it passed 97 of 190 attempts, 51.1%, exactly
what the full schema scored on the same 38. On the other 11 it passed 0 of 55.

**The rule.** For each new setup: predicted passes = 97/190 of the attempts on the questions
with every needed table, and none on the others.

| Setup | Questions with every needed table | Attempts on them | Predicted passes of 245 | Predicted pass rate |
|---|---|---|---|---|
| C7 Rerank at 13,000 | 42 of 49 | 210 | 107.2 | 43.8% |
| C8 Lexical alone | 31 of 49 | 155 | 79.1 | 32.3% |
| C9 Dense alone | 34 of 49 | 170 | 86.8 | 35.4% |

Where the counts come from: 42 is the 13,000 row of `reports/retrieval_recall.md`, section 1b.
31 and 34 were computed for this plan from the rankings saved in
`retrieval/manifests/quality_report.json`, filled by the rule above. The dry run rebuilds all
three from the retrieval code. If it gives another count, the prediction is the same formula
with the dry run's count, and the report gives both.

**What would contradict the finding.** Each is judged per setup.

1. **A pass without a needed table.** A question with a needed table missing passes in 3 or
   more of its 5 runs. Fewer passes than that on such a question are reported and don't
   contradict it. This is the first edition's own threshold. In the eight saved retrieval
   setups, 5 of 515 attempts on such questions passed, and no question passed more than 2 of
   5.
2. **With every table, not the full schema's score.** On the setup's own questions with every
   needed table, its passes differ from the same-day C0's passes on those same questions, and
   the fixed-question 95% interval of the difference excludes zero.

**When the predicted pass rate itself is wrong.** The predicted passes of 245 lie outside the
fixed-question 95% interval around the observed passes. That is reported as a failed
prediction, in those words, whether or not 1 or 2 holds.

**A weakness of the rule, known now.** 51.1% is the full schema's rate on C4's 38 questions.
Each new setup completes a different set of questions, and the saved full-schema run doesn't
score 51.1% on them: 102 of 210 (48.6%) on C7's 42, 78 of 155 (50.3%) on C8's 31, 90 of 170
(52.9%) on C9's 34. So the rule can miss by about 5 passes on C7 even if contradiction 2
doesn't fire. The rule is kept as stated. Contradiction 2 is the direct test.

**How the rule did in the first edition.** It is exact for C4 by construction. For Top-5 (C1),
which also puts whole tables in the prompt and adds nothing, it predicts 84.2 passes on the
33 questions with every needed table and 81 were observed, inside both intervals. Over the
eight saved retrieval setups, the predicted passes on those questions lie inside the
fixed-question interval for five (C1, C4, C4R, C5a, C6) and outside it for three: Top-10
Narrow, which prunes columns (C2), Rerank + examples (C5b) and Rerank + filler (C5n). They
lie inside the clustered interval for all eight. C7, C8 and C9 change nothing but which
whole tables are present.

**Under the corrected grading** the first edition's two figures on the 38 are 96 of 190 for
the full schema and 92 of 190 for C4, not 97 and 97. The equality is exact only under the
original grading.

## Prediction for Repair

Repair can only change an answer that failed to execute. The share of first answers that did
so in the saved runs is therefore its ceiling.

| Control | First answers that failed to execute, of 245 | Ceiling on the gain |
|---|---|---|
| C0 Full schema | 4 (3 database errors, 1 gate refusal) | 1.6 points |
| C4 Rerank at 6,500 | 31 (28 database errors, 3 gate refusals) | 12.7 points |

- **Prediction:** the pass rate after Repair exceeds the pass rate before by no more than the
  ceiling: 4 passes of 245 for C0, 31 for C4.
- **A sharper one for C4, from the finding:** 22 of its 31 failed answers were on questions
  with a needed table missing, where the finding says no answer passes. If that holds, Repair
  gains at most the other 9: 3.7 points.
- **When a prediction is wrong:** the gain is larger than the figure it gives. That is
  reported as a failed prediction, in those words.
- **What would contradict the finding:** a question with a needed table missing passes after
  Repair in 3 or more of its 5 runs, the same threshold as above.
- **What is arithmetic, not a finding:** the gain can never exceed the rerun's own count of
  failed first answers. If the rerun has more of them than the saved run, the report gives
  both counts.

## Comparisons

All on the 49 answerable questions, as a difference in passes out of 245, under both
gradings:

1. C0 rerun − C0 saved, and C4 rerun − C4 saved (drift).
2. C4 − C0, same day (the first edition's headline, measured again).
3. C7 − C4, C8 − C4 and C9 − C4 (what the budget, and each search alone, changes).
4. C7 − C0, C8 − C0 and C9 − C0: on all 49, and on each setup's questions with every needed
   table (contradiction 2). Beside them, the setup's passes on its other questions
   (contradiction 1).
5. Predicted against observed passes for C7, C8 and C9.
6. Repair: before and after, for C0 and for C4.

Also reported, as in the first edition: whether the full schema is ahead of every retrieval
setup, on the 49 and on the 27 questions whose wording never changed; the decline counts; the
answerable questions refused; tokens and dollars per setup.

**Both interval methods, for every difference in 1 to 5.**
- **Fixed-question:** given these 49 questions, how much of the difference could be
  run-to-run noise? It uses the spread across the 5 runs of each question. It is the default,
  and it is too narrow: a question that passes 0 or 5 times of 5 adds nothing to its width.
- **Clustered:** it treats the 49 questions as a sample and uses the spread across questions.
  It is the one to read for any claim beyond these 49.

Both are computed by the functions of `reports/paired_comparison.py`. When they disagree, both
are shown and the verdict rules above use the fixed-question one, as stated in each.

**Repair has no interval.** Before and after share the same first answers, so they aren't two
independent samples. The report gives the counts.

**No correction for the number of comparisons.** There are about a dozen. One of them
excluding zero by chance is likely, and the report reads them with that in mind.

## What couldn't be fixed in advance, and why

- **The day.** It isn't known yet. The plan fixes that everything runs on one day,
  interleaved, and what is reported otherwise.
- **The model behind the id.** A provider can change a model without changing its name. That
  can't be checked before calling it. The drift rule is the check.
- **The counts for C8 and C9.** They were computed from saved rankings, not yet from the
  retrieval code. The rule for a difference is above.
- **Prices and thinking tokens.** The prices are the provider's list prices as recorded in
  `reports/costs.py`. Whether this model now bills thinking tokens is known only from its
  first reply. The cap is in dollars and holds either way.

## What this doesn't measure

- One model, one schema, 49 answerable questions, 5 runs. The smallest difference these can
  show is large: the first edition put it at about 20 points on a comparison between setups.
- A retrieved table is not a used table. A pass shows the right result and the right names,
  not that the model reasoned from them.
- Repair is tested on two setups only, with one round and one wording of the second prompt.
- The corrected grading's decline rule was written after reading the first edition's replies.
  On the second run's replies it is applied as it stands, and its figures there are a first
  test of it, not a fitted description.
