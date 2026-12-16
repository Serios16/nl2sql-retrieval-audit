# Addendum to the plan: two details of the runner

Written 2026-12-16, after the plan (`docs/predictions/second_run.md`, commit 021f6cd) and
before any model is called for the second run. The plan is not edited. This file states two
things the runner, `generation/second_run.py`, does that the plan's section "The spending cap"
doesn't say. Both decide how much is counted against the cap. Neither changes a prediction, a
grading rule or the analysis.

## 1. The charge for a reply that reports no token counts

The plan says: "A call that reports no token counts is charged as the dearest call seen so far
in its setup." The runner does that, and also covers the cases the sentence leaves open:

- **No dearest call in its setup yet.** The reply is charged as the dearest call seen so far in
  any setup.
- **No call with token counts anywhere yet.** The reply is charged as a prompt of one token per
  three characters of the prompt sent, plus 1,000 output tokens, at the prices in
  `reports/costs.py`. That overstates a typical reply: in the first edition's saved logs of
  this model, the mean answer is between 67 and 131 output tokens, log by log.
- **A transport failure with no token counts** (the error classes that are retried: transport,
  rate limit, unavailable) is charged nothing. No answer came back.
- A Repair call counts in the setup it repairs (C0 or C4).

When the runner starts, including after a stop, it charges every record already saved in
`runs/second_run/` by the same rules, reading the files in name order. Two differences follow
from what a saved record holds:

- a saved record of a transport failure with no token counts is charged as a reply without
  token counts, though it cost nothing when it happened;
- the prompt sent isn't saved, so in the last case above a saved record is charged as 1,000
  output tokens alone.

Both cases need a reply without token counts. None of the 19 saved logs of the first edition
holds one.

## 2. The cap counts retried attempts

The cap is checked before every attempt, not only before every question. The spend it is
compared with counts every reply received, including the attempts that were retried:

- a retried attempt that reports token counts is charged at those counts, though only the
  last attempt of a question is saved;
- so, within one start of the runner, the spend can only be higher than the sum over the
  saved records, and the cap can only stop the run earlier than such a sum would;
- if the cap is reached between two attempts at one question, nothing is saved for that
  question;
- one reply can take the spend past the cap. No request is made after that, so the overshoot
  is at most one reply.

What is not counted: after a stop and a new start, the runner rebuilds the spend from the
saved records only (section 1), so attempts that were retried before the stop are no longer
counted. The cap can then be passed by the cost of those attempts. A transport failure usually
reports no token counts, and then costs nothing either way.

The result report (`reports/second_run_result.py`) gives the runner's count over the saved
records, and the dollars at the listed prices for each setup and each Repair pass.
