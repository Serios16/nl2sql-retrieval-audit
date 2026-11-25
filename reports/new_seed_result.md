# New seed, step 2: the 19 saved logs graded at seed 45, and the two verdicts

Pre-registration: `docs/predictions/new_seed_replication.md`. Step 1, committed before this
grading (43f8f0f): `reports/new_seed_blind_comparison.md`. Nothing was rerun or adjusted after
a result was seen. This file reports what ran and what it returned; it certifies nothing.

## Result in short

- **Verdict A: replicated by the pre-registered rule, and provisional.** At seed 45 the C0 log
  `C0_raw_v3` is strictly higher than each of the eight retrieval configurations in all 16
  comparisons, and again in all 16 with the three REFERENCE WRONG questions of step 1 removed.
  It is provisional because verdict B has 24 flips in class 2.
- **Verdict B: 40 of 3,817 records changed verdict**, on three questions only (T22 26, T14 11,
  T33 3). Class 1: 16. Class 2: 24, all on T22, all decided by duplicate rows. Class 3: 0.
  Class 4: 0.
- The smallest lead is on the 27 held-out questions: C0 70 passes of 135 against C4's 64. That
  is 1.2 questions over five runs. Section g of the pre-registration says a lead under one
  question would not be called a replication; this one is just above it.

## What ran

Everything ran in a scratch clone of this repository at 43f8f0f, so no tracked file here
changed; the clone's `git status --porcelain` was empty after each pass.

- Original database: built in the clone with `python3 warehouse/build.py --as-of 2026-07-24`
  (exit 0); `warehouse/verify.py` exit 0, "assertions: 86/86 passed", "NULL GUARD: PASS",
  "FINGERPRINT: PASS" (f8f97ef80d95314acbe461458bece08c). `WINE_DB` unset.
- Seed 45: `WINE_DB` set to the accepted database (fingerprint
  3d31ab8af24304fcf5ac14787ae2d923, anchor 2026-07-24).
- On each database: `reports/pass_rates.py --log L` and `--log L --json` for the 19 logs; the
  ten `reports/by_reference_completeness.py` rows and the seven `reports/paired_comparison.py`
  rows of `freeze/tools/commands.tsv`; `reports/held_out_split.py`. At seed 45 `pass_rates.py`
  and `held_out_split.py` ran with `--allow-mismatch`; on the original database without it,
  except `pass_rates.py` for `C0_raw`, whose fingerprint differs from every build (flag below).
- Exit codes: 114 of the 116 producer runs exited 0. `paired_comparison.py C0R C0` exited 1 on
  both databases (no manifest `C0R.json`); 1 is the exit `freeze/expected.json` records for
  that row.
- `held_out_split.json` as written on the original database is byte-equal to the tracked
  `reports/held_out_split.json`. At seed 45 every row of it carries `"hybrid": true`, and its
  own cross-check (grade_run against grade_all) reports 0 disagreements on all 11 logs, on
  both databases.
- Per-record outcomes for verdict B come from `pass_rates.grade_all`, called once per log and
  database. They were checked against the producers: the pass count of every log equals the
  sum of `per_run_pass` in its `--json` output (19 logs, both databases), and the held-out
  count equals `held_out_split.json` (11 logs, both databases).
- 8 of the 49 reference results are the same on both databases (T10, T19, T21, T22, T38, R02, B01, B06); 41 differ.

## Pass rates per log

PASS per run over the 49 answerable questions, as `pass_rates.py` prints it, and the held-out
27 (passes over questions times runs). "held-out source": `split` = `held_out_split.py`;
`records` = counted from the per-record outcomes, for the logs that script does not grade.

| log | runs | original: per run | original: 49 | seed 45: per run | seed 45: 49 | original: 27 | seed 45: 27 | held-out source | flag |
|---|---|---|---|---|---|---|---|---|---|
| C0R_raw | 5 | [27, 23, 27, 27, 23] | 127/245 = 51.8% | [27, 23, 27, 27, 23] | 127/245 = 51.8% | 73/135 = 54.1% | 73/135 = 54.1% | split | reported; not in verdict A |
| C0_raw | 5 | [15, 15, 15, 15, 18] | 78/245 = 31.8% | [15, 15, 15, 15, 18] | 78/245 = 31.8% | 66/135 = 48.9% | 66/135 = 48.9% | split | C0 v1: generated against an earlier build; in neither verdict |
| C0_raw_v2 | 5 | [22, 22, 25, 23, 21] | 113/245 = 46.1% | [22, 21, 24, 22, 21] | 110/245 = 44.9% | 71/135 = 52.6% | 71/135 = 52.6% | records | reported; not in verdict A |
| C0_raw_v3 | 5 | [22, 23, 24, 25, 25] | 119/245 = 48.6% | [21, 23, 24, 25, 24] | 117/245 = 47.8% | 70/135 = 51.9% | 70/135 = 51.9% | split | verdict A baseline |
| C0_raw_v4 | 5 | [12, 18, 16, 14, 12] | 72/245 = 29.4% | [11, 18, 16, 13, 12] | 70/245 = 28.6% | 41/135 = 30.4% | 41/135 = 30.4% | records | reported; not in verdict A |
| C0_slotB_gemini-3.6-flash | 1 | [24] | 24/49 = 49.0% | [24] | 24/49 = 49.0% | 16/27 = 59.3% | 16/27 = 59.3% | records | reported; not in verdict A |
| C0_slotB_reasoning | 1 | [1] | 1/49 = 2.0% | [2] | 2/49 = 4.1% | 0/27 = 0.0% | 1/27 = 3.7% | records | reported; not in verdict A |
| C0_slotC_glm-4.7 | 1 | [25] | 25/49 = 51.0% | [26] | 26/49 = 53.1% | 15/27 = 55.6% | 15/27 = 55.6% | records | reported; not in verdict A |
| C0_slotC_reasoning | 1 | [0] | 0/49 = 0.0% | [0] | 0/49 = 0.0% | 0/27 = 0.0% | 0/27 = 0.0% | records | reported; not in verdict A |
| C1_raw | 5 | [15, 17, 15, 18, 16] | 81/245 = 33.1% | [14, 16, 15, 18, 16] | 79/245 = 32.2% | 51/135 = 37.8% | 51/135 = 37.8% | split | verdict A |
| C2_raw | 5 | [15, 20, 17, 16, 17] | 85/245 = 34.7% | [15, 20, 17, 16, 17] | 85/245 = 34.7% | 60/135 = 44.4% | 60/135 = 44.4% | split | verdict A |
| C4R_raw | 5 | [16, 16, 19, 15, 17] | 83/245 = 33.9% | [16, 16, 19, 15, 16] | 82/245 = 33.5% | 54/135 = 40.0% | 54/135 = 40.0% | split | verdict A |
| C4_raw | 5 | [20, 17, 19, 22, 19] | 97/245 = 39.6% | [20, 17, 19, 22, 19] | 97/245 = 39.6% | 64/135 = 47.4% | 64/135 = 47.4% | split | verdict A |
| C4_slotC_glm-4.7 | 1 | [21] | 21/49 = 42.9% | [22] | 22/49 = 44.9% | 15/27 = 55.6% | 15/27 = 55.6% | records | reported; not in verdict A |
| C5a_raw | 5 | [16, 16, 16, 19, 16] | 83/245 = 33.9% | [17, 15, 18, 19, 16] | 85/245 = 34.7% | 60/135 = 44.4% | 61/135 = 45.2% | split | verdict A |
| C5b_raw | 5 | [17, 17, 17, 14, 15] | 80/245 = 32.7% | [16, 16, 17, 13, 14] | 76/245 = 31.0% | 50/135 = 37.0% | 50/135 = 37.0% | split | verdict A |
| C5b_slotC_glm-4.7 | 1 | [20] | 20/49 = 40.8% | [21] | 21/49 = 42.9% | 15/27 = 55.6% | 15/27 = 55.6% | records | reported; not in verdict A |
| C5n_raw | 5 | [18, 18, 18, 17, 17] | 88/245 = 35.9% | [18, 18, 18, 17, 17] | 88/245 = 35.9% | 51/135 = 37.8% | 51/135 = 37.8% | split | verdict A |
| C6_raw | 5 | [20, 19, 17, 19, 18] | 93/245 = 38.0% | [20, 19, 17, 19, 18] | 93/245 = 38.0% | 50/135 = 37.0% | 50/135 = 37.0% | split | C6: prompt values read from the original database |

The mean pass rate of `pass_rates.py` is the 49-question figure above (mean over runs of the
questions passed, over 49).

## The two summaries

Both ran on both databases. Their outputs differ between the databases only where a T22, T14
or T33 count enters. Lines that differ, of each output: `by_reference_completeness.py` C1 8,
C2 4, C4 4, C4R 8, C5a 10, C5b 12, C5n 4, C6 4, C4 slot C 8, C5b slot C 8;
`paired_comparison.py` C5a/C4 14, C5b/C4 10, C5n/C4 0, C6/C4 0, C5b/C5n 10, C5b/C5a 12,
C0R/C0 0 (exit 1 on both).

| summary line at seed 45 (original in brackets) | value |
|---|---|
| C5b against C4 on C5b's 38 reference-complete questions | -22 records, clustered 95% CI [-46, +2], spans zero (original: -18, [-44, +8]) |
| the same, fixed-question 95% CI | [-31.2, -12.8], excludes zero (original: [-27.4, -8.6]) |
| C5a, questions with complete references (n=34) | 48.8% (original 47.6%) |
| C1, questions with complete references (n=33) | 47.9% (original 49.1%) |

A defect seen in a producer, reported and not fixed: `by_reference_completeness.py` prints the
C0 baseline line and its "delta" from two literals (23.80, 48.6%), the original database's
figures. At seed 45 C0 is 23.40 = 47.8%, so the delta lines of that summary are 0.8 points too
large there. Verdict A does not use them.

## Verdict A

Rule (section d): replicated if `C0_raw_v3` is strictly higher than each of C1, C2, C4, C4R,
C5a, C5b, C5n and C6, on all 49 answerable questions and on the 27 held-out ones: 16
comparisons, equal is not higher. All figures are at seed 45. Every C6 figure is flagged: its
prompts contain values read from the original database.

### All 49 questions

| configuration | C0 (`C0_raw_v3`) | configuration | C0 strictly higher | lead, in records |
|---|---|---|---|---|
| C1 | 117/245 = 47.8% | 79/245 = 32.2% | yes | +38 |
| C2 | 117/245 = 47.8% | 85/245 = 34.7% | yes | +32 |
| C4 | 117/245 = 47.8% | 97/245 = 39.6% | yes | +20 |
| C4R | 117/245 = 47.8% | 82/245 = 33.5% | yes | +35 |
| C5a | 117/245 = 47.8% | 85/245 = 34.7% | yes | +32 |
| C5b | 117/245 = 47.8% | 76/245 = 31.0% | yes | +41 |
| C5n | 117/245 = 47.8% | 88/245 = 35.9% | yes | +29 |
| C6 (flagged) | 117/245 = 47.8% | 93/245 = 38.0% | yes | +24 |

### The 27 held-out questions

| configuration | C0 (`C0_raw_v3`) | configuration | C0 strictly higher | lead, in records |
|---|---|---|---|---|
| C1 | 70/135 = 51.9% | 51/135 = 37.8% | yes | +19 |
| C2 | 70/135 = 51.9% | 60/135 = 44.4% | yes | +10 |
| C4 | 70/135 = 51.9% | 64/135 = 47.4% | yes | +6 |
| C4R | 70/135 = 51.9% | 54/135 = 40.0% | yes | +16 |
| C5a | 70/135 = 51.9% | 61/135 = 45.2% | yes | +9 |
| C5b | 70/135 = 51.9% | 50/135 = 37.0% | yes | +20 |
| C5n | 70/135 = 51.9% | 51/135 = 37.8% | yes | +19 |
| C6 (flagged) | 70/135 = 51.9% | 50/135 = 37.0% | yes | +20 |

**As pre-registered: replicated** (16 of 16 comparisons hold).

Without the questions step 1 classed REFERENCE WRONG (T17, T26, T40; T17 and T40 are held out),
counted from the per-record outcomes of the same grading:

### 46 questions (49 less T17, T26, T40)

| configuration | C0 (`C0_raw_v3`) | configuration | C0 strictly higher | lead, in records |
|---|---|---|---|---|
| C1 | 114/230 = 49.6% | 79/230 = 34.3% | yes | +35 |
| C2 | 114/230 = 49.6% | 80/230 = 34.8% | yes | +34 |
| C4 | 114/230 = 49.6% | 92/230 = 40.0% | yes | +22 |
| C4R | 114/230 = 49.6% | 82/230 = 35.7% | yes | +32 |
| C5a | 114/230 = 49.6% | 85/230 = 37.0% | yes | +29 |
| C5b | 114/230 = 49.6% | 76/230 = 33.0% | yes | +38 |
| C5n | 114/230 = 49.6% | 85/230 = 37.0% | yes | +29 |
| C6 (flagged) | 114/230 = 49.6% | 92/230 = 40.0% | yes | +22 |

### 25 held-out questions (27 less T17, T40)

| configuration | C0 (`C0_raw_v3`) | configuration | C0 strictly higher | lead, in records |
|---|---|---|---|---|
| C1 | 67/125 = 53.6% | 51/125 = 40.8% | yes | +16 |
| C2 | 67/125 = 53.6% | 55/125 = 44.0% | yes | +12 |
| C4 | 67/125 = 53.6% | 59/125 = 47.2% | yes | +8 |
| C4R | 67/125 = 53.6% | 54/125 = 43.2% | yes | +13 |
| C5a | 67/125 = 53.6% | 61/125 = 48.8% | yes | +6 |
| C5b | 67/125 = 53.6% | 50/125 = 40.0% | yes | +17 |
| C5n | 67/125 = 53.6% | 48/125 = 38.4% | yes | +19 |
| C6 (flagged) | 67/125 = 53.6% | 49/125 = 39.2% | yes | +18 |

**Without the REFERENCE WRONG questions: replicated** (16 of 16 comparisons hold).

**Verdict A is provisional**: verdict B puts 24 flips in class 2, and the pre-registration
says the verdict stays provisional until each is resolved. They are not resolved here. What
can be measured without resolving them: if every class 2 record is given its verdict on the
original database instead, C0 has 119 of 245 and 70 of 135, and the nearest configuration is
C4 with 97 of 245 and C4 with 64 of 135; T22 is not a held-out question, so the held-out
figures do not move. All 16 comparisons hold either way.

What limits the result, from section g:

- The smallest lead is 6 records of 135 (C4, held out), and 6 of 125 without the REFERENCE
  WRONG questions (C5a). One question over five runs is 5 records.
- Seed 45 is the first of 45 candidates to pass rule b: 44 failed. The filter on the pinned
  entities is strong, and all 40 flips are on pinned questions (T14, T22, T33).
- At seed 45 the pinned SKU has one CONSENSUS row for next quarter (one region, one period, one
  version; 21 rows of all types on the original database, 4 at seed 45). A candidate that sums
  every version, or takes the latest by creation date, returns the reference's figure there.
  T14's trap does not separate candidates at seed 45.
- Step 1 classed six further questions AMBIGUOUS. They stay in every figure above.
- The identity of the blind check differs from section f as written; see step 1.

For comparison, the same 16 comparisons on the original database, from the same run: C0
119/245 = 48.6% and 70/135 = 51.9%; the nearest configuration C4 with 97/245 = 39.6% and 64/135 = 47.4%.

## Verdict B

A flip is a record whose outcome on seed 45 differs from its outcome on the original
database (any of the grader's outcomes, not only PASS against not-PASS).

| log | records | flips | of them across the PASS boundary | class 1 | class 2 | class 3 | class 4 | transitions |
|---|---|---|---|---|---|---|---|---|
| C0R_raw | 275 | 0 | 0 | 0 | 0 | 0 | 0 | none |
| C0_raw | 275 | 0 | 0 | 0 | 0 | 0 | 0 | none |
| C0_raw_v2 | 275 | 3 | 3 | 0 | 3 | 0 | 0 | PASS -> FAIL_WRONG_RESULT: 3 |
| C0_raw_v3 | 275 | 2 | 2 | 0 | 2 | 0 | 0 | PASS -> FAIL_WRONG_RESULT: 2 |
| C0_raw_v4 | 275 | 2 | 2 | 0 | 2 | 0 | 0 | PASS -> FAIL_WRONG_RESULT: 2 |
| C0_slotB_gemini-3.6-flash | 55 | 1 | 0 | 0 | 1 | 0 | 0 | FAIL_WRONG_RESULT -> PASS_WRONG_SHAPE: 1 |
| C0_slotB_reasoning | 11 | 1 | 1 | 1 | 0 | 0 | 0 | FAIL_WRONG_RESULT -> PASS: 1 |
| C0_slotC_glm-4.7 | 55 | 1 | 1 | 0 | 1 | 0 | 0 | FAIL_WRONG_RESULT -> PASS: 1 |
| C0_slotC_reasoning | 11 | 0 | 0 | 0 | 0 | 0 | 0 | none |
| C1_raw | 275 | 2 | 2 | 0 | 2 | 0 | 0 | PASS -> FAIL_WRONG_RESULT: 2 |
| C2_raw | 275 | 0 | 0 | 0 | 0 | 0 | 0 | none |
| C4R_raw | 275 | 1 | 1 | 1 | 0 | 0 | 0 | PASS -> FAIL_WRONG_RESULT: 1 |
| C4_raw | 275 | 0 | 0 | 0 | 0 | 0 | 0 | none |
| C4_slotC_glm-4.7 | 55 | 1 | 1 | 0 | 1 | 0 | 0 | FAIL_WRONG_RESULT -> PASS: 1 |
| C5a_raw | 275 | 9 | 4 | 7 | 2 | 0 | 0 | FAIL_WRONG_RESULT -> PASS: 3; FAIL_WRONG_RESULT -> PASS_WRONG_SHAPE: 5; PASS -> FAIL_WRONG_RESULT: 1 |
| C5b_raw | 275 | 10 | 4 | 6 | 4 | 0 | 0 | FAIL_WRONG_RESULT -> PASS_WRONG_SHAPE: 6; PASS -> FAIL_WRONG_RESULT: 4 |
| C5b_slotC_glm-4.7 | 55 | 2 | 1 | 1 | 1 | 0 | 0 | FAIL_WRONG_RESULT -> PASS: 1; FAIL_WRONG_RESULT -> PASS_WRONG_SHAPE: 1 |
| C5n_raw | 275 | 5 | 0 | 0 | 5 | 0 | 0 | FAIL_WRONG_RESULT -> PASS_WRONG_SHAPE: 3; PASS_WRONG_SHAPE -> FAIL_WRONG_RESULT: 2 |
| C6_raw | 275 | 0 | 0 | 0 | 0 | 0 | 0 | none |
| total | 3817 | 40 | 22 | 16 | 24 | 0 | 0 | |

By question: T14 class 1: 11, T22 class 1: 2, T22 class 2: 24, T33 class 1: 3.

### The rule

Applied mechanically to every flip, in the pre-registered order 3, 2, 1, then 4. All 40 flips
are between outcomes where both queries ran (PASS, PASS_WRONG_SHAPE, FAIL_WRONG_RESULT), so
each has the candidate's and the reference's result set on both databases.

- Class 3: the question is one step 1 classed REFERENCE WRONG (T17, T26, T40). No flip.
- Class 2, any of: (a) on the database where the record fails, candidate and reference are
  equal under the grader's `normalize` at precision 1 or 0 (float tolerance); (b) they are
  equal there with NULL read as 0 (NULL handling); (c) on both databases the candidate's
  distinct rows equal the reference's distinct rows, so only the number of repeated rows
  differs (duplicate rows). (a) and (b) matched no flip. (c) matched 24.
- Class 1: any other flip where both queries ran: the result sets are equal on one database
  and differ on the other in their distinct rows, so the two queries compute different things
  and the data decides whether that shows.
- Class 4: anything else (an error or a refusal on one side only). No flip.

Rule (c) is a judgement about the pre-registration, which lists float tolerance, row order,
ties, empty or NULL results and dates as examples of class 2 and does not name duplicate
rows. It is put in class 2 because the answer to the question, the set of reps, is the same
as the reference's on both databases and only the grader's multiset comparison separates
them. Read the other way (a query without DISTINCT computes a different thing) these 24 are
class 1 and nothing is in class 2. The row order of rule (a)'s list cannot decide an outcome:
`normalize` sorts rows. Not checked mechanically: ties at a cut-off (one flipped candidate
uses LIMIT, C5b_raw T14 run 3, read by hand below) and a pass that rests on the grader
discarding column identity.

### Every flip that is not class 1: 24, all T22, all class 2

T22 asks which rep held territory TER000000000009 in the first quarter of last year. The
reference selects DISTINCT reps and returns FR000000000006 and FR000000000009 on both
databases. The candidates below select the rep without DISTINCT, one row per history row. On
the original database four history rows of that territory overlap the reference's window (two
per rep); at seed 45 two do. So a query can return each rep once on one database and more
than once on the other.

Not all of these candidates ask about the same window as the reference. 16 of the 24 build it
from the quarter of today less one year, which is the third quarter of last year, not the
first; others use the effective dates or a window that starts before the quarter. Their
distinct reps still equal the reference's on both databases, which is what rule (c) tests, and
the pre-registered order puts a flip in class 2 before class 1 is considered. Resolving them
means deciding, record by record, whether the pass on one database was earned.

| log | run | original | seed 45 | candidate rows, original | candidate rows, seed 45 |
|---|---|---|---|---|---|
| C0_raw_v2 | 2 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_raw_v2 | 3 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_raw_v2 | 4 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_raw_v3 | 1 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_raw_v3 | 5 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_raw_v4 | 1 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_raw_v4 | 4 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C0_slotB_gemini-3.6-flash | 1 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | FR...6 x2, FR...9 x2 | FR...6, FR...9 |
| C0_slotC_glm-4.7 | 1 | FAIL_WRONG_RESULT | PASS | FR...6 x2, FR...9 x2 | FR...6, FR...9 |
| C1_raw | 1 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C1_raw | 2 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C4_slotC_glm-4.7 | 1 | FAIL_WRONG_RESULT | PASS | FR...6 x2, FR...9 x2 | FR...6, FR...9 |
| C5a_raw | 1 | FAIL_WRONG_RESULT | PASS | FR...6 x2, FR...9 x2 | FR...6, FR...9 |
| C5a_raw | 2 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5b_raw | 1 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5b_raw | 2 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5b_raw | 4 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5b_raw | 5 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5b_slotC_glm-4.7 | 1 | FAIL_WRONG_RESULT | PASS | FR...6 x2, FR...9 x2 | FR...6, FR...9 |
| C5n_raw | 1 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | FR...6 x2, FR...9 | FR...6, FR...9 |
| C5n_raw | 2 | PASS_WRONG_SHAPE | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5n_raw | 3 | PASS_WRONG_SHAPE | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6, FR...9 x3 |
| C5n_raw | 4 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | FR...6 x2, FR...9 | FR...6, FR...9 |
| C5n_raw | 5 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | FR...6 x4, FR...9 | FR...6, FR...9 |

### The 16 class 1 flips

| log | question | run | original | seed 45 | candidate result, original | candidate result, seed 45 | reference, original | reference, seed 45 |
|---|---|---|---|---|---|---|---|---|
| C0_slotB_reasoning | T33 | 1 | FAIL_WRONG_RESULT | PASS | 27593 | 4334 | 10418 | 4334 |
| C4R_raw | T22 | 5 | PASS | FAIL_WRONG_RESULT | FR...6, FR...9 | FR...6 | FR...6, FR...9 | FR...6, FR...9 |
| C5a_raw | T14 | 1 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 28786 | 6902 | 12545 | 6902 |
| C5a_raw | T14 | 2 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 28786 | 6902 | 12545 | 6902 |
| C5a_raw | T14 | 3 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 28786 | 6902 | 12545 | 6902 |
| C5a_raw | T14 | 4 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 28786 | 6902 | 12545 | 6902 |
| C5a_raw | T14 | 5 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 28786 | 6902 | 12545 | 6902 |
| C5a_raw | T22 | 3 | FAIL_WRONG_RESULT | PASS | FR...6 | FR...6, FR...9 | FR...6, FR...9 | FR...6, FR...9 |
| C5a_raw | T33 | 3 | FAIL_WRONG_RESULT | PASS | 2537 | 4334 | 10418 | 4334 |
| C5b_raw | T14 | 1 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 1344, 3186, 4114, 5245, 6951, 7946 | 6902 | 12545 | 6902 |
| C5b_raw | T14 | 2 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 28786 | 6902 | 12545 | 6902 |
| C5b_raw | T14 | 3 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 1344 | 6902 | 12545 | 6902 |
| C5b_raw | T14 | 4 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 1344, 3186, 4114, 5245, 6951, 7946 | 6902 | 12545 | 6902 |
| C5b_raw | T14 | 5 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 1344, 3186, 4114, 5245, 6951, 7946 | 6902 | 12545 | 6902 |
| C5b_raw | T33 | 3 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 16216 | 4334 | 10418 | 4334 |
| C5b_slotC_glm-4.7 | T14 | 1 | FAIL_WRONG_RESULT | PASS_WRONG_SHAPE | 14535 | 6902 | 12545 | 6902 |

- T14 (11, all C5a and C5b logs, all FAIL_WRONG_RESULT to PASS_WRONG_SHAPE): the candidates sum
  or list every CONSENSUS version, or take the latest by creation date. On the original
  database that differs from the latest version per period; at seed 45 there is one row, so
  it does not. PASS_WRONG_SHAPE is not a PASS, so none of these enters verdict A. The LIMIT
  candidate (C5b_raw run 3) returns the single row at seed 45: no tie is involved.
- T33 (3): candidates that filter differently from the reference (HIGH confidence only over
  all types; HIGH and MEDIUM; no forecast type) meet the reference's figure at seed 45, where
  the latest CONSTRAINED row is the only one their filters leave.
- T22 (2): C4R_raw run 5 has its two date bounds the wrong way round and loses FR000000000009
  at seed 45; C5a_raw run 3 tests one day and PRIMARY rows only, and finds both reps at seed
  45 but one on the original database.

## Flags (section f)

- **C6.** Its prompts contain values read from the original database. C6 stays in verdict A and
  every C6 figure is flagged. Measured: C6 has 93/245 = 38.0% at seed 45 and 93/245 = 38.0% on the
  original database, the same per-run counts, and no record of it flipped.
- **Slot B and slot C logs** (`C0_slotB_*`, `C0_slotC_*`, `C4_slotC_glm-4.7`,
  `C5b_slotC_glm-4.7`) and the other C0 logs (`C0_raw`, `C0_raw_v2`, `C0_raw_v4`, `C0R_raw`)
  are graded and in the tables above. They are not part of verdict A.
- **The blind check.** Section f names `docs/blind_check_1.md` and `docs/blind_check_2.md`.
  The list of REFERENCE WRONG questions used here comes from the blind answers at seed 45
  (`docs/blind_check_1_seed45.md`, `docs/blind_check_2_seed45.md`), compared in step 1; the
  original files record no comparison with the references. Verdict A is shown both ways above.
- **C0 v1** (`C0_raw`) was generated against an earlier build (fingerprint 28da1563...), so its
  "original" verdicts are already hybrid. It is reported, flagged, and in neither verdict. It
  has 78/245 = 31.8% on both databases and no flip.
- At seed 45 every log is graded against a database other than the one its answers were
  written for; `pass_rates.py` prints its MISMATCH warning on all 19.
