# The second run: dry run of the new setups

Written by `reports/second_run_dry_run.py`, after the plan in `docs/predictions/second_run.md` was committed. No model was called. The figures come from the three retrieval results the plan describes, saved in `retrieval/manifests/`, and, for the costs, from the token counts of the saved first-edition runs.

## The three new setups

| Setup | Questions with every needed table | Needed tables retrieved | Median tokens | Predicted passes of 245 | Predicted pass rate | Estimated cost, 5 runs |
|---|---|---|---|---|---|---|
| C7 Rerank at 13,000 | 42 of 49 | 70 of 79 (88.6%) | 12,726 | 107.2 | 43.8% | $1.09 |
| C8 Lexical search alone | 31 of 49 | 50 of 79 (63.3%) | 5,937 | 79.1 | 32.3% | $0.54 |
| C9 Dense search alone | 34 of 49 | 50 of 79 (63.3%) | 6,030 | 86.8 | 35.4% | $0.55 |

The prediction is the plan's rule: 97/190 of the attempts on the questions with every needed table, and none on the others. Median tokens are over the 49 answerable questions, by the retriever's own count, prompt overhead included.

The three counts are the ones the plan states (C7 42, C8 31, C9 34), so its predicted pass rates stand as written.

Questions without every needed table:

- **C7** (7): T04, T09, T11, T16, T40, R01, R03
- **C8** (18): T02, T03, T04, T05, T06, T09, T11, T16, T20, T25, T26, T31, T35, T40, R01, R03, B01, B02
- **C9** (15): T01, T02, T04, T05, T06, T08, T09, T11, T16, T20, T23, T25, T26, T40, R01

## Estimated cost of the paid run

At $0.30 per million input tokens and $2.50 per million output tokens for `gemini-3.5-flash-lite` (list prices as recorded in `reports/costs.py`, quoted 2026-08-05).

| Part | Estimated cost |
|---|---|
| C0 Full schema, rerun | $2.71 |
| C4 Rerank at 6,500, rerun | $0.55 |
| C7 Rerank at 13,000 | $1.09 |
| C8 Lexical search alone | $0.54 |
| C9 Dense search alone | $0.55 |
| Repair on C0 and C4 | $0.10 |
| **Total** | **$5.53** |

The spending cap in the plan is $10.00. The run makes 1,375 first calls, and about 35 Repair calls if as many first answers fail to execute as in the saved runs: 4 for C0 (4 of them among the 245 answers to answerable questions) and 31 for C4 (31 of them among the 245 answers to answerable questions).

How the estimate is made:
- a control costs what its saved first-edition run cost, from the token counts the provider reported;
- a new setup's prompt is its context tokens times 0.997, the ratio of reported prompt tokens to context tokens in the saved Rerank run, and its answers are taken to be as long as Rerank's (86 tokens on average);
- the saved runs report no thinking tokens for this model. If it bills them now, the run costs more, and the cap holds either way.

