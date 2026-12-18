# The second run: result

Written by `reports/second_run_result.py` from the logs of `runs/second_run/`, as `docs/predictions/second_run.md` fixes the analysis. Every answer is graded twice, against the database with fingerprint `f8f97ef80d95314acbe461458bece08c` (anchor 2026-07-24): **original** (the grader as published) and **corrected** (the corrected reference queries of T17, T26 and T40, and the decline rule "stated cause" for D01, D02 and D06). Verdicts are taken under the original grading; the corrected figures are beside them and change no verdict.

Passes are out of attempts (questions × runs) on the 49 answerable questions unless a line says otherwise. Each difference has two 95% intervals: **fixed-question** (run-to-run noise on these questions; the default, and too narrow) and **clustered** (the questions as a sample). No correction is made for the number of comparisons: there are about a dozen, and one of them excluding zero by chance is likely.

## Drift

**C0 drifted.** The fixed-question interval of the difference from the saved run excludes zero. No saved first-edition run is used as a baseline for a new setup, and the predictions below, still judged as written, were made from a first edition that this rerun did not reproduce (the plan's words: "the model no longer reproduces"). The run can't tell a change in the model from a request setting or from the day: docs/predictions/second_run_addendum_2.md, section 2.

| Control | Grading | Rerun | Saved | Difference | Fixed-question | Clustered | Drifted |
|---|---|---|---|---|---|---|---|
| C0 vs `C0_raw_v3.jsonl` | original | 102/245 (41.6%) | 119/245 (48.6%) | -17 | [-28.8, -5.2] excludes 0 | [-33.7, -0.3] excludes 0 | yes |
| C0 vs `C0_raw_v3.jsonl` | corrected | 101/245 (41.2%) | 118/245 (48.2%) | -17 | [-28.8, -5.2] excludes 0 | [-33.7, -0.3] excludes 0 | yes (not a verdict) |
| C4 vs `C4_raw.jsonl` | original | 99/245 (40.4%) | 97/245 (39.6%) | +2 | [-7.5, +11.5] | [-14.3, +18.3] | no |
| C4 vs `C4_raw.jsonl` | corrected | 96/245 (39.2%) | 92/245 (37.6%) | +4 | [-5.5, +13.5] | [-12.3, +20.3] | no (not a verdict) |

Model versions the provider returned: C0: `gemini-3.5-flash-lite` 285; C4: `gemini-3.5-flash-lite` 302; C7: `gemini-3.5-flash-lite` 275; C8: `gemini-3.5-flash-lite` 275; C9: `gemini-3.5-flash-lite` 275.

Prompts of the controls that differ from the saved run's prompt for the same question: C0 0 of 275, C4 0 of 275.

## Runs used

5 of 5 runs are complete for all five setups and are analysed. No record is unused.

Records whose every attempt failed in transport, left out of every count (`docs/predictions/second_run_addendum_2.md`, section 1): none.

The logs record no time of call. The start and end times of the run, the number of calls and the spend are in `runs/second_run/README.md` (`docs/predictions/second_run_addendum_2.md`, section 6).

## Predictions for C7, C8 and C9

The rule: predicted passes = 97/190 of the attempts on the questions with every needed table, none on the others. A prediction has failed when the predicted passes lie outside the fixed-question 95% interval around the observed passes.

| Setup | Questions with every needed table | Predicted | Observed (original) | Fixed-question | Clustered | Prediction | Observed (corrected) |
|---|---|---|---|---|---|---|---|
| C7 Rerank at 13,000 | 42 of 49 | 107.2 | 106 of 245 | [100.5, 111.5] | [73.5, 138.5] | inside | 101 of 245 |
| C8 Lexical search alone | 31 of 49 | 79.1 | 83 of 245 | [75.3, 90.7] | [54.1, 111.9] | inside | 80 of 245 |
| C9 Dense search alone | 34 of 49 | 86.8 | 94 of 245 | [88.3, 99.7] | [62.3, 125.7] | **failed prediction** | 91 of 245 |


**What would contradict the finding**, setup by setup:

- **C7.** 1, a question without a needed table passing in 3 or more runs: **yes**, T16 (5 of 5) (5/35 (14.3%) on its 7 questions without every needed table). 2, on its 42 complete questions, C7 − C0 = +15, fixed-question [+5.6, +24.4] excludes 0: **yes**.
- **C8.** 1, a question without a needed table passing in 3 or more runs: **yes**, T04 (3 of 5) (3/90 (3.3%) on its 18 questions without every needed table). 2, on its 31 complete questions, C8 − C0 = +16, fixed-question [+6.1, +25.9] excludes 0: **yes**.
- **C9.** 1, a question without a needed table passing in 3 or more runs: **yes**, T16 (5 of 5) (5/75 (6.7%) on its 15 questions without every needed table). 2, on its 34 complete questions, C9 − C0 = +7, fixed-question [-1.8, +15.8]: no.

## The completeness split

Passes on the questions with every needed table, and on the others, per setup. C0 has every table for all 49.

| Setup | Grading | Complete questions | Passes on them | Passes on the others |
|---|---|---|---|---|
| C0 Full schema, rerun | original | 49 | 102/245 (41.6%) | — |
| C0 Full schema, rerun | corrected | 49 | 101/245 (41.2%) | — |
| C4 Rerank at 6,500, rerun | original | 38 | 99/190 (52.1%) | 0/55 (0.0%) |
| C4 Rerank at 6,500, rerun | corrected | 38 | 96/190 (50.5%) | 0/55 (0.0%) |
| C7 Rerank at 13,000 | original | 42 | 101/210 (48.1%) | 5/35 (14.3%) |
| C7 Rerank at 13,000 | corrected | 42 | 96/210 (45.7%) | 5/35 (14.3%) |
| C8 Lexical search alone | original | 31 | 80/155 (51.6%) | 3/90 (3.3%) |
| C8 Lexical search alone | corrected | 31 | 77/155 (49.7%) | 3/90 (3.3%) |
| C9 Dense search alone | original | 34 | 89/170 (52.4%) | 5/75 (6.7%) |
| C9 Dense search alone | corrected | 34 | 86/170 (50.6%) | 5/75 (6.7%) |

## Comparisons

Differences in passes, same day, with both intervals.

- **The original finding, same day (original grading):** C0 102/245 (41.6%), C4 99/245 (40.4%): **replicated** by 3 answers of 245 (the full schema passes more than Rerank; C4 − C0 fixed-question [-13.5, +7.5], clustered [-30.9, +24.9]).
- **The original finding, same day (corrected grading, not a verdict):** C0 101/245 (41.2%), C4 96/245 (39.2%): **replicated** by 5 answers of 245 (the full schema passes more than Rerank; C4 − C0 fixed-question [-15.5, +5.5], clustered [-32.9, +22.9]).

| Comparison | Population | Grading | Difference | Fixed-question | Clustered |
|---|---|---|---|---|---|
| C4 − C0 | the 49 | original | -3 | [-13.5, +7.5] | [-30.9, +24.9] |
| C4 − C0 | the 49 | corrected | -5 | [-15.5, +5.5] | [-32.9, +22.9] |
| C7 − C4 | the 49 | original | +7 | [-1.5, +15.5] | [-14.0, +28.0] |
| C7 − C4 | the 49 | corrected | +5 | [-3.5, +13.5] | [-16.0, +26.0] |
| C8 − C4 | the 49 | original | -16 | [-26.1, -5.9] excludes 0 | [-41.0, +9.0] |
| C8 − C4 | the 49 | corrected | -16 | [-26.1, -5.9] excludes 0 | [-41.0, +9.0] |
| C9 − C4 | the 49 | original | -5 | [-13.7, +3.7] | [-29.0, +19.0] |
| C9 − C4 | the 49 | corrected | -5 | [-13.7, +3.7] | [-29.0, +19.0] |
| C7 − C0 | the 49 | original | +4 | [-5.9, +13.9] | [-19.7, +27.7] |
| C7 − C0 | the 49 | corrected | +0 | [-9.9, +9.9] | [-23.8, +23.8] |
| C8 − C0 | the 49 | original | -19 | [-30.3, -7.7] excludes 0 | [-51.8, +13.8] |
| C8 − C0 | the 49 | corrected | -21 | [-32.3, -9.7] excludes 0 | [-53.7, +11.7] |
| C9 − C0 | the 49 | original | -8 | [-18.0, +2.0] | [-34.8, +18.8] |
| C9 − C0 | the 49 | corrected | -10 | [-20.0, -0.0] excludes 0 | [-36.7, +16.7] |
| C7 − C0 | C7's 42 complete | original | +15 | [+5.6, +24.4] excludes 0 | [-4.2, +34.2] |
| C7 − C0 | C7's 42 complete | corrected | +11 | [+1.6, +20.4] excludes 0 | [-8.4, +30.4] |
| C8 − C0 | C8's 31 complete | original | +16 | [+6.1, +25.9] excludes 0 | [-6.5, +38.5] |
| C8 − C0 | C8's 31 complete | corrected | +14 | [+4.1, +23.9] excludes 0 | [-8.7, +36.7] |
| C9 − C0 | C9's 34 complete | original | +7 | [-1.8, +15.8] | [-15.8, +29.8] |
| C9 − C0 | C9's 34 complete | corrected | +5 | [-3.8, +13.8] | [-17.9, +27.9] |

## Repair

No interval: before and after share the same first answers.

| Control | Grading | Before | After | Gain | First answers that failed (of 55 × runs; of the 49 × runs) | Repair records | Second answers that ran | Repaired and passed |
|---|---|---|---|---|---|---|---|---|
| C0 | original | 102/245 (41.6%) | 107/245 (43.7%) | +5 | 10; 10 | 10 | 10 | 5 (5 answerable) |
| C0 | corrected | 101/245 (41.2%) | 106/245 (43.3%) | +5 | 10; 10 | 10 | 10 | 5 (5 answerable) |
| C4 | original | 99/245 (40.4%) | 101/245 (41.2%) | +2 | 27; 27 | 27 | 10 | 2 (2 answerable) |
| C4 | corrected | 96/245 (39.2%) | 98/245 (40.0%) | +2 | 27; 27 | 27 | 10 | 2 (2 answerable) |

- **C0.** Prediction: gain at most 4; gain +5: **failed prediction**. A question without a needed table passing after Repair in 3 or more runs: no. The gain can't exceed this run's own 10 failed answers to answerable questions; the saved run had 4.
- **C4.** Prediction: gain at most 31; gain +2: holds. The sharper one, at most 9: holds (of this run's 27 failed answers to answerable questions, 6 are on questions with every needed table). A question without a needed table passing after Repair in 3 or more runs: no. The gain can't exceed this run's own 27 failed answers to answerable questions; the saved run had 31.

## Also reported

| Setup | Grading | 49 questions | 27 unchanged questions | Correct declines | Answerable questions refused |
|---|---|---|---|---|---|
| C0 Full schema, rerun | original | 102/245 (41.6%) | 59/135 (43.7%) | 13/30 (43.3%) | 6 |
| C0 Full schema, rerun | corrected | 101/245 (41.2%) | 58/135 (43.0%) | 21/30 (70.0%) | 6 |
| C4 Rerank at 6,500, rerun | original | 99/245 (40.4%) | 64/135 (47.4%) | 12/30 (40.0%) | 15 |
| C4 Rerank at 6,500, rerun | corrected | 96/245 (39.2%) | 61/135 (45.2%) | 19/30 (63.3%) | 15 |
| C7 Rerank at 13,000 | original | 106/245 (43.3%) | 62/135 (45.9%) | 12/30 (40.0%) | 8 |
| C7 Rerank at 13,000 | corrected | 101/245 (41.2%) | 57/135 (42.2%) | 19/30 (63.3%) | 8 |
| C8 Lexical search alone | original | 83/245 (33.9%) | 60/135 (44.4%) | 15/30 (50.0%) | 41 |
| C8 Lexical search alone | corrected | 80/245 (32.7%) | 57/135 (42.2%) | 22/30 (73.3%) | 41 |
| C9 Dense search alone | original | 94/245 (38.4%) | 69/135 (51.1%) | 11/30 (36.7%) | 41 |
| C9 Dense search alone | corrected | 91/245 (37.1%) | 66/135 (48.9%) | 20/30 (66.7%) | 41 |

- On the 49, original grading: the full schema is **not** ahead of every retrieval setup (lead -4 over C7).
- On the 49, corrected grading: the full schema is **not** ahead of every retrieval setup (lead +0 over C7).
- On the 27 questions whose wording never changed, original grading: the full schema is **not** ahead of every retrieval setup (lead -10 over C9).
- On the 27 questions whose wording never changed, corrected grading: the full schema is **not** ahead of every retrieval setup (lead -8 over C9).

| Part | Records | Prompt tokens | Output tokens | Thinking tokens | Replies without token counts | Dollars at the listed prices |
|---|---|---|---|---|---|---|
| C0 | 275 | 8,814,755 | 24,493 | 0 | 0 | $2.71 |
| C4 | 275 | 1,621,275 | 22,916 | 0 | 0 | $0.54 |
| C7 | 275 | 3,456,975 | 23,030 | 0 | 0 | $1.09 |
| C8 | 275 | 1,579,630 | 21,759 | 0 | 0 | $0.53 |
| C9 | 275 | 1,633,795 | 20,973 | 0 | 0 | $0.54 |
| C0 Repair | 10 | 322,757 | 1,729 | 0 | 0 | $0.10 |
| C4 Repair | 27 | 162,150 | 3,505 | 0 | 0 | $0.06 |

The runner's own count over every saved record, as it would resume: $5.57 of the $10.00 cap. It is the column's sum plus a charge for each reply without token counts (`docs/predictions/second_run_addendum.md`) and for each saved transport failure, which the column leaves out; it leaves out retried attempts, which are not saved.

