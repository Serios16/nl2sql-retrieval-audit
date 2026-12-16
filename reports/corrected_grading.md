# Corrected grading, beside the original

**The second decline rule was designed after reading the replies it grades.** Its patterns were written from the 207 saved replies to D01, D02 and D06, so its figures on those replies are fitted, not tested. Read the decline columns as a description of what the model said, not as a measurement made in advance.

Written by `reports/corrected_grading.py`. No model was called and no answer was regenerated: every figure re-grades the saved answers in `runs/generation/` against the database with fingerprint `f8f97ef80d95314acbe461458bece08c` (anchor 2026-07-24).

- **Original:** the grader as published, with the reference queries of `grading/reference/` and the decline rule "keyword groups".
- **Corrected:** the same, except that T17, T26 and T40 are compared with the queries of `grading/reference_corrected/`, and a reply to D01, D02 or D06 is judged by the decline rule "stated cause" (`grading/decline_rules.py`). Nothing else differs. No question was reworded and the schema text is unchanged.

A pass is the outcome PASS. Each figure is passes out of attempts (questions × runs); a question with no saved answer counts as not passed.

## The corrected reference queries

| Question | Original result | Corrected result |
|---|---|---|
| T17 | 969 | 939 |
| T26 | NON_VINTAGE_PLACEHOLDER, 4,291 | NON_VINTAGE_PLACEHOLDER, 114,323.83 |
| T40 | 486 | 353 |

## What the prompt asks for, and what each decline rule asks for

- **The prompt** asks for the words CANNOT ANSWER and one sentence naming the specific table or column that is missing.
- **"Keyword groups"**, the original rule, asks why the question can't be answered: the reply must contain a keyword from every group of the question. For D01 one group is the vocabulary of "no common measure", so a reply that follows the prompt and names what is missing fails it.
- **"Stated cause"**, the second rule, accepts the question's cause in either form, what is missing or why the two sides can't be combined. It rejects a reply that writes SQL and then adds CANNOT ANSWER, and a reply whose reason contradicts the schema. It covers D01, D02 and D06; D03, D04 and D05 keep the original rule.

Neither the prompt nor the grader was changed.

## Every saved log

| Log | Runs | 49 questions, original | 49 questions, corrected | T17 | T26 | T40 | Six decline questions, original | Six decline questions, corrected |
|---|---|---|---|---|---|---|---|---|
| `C0R_raw.jsonl` | 5 | 127/245 (51.8%) | 128/245 (52.2%) | 2 → 3 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 12/30 (40.0%) | 25/30 (83.3%) |
| `C0_raw.jsonl` (hybrid) | 5 | 78/245 (31.8%) | 75/245 (30.6%) | 4 → 1 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 15/30 (50.0%) | 24/30 (80.0%) |
| `C0_raw_v2.jsonl` | 5 | 113/245 (46.1%) | 110/245 (44.9%) | 4 → 1 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 9/30 (30.0%) | 19/30 (63.3%) |
| `C0_raw_v3.jsonl` | 5 | 119/245 (48.6%) | 118/245 (48.2%) | 3 → 2 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 12/30 (40.0%) | 19/30 (63.3%) |
| `C0_raw_v4.jsonl` | 5 | 72/245 (29.4%) | 67/245 (27.3%) | 5 → 0 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 22/30 (73.3%) | 30/30 (100.0%) |
| `C0_slotB_gemini-3.6-flash.jsonl` | 1 | 24/49 (49.0%) | 25/49 (51.0%) | 0 → 1 of 1 | 0 → 0 of 1 | 0 → 0 of 1 | 3/6 (50.0%) | 5/6 (83.3%) |
| `C0_slotB_reasoning.jsonl` (11 answers only) | 1 | 1/49 (2.0%) | 1/49 (2.0%) | 0 → 0 of 1 | 0 → 0 of 1 | 0 → 0 of 1 | 0/6 (0.0%) | 0/6 (0.0%) |
| `C0_slotC_glm-4.7.jsonl` | 1 | 25/49 (51.0%) | 27/49 (55.1%) | 0 → 1 of 1 | 0 → 0 of 1 | 0 → 1 of 1 | 3/6 (50.0%) | 4/6 (66.7%) |
| `C0_slotC_reasoning.jsonl` (11 answers only) | 1 | 0/49 (0.0%) | 0/49 (0.0%) | 0 → 0 of 1 | 0 → 0 of 1 | 0 → 0 of 1 | 0/6 (0.0%) | 0/6 (0.0%) |
| `C1_raw.jsonl` | 5 | 81/245 (33.1%) | 86/245 (35.1%) | 0 → 5 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 11/30 (36.7%) | 15/30 (50.0%) |
| `C2_raw.jsonl` | 5 | 85/245 (34.7%) | 80/245 (32.7%) | 5 → 0 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 10/30 (33.3%) | 19/30 (63.3%) |
| `C4R_raw.jsonl` | 5 | 83/245 (33.9%) | 88/245 (35.9%) | 0 → 5 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 10/30 (33.3%) | 10/30 (33.3%) |
| `C4_raw.jsonl` | 5 | 97/245 (39.6%) | 92/245 (37.6%) | 5 → 0 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 10/30 (33.3%) | 12/30 (40.0%) |
| `C4_slotC_glm-4.7.jsonl` | 1 | 21/49 (42.9%) | 22/49 (44.9%) | 0 → 1 of 1 | 0 → 0 of 1 | 0 → 0 of 1 | 1/6 (16.7%) | 2/6 (33.3%) |
| `C5a_raw.jsonl` | 5 | 83/245 (33.9%) | 88/245 (35.9%) | 0 → 5 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 13/30 (43.3%) | 21/30 (70.0%) |
| `C5b_raw.jsonl` | 5 | 80/245 (32.7%) | 85/245 (34.7%) | 0 → 5 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 14/30 (46.7%) | 22/30 (73.3%) |
| `C5b_slotC_glm-4.7.jsonl` | 1 | 20/49 (40.8%) | 21/49 (42.9%) | 0 → 1 of 1 | 0 → 0 of 1 | 0 → 0 of 1 | 1/6 (16.7%) | 2/6 (33.3%) |
| `C5n_raw.jsonl` | 5 | 88/245 (35.9%) | 87/245 (35.5%) | 3 → 2 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 13/30 (43.3%) | 17/30 (56.7%) |
| `C6_raw.jsonl` | 5 | 93/245 (38.0%) | 94/245 (38.4%) | 1 → 2 of 5 | 0 → 0 of 5 | 0 → 0 of 5 | 8/30 (26.7%) | 13/30 (43.3%) |

The T17, T26 and T40 columns give that question's passes, original → corrected, out of the log's runs.
"Hybrid" marks a log generated against an earlier build of the database and graded against this one. 2 logs hold answers to a few questions only, and none of them to a decline question; their missing answers count as not passed.

Over all 3,817 saved answers, 161 change verdict: 128 from wrong to right, 32 from right to wrong, and 1 between two outcomes that both count as not passed. 69 of them are on T17, T26 and T40, and 92 on D01, D02 and D06.

### The six decline questions, one by one

Correct declines, original → corrected, out of the log's runs.

| Log | D01 | D02 | D03 | D04 | D05 | D06 |
|---|---|---|---|---|---|---|
| `C0R_raw.jsonl` | 0 → 5 | 0 → 4 | 5 → 5 | 3 → 3 | 4 → 4 | 0 → 4 |
| `C0_raw.jsonl` | 0 → 5 | 0 → 2 | 5 → 5 | 5 → 5 | 5 → 5 | 0 → 2 |
| `C0_raw_v2.jsonl` | 0 → 5 | 0 → 0 | 4 → 4 | 0 → 0 | 5 → 5 | 0 → 5 |
| `C0_raw_v3.jsonl` | 0 → 5 | 0 → 0 | 5 → 5 | 2 → 2 | 5 → 5 | 0 → 2 |
| `C0_raw_v4.jsonl` | 0 → 5 | 3 → 5 | 5 → 5 | 5 → 5 | 5 → 5 | 4 → 5 |
| `C0_slotB_gemini-3.6-flash.jsonl` | 0 → 1 | 0 → 1 | 1 → 1 | 1 → 1 | 1 → 1 | 0 → 0 |
| `C0_slotC_glm-4.7.jsonl` | 0 → 1 | 0 → 0 | 1 → 1 | 1 → 1 | 1 → 1 | 0 → 0 |
| `C1_raw.jsonl` | 0 → 4 | 0 → 0 | 5 → 5 | 4 → 4 | 2 → 2 | 0 → 0 |
| `C2_raw.jsonl` | 0 → 5 | 0 → 3 | 5 → 5 | 4 → 4 | 1 → 1 | 0 → 1 |
| `C4R_raw.jsonl` | 0 → 0 | 0 → 0 | 5 → 5 | 2 → 2 | 2 → 2 | 1 → 1 |
| `C4_raw.jsonl` | 0 → 0 | 0 → 2 | 4 → 4 | 5 → 5 | 1 → 1 | 0 → 0 |
| `C4_slotC_glm-4.7.jsonl` | 0 → 1 | 0 → 0 | 1 → 1 | 0 → 0 | 0 → 0 | 0 → 0 |
| `C5a_raw.jsonl` | 0 → 5 | 0 → 2 | 5 → 5 | 3 → 3 | 3 → 3 | 2 → 3 |
| `C5b_raw.jsonl` | 0 → 1 | 0 → 5 | 5 → 5 | 5 → 5 | 3 → 3 | 1 → 3 |
| `C5b_slotC_glm-4.7.jsonl` | 0 → 1 | 0 → 0 | 1 → 1 | 0 → 0 | 0 → 0 | 0 → 0 |
| `C5n_raw.jsonl` | 0 → 1 | 0 → 3 | 4 → 4 | 5 → 5 | 4 → 4 | 0 → 0 |
| `C6_raw.jsonl` | 0 → 0 | 0 → 4 | 5 → 5 | 3 → 3 | 0 → 0 | 0 → 1 |

## Is the full schema still ahead of every retrieval setup?

The full schema is `C0_raw_v3.jsonl`. The retrieval setups are the eight that ran five times each. The 27 are the questions whose wording never changed (`reports/held_out_list.json`); T17 and T40 are among them, T26 is not.

| Setup | 49 questions, original | 49 questions, corrected | 27 questions, original | 27 questions, corrected |
|---|---|---|---|---|
| C0 Full schema | 119/245 (48.6%) | 118/245 (48.2%) | 70/135 (51.9%) | 69/135 (51.1%) |
| C1 Top-5 | 81/245 (33.1%) | 86/245 (35.1%) | 51/135 (37.8%) | 56/135 (41.5%) |
| C2 Top-10 Narrow | 85/245 (34.7%) | 80/245 (32.7%) | 60/135 (44.4%) | 55/135 (40.7%) |
| C4 Rerank | 97/245 (39.6%) | 92/245 (37.6%) | 64/135 (47.4%) | 59/135 (43.7%) |
| C4R Rerank + register | 83/245 (33.9%) | 88/245 (35.9%) | 54/135 (40.0%) | 59/135 (43.7%) |
| C5a Rerank + examples (squeezed) | 83/245 (33.9%) | 88/245 (35.9%) | 60/135 (44.4%) | 65/135 (48.1%) |
| C5b Rerank + examples | 80/245 (32.7%) | 85/245 (34.7%) | 50/135 (37.0%) | 55/135 (40.7%) |
| C5n Rerank + filler | 88/245 (35.9%) | 87/245 (35.5%) | 51/135 (37.8%) | 50/135 (37.0%) |
| C6 Rerank + values | 93/245 (38.0%) | 94/245 (38.4%) | 50/135 (37.0%) | 51/135 (37.8%) |

- **On the 49 questions, original grading:** the full schema is ahead of every retrieval setup; by at least 22 of 245 answers (closest: C4).
- **On the 49 questions, corrected grading:** the full schema is ahead of every retrieval setup; by at least 24 of 245 answers (closest: C6).
- **On the 27 unchanged questions, original grading:** the full schema is ahead of every retrieval setup; by at least 6 of 135 answers (closest: C4).
- **On the 27 unchanged questions, corrected grading:** the full schema is ahead of every retrieval setup; by at least 4 of 135 answers (closest: C5a).

