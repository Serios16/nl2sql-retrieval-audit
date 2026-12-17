# The second run: when it ran, how many calls, what it cost

This folder holds every model answer of the second run, as `generation/second_run.py --run` wrote them. The plan is `docs/predictions/second_run.md` with its two addenda, and the result is `reports/second_run_result.md`.

## The run

| | |
|---|---|
| Start | 2026-12-16 23:14:08 UTC |
| End | 2026-12-16 23:29:54 UTC |
| Starts of the runner | 1. It was not stopped and not resumed, and it exited with status 0 |
| Model | `gemini-3.5-flash-lite` |
| Code | commit `cee473b`, the `git_sha` on every record |
| Requests | 1,412: 1,375 first answers and 37 Repair answers |
| Retried requests | 0 |
| Requests failed in transport | 0 |
| Replies without token counts | 0 |
| Spend, by the runner's count | $5.57 of a $10.00 cap ($5.5734) |

The two times were noted by hand when the runner was started and when it returned. The logs record no time of call and the runner doesn't read the clock (`docs/predictions/second_run_addendum_2.md`, section 6), so nothing in this repository can recompute them. Everything else in the table can be recounted from the files below.

The spend is the runner's own count at the list prices recorded in `reports/costs.py`. It is not an invoice.

## The files

| File | Records | What it holds |
|---|---|---|
| `C0.jsonl` | 275 | Full schema: 55 questions, 5 runs |
| `C4.jsonl` | 275 | Rerank at 6,500 tokens |
| `C7.jsonl` | 275 | Rerank at 13,000 tokens |
| `C8.jsonl` | 275 | Lexical search alone |
| `C9.jsonl` | 275 | Dense search alone |
| `C0_repair.jsonl` | 10 | The second answer to each full-schema answer whose SQL failed to execute |
| `C4_repair.jsonl` | 27 | The same for Rerank |

The files were committed as written, in commit `d65dea6`, and have not been edited. They are outputs of a third-party model: see [../NOTICE.md](../NOTICE.md).
