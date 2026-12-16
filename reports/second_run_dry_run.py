"""
reports/second_run_dry_run.py — the second run's new setups, before any model call.

The plan is docs/predictions/second_run.md. This script reads the three retrieval results it
describes (retrieval/manifests/C7.json, C8.json and C9.json, each built once by
`python3 retrieval/freeze_manifest.py C7` and so on) and reports, for each:

  * questions with every needed table, of the 49 answerable ones, and needed tables retrieved;
  * the median tokens of the context, by the retriever's own count;
  * the predicted passes and pass rate under the plan's rule: 97/190 of the attempts on the
    questions with every needed table, none on the others;
  * the estimated cost of its five runs.

It also estimates the cost of the whole second run, the two controls and Repair included, and
compares the counts with the ones the plan states.

No model is called and no retrieval code is run: the manifests and the saved first-edition
logs are read, and the database is opened read-only to count the saved first answers that
failed to execute (the calls Repair would make). The cost estimate uses the token counts the provider reported in the saved
runs: a control costs what its saved run cost; a new setup's prompt is its context tokens
scaled by the ratio the saved Rerank run shows between reported prompt tokens and context
tokens, and its answers are taken to be as long as Rerank's.

    python3 reports/second_run_dry_run.py     writes reports/second_run_dry_run.md and .json

Exit 1, nothing written: a retrieval result is missing or is not the one the plan describes.
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import duckdb                                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from generation import repair, second_run                                  # noqa: E402
from grading import grader                                                 # noqa: E402
from reports import costs                                                  # noqa: E402
from retrieval import freeze_manifest                                      # noqa: E402

OUT_MD = os.path.join(HERE, "second_run_dry_run.md")
OUT_JSON = os.path.join(HERE, "second_run_dry_run.json")
SAVED = os.path.join(ROOT, "runs", "generation")

NEW = [("C7", "Rerank at 13,000"), ("C8", "Lexical search alone"), ("C9", "Dense search alone")]
# The finding the plan's rule comes from: Rerank passed 97 of 190 attempts on its 38
# questions with every needed table.
RULE_PASSES, RULE_ATTEMPTS = 97, 190
# Questions with every needed table, as the plan states them before this script existed.
PLAN_COUNTS = {"C7": 42, "C8": 31, "C9": 34}
RUNS = second_run.RUNS
ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]


# ---------------------------------------------------------------- pure helpers (tested)

def predicted(complete_questions, runs=RUNS, n_questions=len(ANSWERABLE)):
    """The plan's rule: (predicted passes, attempts on complete questions, predicted rate over
    all attempts)."""
    attempts = complete_questions * runs
    passes = RULE_PASSES / RULE_ATTEMPTS * attempts
    return passes, attempts, passes / (n_questions * runs)


def recall(entries, questions):
    """(questions with every needed table, needed tables retrieved, needed tables), from the
    chunks of each entry, not from its reference_complete field."""
    complete = got = need = 0
    for q in questions:
        ref = set(entries[q]["reference_tables"])
        tables = {c for c in entries[q]["chunks"] if not c.startswith("_")}
        complete += ref <= tables
        got += len(ref & tables)
        need += len(ref)
    return complete, got, need


def run_cost(prompt_tokens, completion_tokens, thinking_tokens=0, model=second_run.MODEL):
    return costs.cost(model, prompt_tokens, completion_tokens, thinking_tokens)


def saved_usage(log):
    """Token totals the provider reported for one saved five-run log, and its record count."""
    recs = orch.load_records(os.path.join(SAVED, log))
    return {"records": len(recs),
            "runs": len({r["run_index"] for r in recs}),
            "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in recs),
            "completion_tokens": sum(r.get("completion_tokens") or 0 for r in recs),
            "thinking_tokens": sum(r.get("thinking_tokens") or 0 for r in recs),
            "unreported": sum(1 for r in recs if not r.get("usage_reported"))}


def saved_failures(con, log):
    """First answers of one saved log that Repair would be called for: (over the 55
    questions, over the 49 answerable ones)."""
    recs = orch.load_records(os.path.join(SAVED, log))
    hit = [r["question_id"] for r in recs if repair.failure(con, r.get("raw_response")) is not None]
    return len(hit), sum(q in ANSWERABLE for q in hit)


# ---------------------------------------------------------------- the measurement

def compute():
    problems = [p for p in second_run.preflight() if p.split(":")[0] in dict(NEW)]
    if problems:
        return None, problems
    saved = {s: saved_usage(log) for s, log in second_run.CONTROLS.items()}
    c4 = freeze_manifest.load("C4")
    c4_context = sum(c4["entries"][q]["gemini_est_total"] for q in orch.QUESTION_ORDER) * saved["C4"]["runs"]
    scale = saved["C4"]["prompt_tokens"] / c4_context
    answer = saved["C4"]["completion_tokens"] / saved["C4"]["records"]

    res = {"rule": {"passes": RULE_PASSES, "attempts": RULE_ATTEMPTS},
           "prompt_tokens_per_context_token": scale,
           "completion_tokens_per_answer": answer,
           "prices": {"model": second_run.MODEL, "quoted_on": costs.QUOTED_ON,
                      **{k: costs.PRICES[second_run.MODEL][k] for k in ("input", "output")}},
           "setups": {}, "cost": {}}
    for code, name in NEW:
        man = freeze_manifest.load(code)
        e = man["entries"]
        complete, got, need = recall(e, ANSWERABLE)
        flagged = sum(bool(e[q]["reference_complete"]) for q in ANSWERABLE)
        passes, attempts, rate = predicted(complete)
        context = sum(e[q]["gemini_est_total"] for q in orch.QUESTION_ORDER)
        cost_run = run_cost(context * scale, answer * len(orch.QUESTION_ORDER))
        res["setups"][code] = {
            "name": name, "budget": man["budget"], "ranker": man.get("ranker", "fused"),
            "reranked": man["reranked"],
            "complete": complete, "complete_by_field": flagged, "plan_count": PLAN_COUNTS[code],
            "tables_retrieved": got, "tables_needed": need,
            "median_tokens_49": statistics.median(e[q]["gemini_est_total"] for q in ANSWERABLE),
            "median_tokens_55": statistics.median(e[q]["gemini_est_total"] for q in orch.QUESTION_ORDER),
            "max_tokens": max(e[q]["gemini_est_total"] for q in orch.QUESTION_ORDER),
            "incomplete_questions": [q for q in ANSWERABLE if not e[q]["reference_complete"]],
            "predicted_passes": passes, "attempts_on_complete": attempts, "predicted_rate": rate,
            "cost_per_run": cost_run, "cost_five_runs": cost_run * RUNS,
        }
        res["cost"][code] = cost_run * RUNS
    for s in second_run.CONTROLS:
        u = saved[s]
        res["cost"][s] = run_cost(u["prompt_tokens"], u["completion_tokens"], u["thinking_tokens"])
    # Repair: one second call for each first answer that failed to execute, as many as in the
    # saved run; its prompt is the first prompt plus the first answer and the error.
    res["repair"] = {}
    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        for s, log in second_run.CONTROLS.items():
            failed, failed_answerable = saved_failures(con, log)
            u = saved[s]
            per_prompt = u["prompt_tokens"] / u["records"] + 2 * answer
            res["repair"][s] = {"calls": failed, "failed_of_245": failed_answerable,
                                "cost": failed * run_cost(per_prompt, answer)}
    finally:
        con.close()
    res["cost"]["Repair"] = sum(r["cost"] for r in res["repair"].values())
    res["cost_total"] = sum(res["cost"].values())
    res["cap_usd"] = second_run.CAP_USD
    res["first_calls"] = len(second_run.SETUPS) * RUNS * len(orch.QUESTION_ORDER)
    return res, []


def render(res):
    L = []
    w = L.append
    w("# The second run: dry run of the new setups")
    w("")
    w("Written by `reports/second_run_dry_run.py`, after the plan in "
      "`docs/predictions/second_run.md` was committed. No model was called. The figures come "
      "from the three retrieval results the plan describes, saved in `retrieval/manifests/`, "
      "and, for the costs, from the token counts of the saved first-edition runs.")
    w("")
    w("## The three new setups")
    w("")
    w("| Setup | Questions with every needed table | Needed tables retrieved | Median tokens | "
      "Predicted passes of 245 | Predicted pass rate | Estimated cost, 5 runs |")
    w("|---|---|---|---|---|---|---|")
    for code, s in res["setups"].items():
        w(f"| {code} {s['name']} | {s['complete']} of 49 | {s['tables_retrieved']} of "
          f"{s['tables_needed']} ({100 * s['tables_retrieved'] / s['tables_needed']:.1f}%) | "
          f"{s['median_tokens_49']:,} | {s['predicted_passes']:.1f} | "
          f"{100 * s['predicted_rate']:.1f}% | ${s['cost_five_runs']:.2f} |")
    w("")
    w(f"The prediction is the plan's rule: {res['rule']['passes']}/{res['rule']['attempts']} of "
      "the attempts on the questions with every needed table, and none on the others. Median "
      "tokens are over the 49 answerable questions, by the retriever's own count, prompt "
      "overhead included.")
    w("")
    same = all(s["complete"] == s["plan_count"] for s in res["setups"].values())
    if same:
        w("The three counts are the ones the plan states ("
          + ", ".join(f"{c} {s['plan_count']}" for c, s in res["setups"].items())
          + "), so its predicted pass rates stand as written.")
    else:
        w("**A count differs from the plan.** " + "; ".join(
            f"{c}: the plan says {s['plan_count']}, the retrieval result gives {s['complete']}"
            for c, s in res["setups"].items() if s["complete"] != s["plan_count"])
          + ". The prediction above uses the retrieval result, as the plan rules.")
    w("")
    w("Questions without every needed table:")
    w("")
    for code, s in res["setups"].items():
        w(f"- **{code}** ({len(s['incomplete_questions'])}): {', '.join(s['incomplete_questions'])}")
    w("")
    w("## Estimated cost of the paid run")
    w("")
    p = res["prices"]
    w(f"At ${p['input']:.2f} per million input tokens and ${p['output']:.2f} per million output "
      f"tokens for `{p['model']}` (list prices as recorded in `reports/costs.py`, quoted "
      f"{p['quoted_on']}).")
    w("")
    w("| Part | Estimated cost |")
    w("|---|---|")
    names = {"C0": "C0 Full schema, rerun", "C4": "C4 Rerank at 6,500, rerun", "Repair": "Repair on C0 and C4"}
    names.update({c: f"{c} {n}" for c, n in NEW})
    for part in ("C0", "C4", "C7", "C8", "C9", "Repair"):
        w(f"| {names[part]} | ${res['cost'][part]:.2f} |")
    w(f"| **Total** | **${res['cost_total']:.2f}** |")
    w("")
    w(f"The spending cap in the plan is ${res['cap_usd']:.2f}. The run makes "
      f"{res['first_calls']:,} first calls, and about "
      f"{sum(r['calls'] for r in res['repair'].values())} Repair calls if as many first answers "
      "fail to execute as in the saved runs: "
      + " and ".join(f"{r['calls']} for {s} ({r['failed_of_245']} of them among the 245 answers "
                     f"to answerable questions)" for s, r in res["repair"].items()) + ".")
    w("")
    w("How the estimate is made:")
    w("- a control costs what its saved first-edition run cost, from the token counts the "
      "provider reported;")
    w(f"- a new setup's prompt is its context tokens times {res['prompt_tokens_per_context_token']:.3f}, "
      "the ratio of reported prompt tokens to context tokens in the saved Rerank run, and its "
      f"answers are taken to be as long as Rerank's ({res['completion_tokens_per_answer']:.0f} "
      "tokens on average);")
    w("- the saved runs report no thinking tokens for this model. If it bills them now, the "
      "run costs more, and the cap holds either way.")
    w("")
    return "\n".join(L)


def to_json(res):
    return json.dumps(res, indent=1, sort_keys=True) + "\n"


def main():
    res, problems = compute()
    if problems:
        for p in problems:
            print(f"PROBLEM: {p}")
        print("STOP: a retrieval result is missing or is not the plan's. Nothing written.")
        return 1
    for code, s in res["setups"].items():
        print(f"{code} {s['name']:22} complete {s['complete']} of 49 (plan {s['plan_count']})  "
              f"tables {s['tables_retrieved']} of {s['tables_needed']}  median tokens "
              f"{s['median_tokens_49']}  predicted {s['predicted_passes']:.1f} of 245 = "
              f"{100 * s['predicted_rate']:.1f}%  cost ${s['cost_five_runs']:.2f}")
    print("cost: " + "  ".join(f"{k} ${v:.2f}" for k, v in res["cost"].items())
          + f"  total ${res['cost_total']:.2f}  (cap ${res['cap_usd']:.2f})")
    with open(OUT_JSON, "w") as fh:
        fh.write(to_json(res))
    with open(OUT_MD, "w") as fh:
        fh.write(render(res) + "\n")
    print(f"wrote {os.path.relpath(OUT_MD, ROOT)} and {os.path.relpath(OUT_JSON, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
