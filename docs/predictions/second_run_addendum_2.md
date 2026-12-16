# Second addendum to the plan: transport failures, thinking, and four reporting rules

Written 2026-12-16, after the plan (`docs/predictions/second_run.md`, commit 021f6cd) and its
first addendum (`docs/predictions/second_run_addendum.md`, commit 713f754), and before any
model is called for the second run. Neither is edited. Where this file and one of them differ,
this file holds. Nothing here changes a prediction, a threshold or a grading rule.

## 1. A question whose every attempt fails in transport

The plan retries a transport failure at most twice. A transport failure is one of the error
classes the runner retries: transport, rate limit, unavailable. When all of a question's
attempts fail that way, no answer came back, and:

- **It is recorded.** The record is saved in the setup's log (or in the Repair log) as the
  orchestrator writes it, with its error class. The provider's error text in it is scrubbed
  first: the value of any environment variable whose name ends in `_KEY` or `_TOKEN`, any
  string that starts with `AIza`, the value after `key=`, `token=` and the like, a bearer
  token, and any run of 32 or more letters, digits, `_` or `-` are each replaced by
  `[scrubbed]`.
- **It is not an answer.** It is excluded from every count: it doesn't make a run complete,
  it isn't graded, and it is in no pass count, decline count, Repair count or comparison.
  Repair is never called for it. The result report gives the number of such records, log by
  log.
- **It is asked again on restart.** When the runner starts again, the question is asked again
  in its place in its round. Within one start it is not asked again, so one start makes at
  most three attempts at a question, as the plan says. The same holds for a Repair call.
- **The run stops after 5 consecutive transport failures**: five questions in a row, in the
  order they are asked across the setups and the Repair pass, each with every attempt failed
  in transport. The runner then makes no further request and says why, as it does at the cap.
  Any other outcome resets the count, and each start begins at zero. What was saved stays.
- **What it costs.** Unchanged from the first addendum: while the runner runs, every failed
  attempt that reports token counts is charged at those counts, retried or not, and one that
  reports none is charged nothing. When the runner starts again, a saved transport failure
  without token counts is charged as a reply without token counts.

## 2. Thinking

The client (`generation/client.py`, `GeminiClient.complete`) sends `include_thoughts=True` with
every request and saves the thought text it gets back. Every setup of this run, the two
controls and Repair included, uses that same setting.

The saved first-edition controls may have been made without it; this is not known. Their
records (`C0_raw_v3.jsonl` and `C4_raw.jsonl`, 275 each) have no `reasoning_text` field, and
their thinking token count is null in all 550. A record doesn't say what the request sent. A
difference between a control and its saved run can therefore come from this setting as well
as from the model, and this run can't tell the two apart.

## 3. The original finding, on the same day

The first edition found the full schema ahead of Rerank. It is **replicated** on the day of the
second run if the full-schema control (C0) passes more of the 245 attempts on the 49
answerable questions than the Rerank control (C4). The difference is reported with both
intervals, fixed-question and clustered. The rule is on the counts; neither interval decides
it. As for every verdict, it is read under the original grading, with the corrected grading
beside it. With fewer than five complete runs, 245 is 49 times the number of complete runs.

## 4. If the cap stops the Repair pass

Repair is then reported for the completed pairs only, those whose Repair call returned an
answer, and the Repair figures are labelled **partial**. A failed first answer without a
completed Repair call keeps its first answer in the "after" count and is listed. The same holds
if a stop on transport failures ends the Repair pass and no later start completes it.

## 5. The interval around one setup's passes

The prediction check needs a fixed-question 95% interval around one setup's observed passes,
not around a difference. It is computed by `fixed_question_interval` of
`reports/paired_comparison.py`, called through `intervals` of `reports/second_run_result.py`
with the setup's pass count per question as the first side and zero for every question as the
second. The second side adds nothing to the variance, so the interval is the observed passes
± 1.96 × the square root of the sum, over the 49 questions, of x(n − x)/(n − 1), where x is a
question's passes and n the number of runs. The clustered interval beside it is `clustered_ci`
of the same file, on the per-question pass counts.

## 6. The time of the run

The plan's sentence in "How it runs", "If the run crosses midnight UTC or is resumed on another
day, the report says so and gives the time of the first and the last call.", is withdrawn. The
logs record no time of call, and the runner doesn't read the clock. The builder notes the UTC
start and end times of each start of the runner in the session's report instead. The result
report doesn't give them.
