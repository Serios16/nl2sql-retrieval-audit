"""
reports/second_run_result.py — the result of the second run, as docs/predictions/second_run.md
fixes it, under the original and the corrected grading.

The plan was committed before any call, and this script was written before any call too, so
that nothing in the analysis is chosen after the answers are seen. It reads the logs of
runs/second_run/ (C0, C4, C7, C8, C9 and the two Repair logs), grades every answer twice as
reports/corrected_grading.py does, and reports:

  * the runs used: only the runs complete for all five setups (generation/second_run.py,
    complete_runs); the records of a later, unfinished run are counted as unused;
  * drift: each control against its saved first-edition run, C0 with C0_raw_v3.jsonl and C4
    with C4_raw.jsonl, on the 49 answerable questions. A control has drifted when the
    fixed-question 95% interval of the difference excludes zero;
  * predicted against observed passes for C7, C8 and C9: the plan's rule, 97/190 of the
    attempts on the questions with every needed table; a failed prediction when the predicted
    passes lie outside the fixed-question 95% interval around the observed passes;
  * the completeness split of every retrieval setup: passes on the questions with every needed
    table and on the others, with the plan's two contradictions (a question without a needed
    table passing in 3 or more runs; on the complete questions, a difference from the same-day
    C0 whose fixed-question interval excludes zero);
  * the comparisons 1 to 5 of the plan, each with both interval methods of
    reports/paired_comparison.py (fixed_question_interval and clustered_ci, called as they
    are; its main() is not used: it needs a retrieval result for both sides, and the full
    schema has none);
  * Repair before and after, for C0 and C4: first answers that failed to execute, second
    answers that ran, second answers that passed, the pass counts before and after, and the
    plan's predictions (ceilings 4 and 31 of 245, and 9 for C4 on the complete questions);
  * whether the full schema is ahead of every retrieval setup, on the 49 and on the 27; decline
    counts; answerable questions refused; tokens and dollars per setup; the model versions the
    provider returned; whether each control's prompts are the saved run's.

VERDICTS ARE TAKEN UNDER THE ORIGINAL GRADING, as the plan rules for the predictions ("the
corrected figures are reported beside them and don't change a verdict"). The drift rule is a
verdict too and follows the same rule. Every figure is also given under the corrected grading.

Decided here because the plan does not say it, and stated in the report when it applies:
  * if fewer than 5 runs are complete, the drift comparison uses the same number of runs of the
    saved log (runs 1 to R), so both sides have R runs and fixed_question_interval applies as
    it is; the threshold of contradiction 1 stays at 3 passes, which the plan wrote for 5 runs;
  * a Repair record whose first answer is in an unused run is unused too.

From docs/predictions/second_run_addendum_2.md:
  * a record whose every attempt failed in transport is not an answer: it is left out of every
    count here (complete runs, grading, Repair), checked like any other record but for the
    pair seen twice, and the report gives the number per log;
  * the same-day rule for the original finding: replicated if C0 passes more than C4 on the
    49, with both intervals of the difference;
  * Repair with a failed first answer and no completed Repair call is labelled partial;
  * the plan's sentence on a run that crosses midnight UTC is withdrawn: the logs carry no time
    of call, and the start and end times are recorded by hand in runs/second_run/README.md.

    python3 reports/second_run_result.py               reads runs/second_run/, writes
                                                        reports/second_run_result.md and .json
    python3 reports/second_run_result.py --stand-in DIR
                                                        dry run: builds stand-in logs in DIR
                                                        (outside the repository, empty) from
                                                        first-edition logs, and writes the
                                                        report into DIR only

Exit 1, nothing written: a log is missing or malformed, a record is not the plan's (model,
fingerprint, setup), no run is complete, or a stand-in record is found by the real mode.
No model is called. The database is opened read-only.
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import duckdb                                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from generation import repair, second_run                                  # noqa: E402
from grading import grader                                                 # noqa: E402
from reports import corrected_grading as cg                                # noqa: E402
from reports import costs, held_out_split                                  # noqa: E402
from reports import paired_comparison as pc                                # noqa: E402
from retrieval import freeze_manifest                                      # noqa: E402

OUT_MD = os.path.join(HERE, "second_run_result.md")
OUT_JSON = os.path.join(HERE, "second_run_result.json")
SAVED = os.path.join(ROOT, "runs", "generation")

SETUPS = second_run.SETUPS                       # C0 C4 C7 C8 C9
CONTROLS = second_run.CONTROLS                   # control -> its saved first-edition log
REPAIR_ON = second_run.REPAIR_ON                 # C0 C4
NEW = ["C7", "C8", "C9"]
RETRIEVAL = ["C4", "C7", "C8", "C9"]
NAMES = {"C0": "Full schema, rerun", "C4": "Rerank at 6,500, rerun", "C7": "Rerank at 13,000",
         "C8": "Lexical search alone", "C9": "Dense search alone"}
RUNS = second_run.RUNS
GRADINGS = ("original", "corrected")
VERDICT_GRADING = "original"

# The plan's numbers, each checked against the plan's text by tests/second_run_result.py.
RULE_PASSES, RULE_ATTEMPTS = 97, 190             # the finding: Rerank on its 38 complete questions
PLAN_COUNTS = {"C7": 42, "C8": 31, "C9": 34}     # questions with every needed table, as planned
MAJORITY = 3                                     # contradiction 1: 3 or more of its 5 runs
REPAIR_CEILING = {"C0": 4, "C4": 31}             # failed first answers of 245 in the saved runs
REPAIR_SHARP = {"C4": 9}                         # of C4's 31, those on complete questions

ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
DECLINES = [q for q, s in gold_questions.SPEC.items() if s["category"] == "DECLINE"]

# The dry run: which first-edition log stands in for each new log, and which log supplies the
# "second answer" of a stand-in Repair record (the answer that log gave to the same question
# and run). The figures are meaningless as results; they exercise every path of the report.
STAND_INS = {"C0": "C0_raw_v2.jsonl", "C4": "C4R_raw.jsonl", "C7": "C6_raw.jsonl",
             "C8": "C1_raw.jsonl", "C9": "C5n_raw.jsonl"}
STAND_IN_SECOND = {"C0": "C0_raw_v3.jsonl", "C4": "C4_raw.jsonl"}


# ---------------------------------------------------------------- pure helpers (tested)

def pass_counts(outcomes, questions, runs, want="PASS"):
    """question -> how many of `runs` have the outcome `want`; a missing (question, run) is
    not a pass."""
    return {q: sum(outcomes.get((q, r)) == want for r in runs) for q in questions}


def excludes_zero(lo, hi):
    return lo > 0 or hi < 0


def intervals(x, y, n_runs):
    """The difference sum(x) - sum(y) over the same questions, with both intervals of
    reports/paired_comparison.py. With y all zeros it is the interval around sum(x)."""
    if set(x) != set(y):
        raise ValueError("the two sides cover different questions")
    qs = sorted(x)
    fq = pc.fixed_question_interval({q: x[q] for q in qs}, {q: y[q] for q in qs}, n_runs)
    lo, hi = pc.clustered_ci([x[q] - y[q] for q in qs])
    return {"n_questions": len(qs), "n_runs": n_runs,
            "x": sum(x.values()), "y": sum(y.values()), "difference": fq["total"],
            "fixed": {"lo": fq["lo"], "hi": fq["hi"], "half_width": fq["half_width"],
                      "degenerate_both": fq["degenerate_both"],
                      "excludes_zero": excludes_zero(fq["lo"], fq["hi"])},
            "clustered": {"lo": lo, "hi": hi, "excludes_zero": excludes_zero(lo, hi)}}


def predicted(n_complete, n_runs):
    """The plan's rule: 97/190 of the attempts on the questions with every needed table."""
    return RULE_PASSES / RULE_ATTEMPTS * n_complete * n_runs


def outside(value, lo, hi):
    return value < lo or value > hi


def majority_without_table(counts, incomplete, threshold=MAJORITY):
    """Contradiction 1: the questions without a needed table that pass in `threshold` or more
    runs."""
    return sorted(q for q in incomplete if counts[q] >= threshold)


def complete_questions(entries, questions=ANSWERABLE):
    """The questions whose needed tables are all among the chunks of the retrieval result.
    Refuses a result whose reference_complete field says otherwise."""
    out, disagree = [], []
    for q in questions:
        ref = set(entries[q]["reference_tables"])
        tables = {c for c in entries[q]["chunks"] if not c.startswith("_")}
        if (ref <= tables) != bool(entries[q]["reference_complete"]):
            disagree.append(q)
        if ref <= tables:
            out.append(q)
    if disagree:
        raise ValueError(f"reference_complete disagrees with the chunks on {disagree}")
    return out


def record_problems(setup, records, stand_in, step=None, pairs=True):
    """What makes a record not the plan's: another setup, model or database; a run outside 1
    to 5; a question that isn't a gold question; a pair seen twice (unless `pairs` is False:
    transport failures, which may repeat); a stand-in record in the real mode, or a real one
    in a dry run."""
    out, seen = [], set()
    for i, r in enumerate(records):
        where = f"{setup}{'_repair' if step else ''} record {i + 1}"
        if r.get("config_id") != setup:
            out.append(f"{where}: config_id {r.get('config_id')!r}")
        if r.get("model_requested") != second_run.MODEL:
            out.append(f"{where}: model {r.get('model_requested')!r}")
        if r.get("build_fingerprint") != second_run.REFERENCE_FINGERPRINT:
            out.append(f"{where}: database {r.get('build_fingerprint')!r}")
        if r.get("question_id") not in gold_questions.SPEC:
            out.append(f"{where}: question {r.get('question_id')!r}")
        if r.get("run_index") not in range(1, RUNS + 1):
            out.append(f"{where}: run {r.get('run_index')!r}")
        if step and r.get("step") != step:
            out.append(f"{where}: step {r.get('step')!r}")
        order = r.get("question_order_hash")
        if order != second_run.ORDER_HASH and not (stand_in and order is None):
            out.append(f"{where}: question order hash {order!r}")
        if bool(r.get("stand_in_from")) != stand_in:
            out.append(f"{where}: " + ("a stand-in record" if not stand_in
                                       else "not a stand-in record, in a dry run"))
        key = (r.get("question_id"), r.get("run_index"))
        if pairs and key in seen:
            out.append(f"{where}: the pair {key} again")
        seen.add(key)
    return out


def executes(con, text):
    """A second answer ran: it holds SQL, isn't a decline, passes the gates and the database
    runs it without error. The same tests as repair.failure, read the other way."""
    if not (text or "").strip() or orch._DECLINE.search(text) or not grader.extract_sql(text):
        return False
    return repair.failure(con, text) is None


# ---------------------------------------------------------------- the measurement

def usage(records):
    out = {"records": len(records),
           "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in records),
           "completion_tokens": sum(r.get("completion_tokens") or 0 for r in records),
           "thinking_tokens": sum(r.get("thinking_tokens") or 0 for r in records),
           "without_usage": sum(1 for r in records if not r.get("usage_reported"))}
    out["usd_reported"] = second_run.priced(second_run.MODEL, out["prompt_tokens"],
                                            out["completion_tokens"], out["thinking_tokens"])
    return out


def split(records):
    """(answers, transport failures) of one log."""
    return (second_run.answers(records),
            [r for r in records if second_run.is_transport_failure(r)])


def load(rundir, stand_in):
    """The answers of one second run's logs, the transport failures per log, and the problems
    that stop the report."""
    problems, first, rep, transport = [], {}, {}, {}
    for s in SETUPS:
        path = second_run.first_log(rundir, s)
        if not os.path.exists(path):
            problems.append(f"{os.path.relpath(path, ROOT)}: no log")
        first[s], transport[s] = split(orch.load_records(path))
        problems += record_problems(s, first[s], stand_in)
        problems += record_problems(s, transport[s], stand_in, pairs=False)
    for s in REPAIR_ON:
        rep[s], transport[f"{s}_repair"] = split(orch.load_records(second_run.repair_log(rundir, s)))
        problems += record_problems(s, rep[s], stand_in, step="repair")
        problems += record_problems(s, transport[f"{s}_repair"], stand_in, step="repair", pairs=False)
    extra = sorted(set(n for n in os.listdir(rundir) if n.endswith(".jsonl")) - {
        f"{s}.jsonl" for s in SETUPS} - {f"{s}_repair.jsonl" for s in REPAIR_ON}) \
        if os.path.isdir(rundir) else []
    if extra:
        problems.append(f"logs the plan doesn't name: {extra}")
    return first, rep, transport, problems


def compute(rundir=second_run.RUNDIR, stand_in=False, verbose=True):
    """Grade the second run's logs and return (result tree, problems). Problems mean no
    result."""
    say = print if verbose else (lambda *a, **k: None)
    if not os.path.isdir(rundir):
        return None, [f"{rundir}: no such folder"]
    first, rep, transport, problems = load(rundir, stand_in)
    fingerprint, anchor = orch.build_fingerprint()
    if fingerprint != second_run.REFERENCE_FINGERPRINT:
        problems.append(f"the built database is {fingerprint}, not the reference build")
    if problems:
        return None, problems
    R = second_run.complete_runs(rundir)
    if R == 0:
        return None, ["no run is complete for all five setups"]
    runs = list(range(1, R + 1))
    used = {s: [r for r in first[s] if r["run_index"] <= R] for s in SETUPS}
    unused = {s: len(first[s]) - len(used[s]) for s in SETUPS}
    rep_used = {s: [r for r in rep[s] if r["run_index"] <= R] for s in REPAIR_ON}
    unused.update({f"{s}_repair": len(rep[s]) - len(rep_used[s]) for s in REPAIR_ON})
    saved = {s: [r for r in orch.load_records(os.path.join(SAVED, log)) if r["run_index"] <= R]
             for s, log in CONTROLS.items()}
    for s, recs in saved.items():
        if {(r["question_id"], r["run_index"]) for r in recs} != {
                (q, i) for q in orch.QUESTION_ORDER for i in runs}:
            return None, [f"the saved {CONTROLS[s]} lacks a record of runs 1 to {R}"]
    held_out = held_out_split.load_list()["held_out"]

    manifests = {s: freeze_manifest.load(s) for s in RETRIEVAL}
    complete = {"C0": list(ANSWERABLE)}
    complete.update({s: complete_questions(manifests[s]["entries"]) for s in RETRIEVAL})
    incomplete = {s: [q for q in ANSWERABLE if q not in complete[s]] for s in complete}

    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        ref_o = grader.build_reference_cache(con, 2)
        ref_c = cg.corrected_cache(con, ref_o)
        graded = {s: cg.grade_log(con, used[s], ref_o, ref_c) for s in SETUPS}
        graded_saved = {s: cg.grade_log(con, saved[s], ref_o, ref_c) for s in CONTROLS}
        say("graded: " + ", ".join(f"{s} {len(used[s])}" for s in SETUPS)
            + "; saved: " + ", ".join(f"{CONTROLS[s]} {len(saved[s])}" for s in CONTROLS))
        repair_raw = {}
        for s in REPAIR_ON:
            failed = {}
            for r in used[s]:
                err = repair.failure(con, r.get("raw_response"))
                if err is not None:
                    failed[(r["question_id"], r["run_index"])] = err
            have = {(r["question_id"], r["run_index"]): r for r in rep_used[s]}
            stray = sorted(set(have) - set(failed))
            if stray:
                return None, [f"{s}: Repair records for answers that ran or weren't sent: "
                              f"{stray[:5]}"]
            firsts = {(r["question_id"], r["run_index"]): r.get("raw_response") for r in used[s]}
            other = sorted(k for k, r in have.items() if r.get("first_raw_response") != firsts[k])
            if other:
                return None, [f"{s}: Repair records whose first answer is not the logged one: "
                              f"{other[:5]}"]
            after = repair.apply(used[s], rep_used[s])
            saved_failed = [r for r in saved[s] if r["question_id"] in ANSWERABLE
                            and repair.failure(con, r.get("raw_response")) is not None]
            repair_raw[s] = {
                "failed": failed, "have": have, "graded_after": cg.grade_log(con, after, ref_o, ref_c),
                "ran": {k for k, r in have.items() if executes(con, r.get("raw_response"))},
                "saved_failed_answerable": len(saved_failed)}
    finally:
        con.close()

    def per_grading(which):
        o = {s: graded[s][which] for s in SETUPS}
        counts = {s: pass_counts(o[s], ANSWERABLE, runs) for s in SETUPS}
        g = {"setups": {}, "drift": {}, "comparisons": [], "predictions": {}, "repair": {},
             "ahead": {}}
        for s in SETUPS:
            c = counts[s]
            g["setups"][s] = {
                "pass_49": sum(c.values()), "attempts_49": len(ANSWERABLE) * R,
                "pass_27": sum(c[q] for q in held_out), "attempts_27": len(held_out) * R,
                "complete": len(complete[s]),
                "pass_complete": sum(c[q] for q in complete[s]),
                "attempts_complete": len(complete[s]) * R,
                "pass_incomplete": sum(c[q] for q in incomplete[s]),
                "attempts_incomplete": len(incomplete[s]) * R,
                "incomplete_by_question": {q: c[q] for q in incomplete[s]},
                "majority_without_table": majority_without_table(c, incomplete[s]),
                "decline_correct": sum(pass_counts(o[s], DECLINES, runs, "DECLINE_CORRECT").values()),
                "decline_attempts": len(DECLINES) * R,
                "decline_by_question": pass_counts(o[s], DECLINES, runs, "DECLINE_CORRECT"),
                "answerable_refused": sum(pass_counts(o[s], ANSWERABLE, runs,
                                                      "DECLINE_INCORRECT").values()),
                "refused_questions": sorted(q for q, n in pass_counts(
                    o[s], ANSWERABLE, runs, "DECLINE_INCORRECT").items() if n),
            }
        # 1. drift
        for s in CONTROLS:
            y = pass_counts(graded_saved[s][which], ANSWERABLE, runs)
            d = intervals(counts[s], y, R)
            d["saved_log"] = CONTROLS[s]
            d["drifted"] = d["fixed"]["excludes_zero"]
            g["drift"][s] = d
        # 2-4. same-day comparisons
        pairs = [("C4", "C0", "49")] + [(s, "C4", "49") for s in NEW] \
            + [(s, "C0", "49") for s in NEW] + [(s, "C0", "complete") for s in NEW]
        for a, b, pop in pairs:
            qs = ANSWERABLE if pop == "49" else complete[a]
            d = intervals({q: counts[a][q] for q in qs}, {q: counts[b][q] for q in qs}, R)
            d.update({"a": a, "b": b, "population": pop})
            g["comparisons"].append(d)
        # 5. predicted against observed
        for s in NEW:
            pred = predicted(len(complete[s]), R)
            around = intervals(counts[s], {q: 0 for q in ANSWERABLE}, R)
            two = next(c for c in g["comparisons"] if c["a"] == s and c["population"] == "complete")
            g["predictions"][s] = {
                "complete": len(complete[s]), "plan_count": PLAN_COUNTS[s],
                "predicted": pred, "predicted_with_plan_count": predicted(PLAN_COUNTS[s], R),
                "observed": around["x"], "fixed": around["fixed"], "clustered": around["clustered"],
                "failed": outside(pred, around["fixed"]["lo"], around["fixed"]["hi"]),
                "outside_clustered": outside(pred, around["clustered"]["lo"], around["clustered"]["hi"]),
                "contradiction_1": g["setups"][s]["majority_without_table"],
                "contradiction_2": two["fixed"]["excludes_zero"],
            }
        # 6. Repair
        for s in REPAIR_ON:
            x = repair_raw[s]
            after_o = x["graded_after"][which]
            after = pass_counts(after_o, ANSWERABLE, runs)
            before = counts[s]
            failed_ans = [k for k in x["failed"] if k[0] in ANSWERABLE]
            gain = sum(after.values()) - sum(before.values())
            inc_after = majority_without_table(after, incomplete[s])
            failed_complete = sum(1 for k in failed_ans if k[0] in complete[s])
            g["repair"][s] = {
                "before": sum(before.values()), "after": sum(after.values()),
                "attempts": len(ANSWERABLE) * R, "gain": gain,
                "failed_first_answers": len(x["failed"]),
                "failed_first_answers_49": len(failed_ans),
                "failed_first_answers_49_complete": failed_complete,
                "saved_failed_49": x["saved_failed_answerable"],
                "repair_records": len(x["have"]),
                "missing_repair_records": sorted(set(x["failed"]) - set(x["have"])),
                "partial": bool(set(x["failed"]) - set(x["have"])),
                "second_answers_ran": len(x["ran"]),
                "repaired_passed": sum(1 for k in x["have"] if after_o.get(k) == "PASS"),
                "repaired_passed_49": sum(1 for k in x["have"]
                                          if k[0] in ANSWERABLE and after_o.get(k) == "PASS"),
                "decline_correct_after": sum(pass_counts(after_o, DECLINES, runs,
                                                         "DECLINE_CORRECT").values()),
                "ceiling": REPAIR_CEILING[s], "ceiling_failed": gain > REPAIR_CEILING[s],
                "sharp": REPAIR_SHARP.get(s),
                "sharp_failed": (gain > REPAIR_SHARP[s]) if s in REPAIR_SHARP else None,
                "arithmetic_ceiling": len(failed_ans),
                "majority_without_table_after": inc_after,
            }
        # the original finding on the same day (second addendum, section 3)
        c0, c4 = g["setups"]["C0"]["pass_49"], g["setups"]["C4"]["pass_49"]
        two = next(c for c in g["comparisons"] if (c["a"], c["b"]) == ("C4", "C0"))
        g["same_day"] = {"C0": c0, "C4": c4, "attempts": len(ANSWERABLE) * R,
                         "replicated": c0 > c4, "comparison": "C4 - C0",
                         "fixed": two["fixed"], "clustered": two["clustered"]}
        # also reported: the full schema against every retrieval setup
        for label, key in (("49", "pass_49"), ("27", "pass_27")):
            ahead, lead, closest = cg.is_ahead(g["setups"]["C0"][key],
                                               {s: g["setups"][s][key] for s in RETRIEVAL})
            g["ahead"][label] = {"ahead": ahead, "lead": lead, "closest": closest}
        return g

    model_versions = {s: dict(collections.Counter(r.get("model_version_returned")
                                                  for r in used[s] + rep_used.get(s, [])))
                      for s in SETUPS}
    prompts_differ = {}
    for s, log in CONTROLS.items():
        hashes = second_run.saved_prompt_hashes(log)
        prompts_differ[s] = sum(1 for r in used[s] if hashes.get(r["question_id"]) != r["prompt_hash"])
    res = {
        "dry_run": stand_in,
        "stand_ins": ({"first": STAND_INS, "repair_second_answers": STAND_IN_SECOND}
                      if stand_in else None),
        "database": {"content_fingerprint": fingerprint, "anchor_date": anchor},
        "model": second_run.MODEL,
        "complete_runs": R, "runs_planned": RUNS, "unused_records": unused,
        "records_without_order_hash": sum(1 for s in SETUPS for r in first[s]
                                          if r.get("question_order_hash") is None),
        "call_times_recorded": False,
        "transport_failures": {k: len(v) for k, v in transport.items()},
        "verdict_grading": VERDICT_GRADING,
        "complete_questions": {s: complete[s] for s in RETRIEVAL},
        "usage": {s: usage(used[s]) for s in SETUPS},
        "usage_repair": {s: usage(rep_used[s]) for s in REPAIR_ON},
        "spent_by_the_runners_count": second_run.Ledger(rundir).total,
        "cap_usd": second_run.CAP_USD,
        "model_versions": model_versions,
        "control_prompts_differing_from_saved": prompts_differ,
        "grading": {w: per_grading(w) for w in GRADINGS},
    }
    return res, []


# ---------------------------------------------------------------- the report

def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def frac(a, b):
    return f"{a}/{b} ({pct(a, b)})"


def iv(d, key, difference=True):
    """An interval as text. For a difference it is signed and says when it excludes zero; for
    the interval around an observed count it is neither."""
    x = d[key]
    if not difference:
        return f"[{x['lo']:.1f}, {x['hi']:.1f}]"
    return f"[{x['lo']:+.1f}, {x['hi']:+.1f}]" + (" excludes 0" if x["excludes_zero"] else "")


def render(res):
    L = []
    w = L.append
    R = res["complete_runs"]
    G = res["grading"]
    V = G[VERDICT_GRADING]
    w("# The second run: result")
    w("")
    if res["dry_run"]:
        si = res["stand_ins"]
        w("**DRY RUN ON STAND-IN LOGS. No figure below is a result of the second run.** Each "
          "new log is a first-edition log relabelled: "
          + ", ".join(f"{s} ← `{log}`" for s, log in si["first"].items())
          + ". Each Repair record's second answer is the answer the same question and run got "
          "in another first-edition log: "
          + ", ".join(f"{s} ← `{log}`" for s, log in si["repair_second_answers"].items())
          + ". No model was called.")
        w("")
    w("Written by `reports/second_run_result.py` from the logs of `runs/second_run/`, as "
      "`docs/predictions/second_run.md` fixes the analysis. Every answer is graded twice, "
      "against the database with fingerprint "
      f"`{res['database']['content_fingerprint']}` (anchor {res['database']['anchor_date']}): "
      "**original** (the grader as published) and **corrected** (the corrected reference "
      "queries of T17, T26 and T40, and the decline rule \"stated cause\" for D01, D02 and "
      "D06). Verdicts are taken under the original grading; the corrected figures are beside "
      "them and change no verdict.")
    w("")
    w("Passes are out of attempts (questions × runs) on the 49 answerable questions unless a "
      "line says otherwise. Each difference has two 95% intervals: **fixed-question** (run-to-"
      "run noise on these questions; the default, and too narrow) and **clustered** (the "
      "questions as a sample). No correction is made for the number of comparisons: there are "
      "about a dozen, and one of them excluding zero by chance is likely.")
    w("")
    # ---- drift first, if any
    drifted = [s for s, d in V["drift"].items() if d["drifted"]]
    w("## Drift")
    w("")
    if drifted:
        w(f"**{' and '.join(drifted)} drifted.** The fixed-question interval of the difference "
          "from the saved run excludes zero. No saved first-edition run is used as a baseline "
          "for a new setup, and the predictions below, still judged as written, were made from "
          "a first edition that this rerun did not reproduce (the plan's words: \"the model no "
          "longer reproduces\"). The run can't tell a change in the model from a request setting "
          "or from the day: docs/predictions/second_run_addendum_2.md, section 2.")
    else:
        w("Neither control drifted: for each, the fixed-question interval of the difference "
          "from its saved run includes zero. A change smaller than about ±12 passes (C0) or "
          "±10 (C4) could not have been seen.")
    w("")
    w("| Control | Grading | Rerun | Saved | Difference | Fixed-question | Clustered | Drifted |")
    w("|---|---|---|---|---|---|---|---|")
    for s in CONTROLS:
        for which in GRADINGS:
            d = G[which]["drift"][s]
            att = d["n_questions"] * R
            w(f"| {s} vs `{d['saved_log']}` | {which} | {frac(d['x'], att)} | {frac(d['y'], att)} "
              f"| {d['difference']:+d} | {iv(d, 'fixed')} | {iv(d, 'clustered')} | "
              f"{'yes' if d['drifted'] else 'no'}{'' if which == VERDICT_GRADING else ' (not a verdict)'} |")
    w("")
    w("Model versions the provider returned: " + "; ".join(
        f"{s}: " + ", ".join(f"`{v}` {n}" for v, n in sorted(mv.items(), key=lambda t: str(t[0])))
        for s, mv in res["model_versions"].items()) + ".")
    w("")
    w("Prompts of the controls that differ from the saved run's prompt for the same question: "
      + ", ".join(f"{s} {n} of {res['usage'][s]['records']}"
                  for s, n in res["control_prompts_differing_from_saved"].items()) + ".")
    w("")
    # ---- runs used
    w("## Runs used")
    w("")
    unused = {k: v for k, v in res["unused_records"].items() if v}
    w(f"{R} of {res['runs_planned']} runs are complete for all five setups and are analysed."
      + (" Records of a later, unfinished run, not used: "
         + ", ".join(f"{k} {v}" for k, v in unused.items()) + "." if unused else
         " No record is unused."))
    if R < res["runs_planned"]:
        w("")
        w(f"Fewer than {res['runs_planned']} runs: the drift comparison uses runs 1 to {R} of "
          f"each saved log, and the threshold of contradiction 1 stays at {MAJORITY} passes, "
          "which the plan wrote for five runs.")
    w("")
    tf = {k: v for k, v in res["transport_failures"].items() if v}
    w("Records whose every attempt failed in transport, left out of every count "
      "(`docs/predictions/second_run_addendum_2.md`, section 1): "
      + (", ".join(f"{k} {v}" for k, v in tf.items()) if tf else "none") + ".")
    w("")
    w("The logs record no time of call. The start and end times of the run, the number of "
      "calls and the spend are in `runs/second_run/README.md` "
      "(`docs/predictions/second_run_addendum_2.md`, section 6).")
    w("")
    # ---- predictions
    w("## Predictions for C7, C8 and C9")
    w("")
    w(f"The rule: predicted passes = {RULE_PASSES}/{RULE_ATTEMPTS} of the attempts on the "
      "questions with every needed table, none on the others. A prediction has failed when the "
      "predicted passes lie outside the fixed-question 95% interval around the observed passes.")
    w("")
    w("| Setup | Questions with every needed table | Predicted | Observed (original) | "
      "Fixed-question | Clustered | Prediction | Observed (corrected) |")
    w("|---|---|---|---|---|---|---|---|")
    for s in NEW:
        p, pc_ = V["predictions"][s], G["corrected"]["predictions"][s]
        count = f"{p['complete']} of 49" + ("" if p["complete"] == p["plan_count"]
                                            else f" (plan: {p['plan_count']})")
        w(f"| {s} {NAMES[s]} | {count} | {p['predicted']:.1f} | {p['observed']} of {49 * R} | "
          f"{iv(p, 'fixed', False)} | {iv(p, 'clustered', False)} | "
          f"{'**failed prediction**' if p['failed'] else 'inside'} | {pc_['observed']} of {49 * R} |")
    w("")
    for s in NEW:
        p = V["predictions"][s]
        if p["complete"] != p["plan_count"]:
            w(f"- {s}: the plan's count was {p['plan_count']}; with it the prediction is "
              f"{p['predicted_with_plan_count']:.1f}.")
    w("")
    w("**What would contradict the finding**, setup by setup:")
    w("")
    for s in NEW:
        p = V["predictions"][s]
        one = p["contradiction_1"]
        st = V["setups"][s]
        two = next(c for c in V["comparisons"] if c["a"] == s and c["population"] == "complete")
        byq = st["incomplete_by_question"]
        hits = ", ".join(f"{q} ({byq[q]} of {R})" for q in one)
        w(f"- **{s}.** 1, a question without a needed table passing in {MAJORITY} or more runs: "
          + (f"**yes**, {hits}" if one else "no")
          + f" ({frac(st['pass_incomplete'], st['attempts_incomplete'])} on its "
          f"{len(st['incomplete_by_question'])} questions without every needed table). "
          f"2, on its {st['complete']} complete questions, {s} − C0 = {two['difference']:+d}, "
          f"fixed-question {iv(two, 'fixed')}: " + ("**yes**" if p["contradiction_2"] else "no")
          + ".")
    w("")
    # ---- completeness split
    w("## The completeness split")
    w("")
    w("Passes on the questions with every needed table, and on the others, per setup. C0 has "
      "every table for all 49.")
    w("")
    w("| Setup | Grading | Complete questions | Passes on them | Passes on the others |")
    w("|---|---|---|---|---|")
    for s in SETUPS:
        for which in GRADINGS:
            st = G[which]["setups"][s]
            w(f"| {s} {NAMES[s]} | {which} | {st['complete']} | "
              f"{frac(st['pass_complete'], st['attempts_complete'])} | "
              f"{frac(st['pass_incomplete'], st['attempts_incomplete']) if st['attempts_incomplete'] else '—'} |")
    w("")
    # ---- comparisons
    w("## Comparisons")
    w("")
    w("Differences in passes, same day, with both intervals.")
    w("")
    for which in GRADINGS:
        sd = G[which]["same_day"]
        w(f"- **The original finding, same day ({which} grading"
          + ("" if which == VERDICT_GRADING else ", not a verdict") + "):** C0 "
          f"{frac(sd['C0'], sd['attempts'])}, C4 {frac(sd['C4'], sd['attempts'])}: "
          + ("**replicated**" if sd["replicated"] else "**not replicated**")
          + (f" by {sd['C0'] - sd['C4']} answer{'' if sd['C0'] - sd['C4'] == 1 else 's'} of "
             f"{sd['attempts']}" if sd["replicated"] else "")
          + f" (the full schema passes {'more' if sd['replicated'] else 'no more'} than Rerank; "
          f"C4 − C0 fixed-question {iv(sd, 'fixed')}, clustered {iv(sd, 'clustered')}).")
    w("")
    w("| Comparison | Population | Grading | Difference | Fixed-question | Clustered |")
    w("|---|---|---|---|---|---|")
    for i, c in enumerate(V["comparisons"]):
        for which in GRADINGS:
            d = G[which]["comparisons"][i]
            pop = "the 49" if d["population"] == "49" else f"{d['a']}'s {d['n_questions']} complete"
            w(f"| {d['a']} − {d['b']} | {pop} | {which} | {d['difference']:+d} | "
              f"{iv(d, 'fixed')} | {iv(d, 'clustered')} |")
    w("")
    # ---- Repair
    w("## Repair")
    w("")
    w("No interval: before and after share the same first answers.")
    w("")
    for s in REPAIR_ON:
        r = V["repair"][s]
        if r["partial"]:
            w(f"**{s}: partial.** {len(r['missing_repair_records'])} failed first answers have no "
              "completed Repair call; Repair is reported for the completed pairs only, and the "
              "others keep their first answer (`docs/predictions/second_run_addendum_2.md`, "
              "section 4).")
            w("")
    w("| Control | Grading | Before | After | Gain | First answers that failed (of 55 × runs; "
      "of the 49 × runs) | Repair records | Second answers that ran | Repaired and passed |")
    w("|---|---|---|---|---|---|---|---|---|")
    for s in REPAIR_ON:
        for which in GRADINGS:
            r = G[which]["repair"][s]
            w(f"| {s} | {which} | {frac(r['before'], r['attempts'])} | "
              f"{frac(r['after'], r['attempts'])} | {r['gain']:+d} | {r['failed_first_answers']}; "
              f"{r['failed_first_answers_49']} | {r['repair_records']} | {r['second_answers_ran']} | "
              f"{r['repaired_passed']} ({r['repaired_passed_49']} answerable) |")
    w("")
    for s in REPAIR_ON:
        r = V["repair"][s]
        line = (f"- **{s}.** Prediction: gain at most {r['ceiling']}; gain {r['gain']:+d}: "
                + ("**failed prediction**" if r["ceiling_failed"] else "holds") + ".")
        if r["sharp"] is not None:
            line += (f" The sharper one, at most {r['sharp']}: "
                     + ("**failed prediction**" if r["sharp_failed"] else "holds")
                     + f" (of this run's {r['failed_first_answers_49']} failed answers to "
                     f"answerable questions, {r['failed_first_answers_49_complete']} are on "
                     "questions with every needed table).")
        line += (f" A question without a needed table passing after Repair in {MAJORITY} or more "
                 "runs: " + (f"**yes**, {', '.join(r['majority_without_table_after'])}"
                             if r["majority_without_table_after"] else "no") + ".")
        line += (f" The gain can't exceed this run's own {r['arithmetic_ceiling']} failed "
                 f"answers to answerable questions; the saved run had {r['saved_failed_49']}.")
        if r["missing_repair_records"]:
            line += (f" **{len(r['missing_repair_records'])} failed first answers have no Repair "
                     f"record** (first: {r['missing_repair_records'][:3]}); they count as not "
                     "repaired.")
        w(line)
    w("")
    # ---- also reported
    w("## Also reported")
    w("")
    w("| Setup | Grading | 49 questions | 27 unchanged questions | Correct declines | "
      "Answerable questions refused |")
    w("|---|---|---|---|---|---|")
    for s in SETUPS:
        for which in GRADINGS:
            st = G[which]["setups"][s]
            w(f"| {s} {NAMES[s]} | {which} | {frac(st['pass_49'], st['attempts_49'])} | "
              f"{frac(st['pass_27'], st['attempts_27'])} | "
              f"{frac(st['decline_correct'], st['decline_attempts'])} | {st['answerable_refused']} |")
    w("")
    for label, name in (("49", "the 49"), ("27", "the 27 questions whose wording never changed")):
        for which in GRADINGS:
            a = G[which]["ahead"][label]
            w(f"- On {name}, {which} grading: the full schema is "
              + ("ahead of every retrieval setup" if a["ahead"] else "**not** ahead of every retrieval setup")
              + f" (lead {a['lead']:+d} over {', '.join(a['closest'])}).")
    w("")
    w("| Part | Records | Prompt tokens | Output tokens | Thinking tokens | Replies without "
      "token counts | Dollars at the listed prices |")
    w("|---|---|---|---|---|---|---|")
    parts = [(s, res["usage"][s]) for s in SETUPS] + [(f"{s} Repair", res["usage_repair"][s])
                                                      for s in REPAIR_ON]
    for name, u in parts:
        w(f"| {name} | {u['records']} | {u['prompt_tokens']:,} | {u['completion_tokens']:,} | "
          f"{u['thinking_tokens']:,} | {u['without_usage']} | ${u['usd_reported']:.2f} |")
    w("")
    w(f"The runner's own count over every saved record, as it would resume: "
      f"${res['spent_by_the_runners_count']:.2f} of the ${res['cap_usd']:.2f} cap. It is the "
      "column's sum plus a charge for each reply without token counts "
      "(`docs/predictions/second_run_addendum.md`) and for each saved transport failure, which "
      "the column leaves out; it leaves out retried attempts, which are not saved.")
    w("")
    return "\n".join(L)


def to_json(res):
    def key(k):
        return "|".join(map(str, k)) if isinstance(k, tuple) else k

    def clean(x):
        if isinstance(x, dict):
            return {key(k): clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        return x
    return json.dumps(clean(res), indent=1, sort_keys=True) + "\n"


# ---------------------------------------------------------------- the dry run's stand-ins

def build_stand_ins(outdir):
    """Write stand-in logs for the five setups and the two Repair passes into `outdir`, which
    must be outside the repository and empty. Returns the folder."""
    outdir = os.path.realpath(outdir)
    if outdir == ROOT or outdir.startswith(ROOT + os.sep):
        raise SystemExit(f"{outdir}: inside the repository; a stand-in log must never be there")
    if os.path.isdir(outdir) and os.listdir(outdir):
        raise SystemExit(f"{outdir}: not empty")
    os.makedirs(outdir, exist_ok=True)
    first = {}
    for s, log in STAND_INS.items():
        recs = [dict(r, config_id=s, stand_in_from=log)
                for r in orch.load_records(os.path.join(SAVED, log))]
        first[s] = recs
        with open(second_run.first_log(outdir, s), "w") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in recs)
    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        for s, log in STAND_IN_SECOND.items():
            other = {(r["question_id"], r["run_index"]): r
                     for r in orch.load_records(os.path.join(SAVED, log))}
            with open(second_run.repair_log(outdir, s), "w") as fh:
                for rec in first[s]:
                    err = repair.failure(con, rec.get("raw_response"))
                    if err is None:
                        continue
                    o = other[(rec["question_id"], rec["run_index"])]
                    fh.write(json.dumps({
                        "config_id": s, "question_id": rec["question_id"],
                        "run_index": rec["run_index"], "step": "repair",
                        "first_prompt_hash": rec["prompt_hash"],
                        "first_raw_response": rec["raw_response"], "first_error": err,
                        "build_fingerprint": rec["build_fingerprint"],
                        "question_order_hash": rec.get("question_order_hash"),
                        "model_requested": rec["model_requested"],
                        "model_version_returned": o.get("model_version_returned"),
                        "raw_response": o.get("raw_response"),
                        "prompt_tokens": o.get("prompt_tokens"),
                        "completion_tokens": o.get("completion_tokens"),
                        "thinking_tokens": o.get("thinking_tokens"),
                        "usage_reported": o.get("usage_reported"),
                        "stand_in_from": log}) + "\n")
    finally:
        con.close()
    return outdir


def summary_lines(res):
    """The printed lines of a run: the verdicts and the headline counts."""
    R = res["complete_runs"]
    out = [f"{'DRY RUN on stand-in logs; ' if res['dry_run'] else ''}complete runs {R}; "
           f"unused records {sum(res['unused_records'].values())}"]
    for which in GRADINGS:
        g = res["grading"][which]
        out.append(f"[{which}] " + "  ".join(f"{s} {g['setups'][s]['pass_49']}/{49 * R}" for s in SETUPS))
        for s, d in g["drift"].items():
            out.append(f"[{which}] drift {s}: {d['x']} vs {d['y']} ({d['saved_log']}), "
                       f"{d['difference']:+d}, fixed [{d['fixed']['lo']:+.1f}, {d['fixed']['hi']:+.1f}], "
                       f"clustered [{d['clustered']['lo']:+.1f}, {d['clustered']['hi']:+.1f}] -> "
                       f"{'DRIFTED' if d['drifted'] else 'no drift'}")
        for s, p in g["predictions"].items():
            out.append(f"[{which}] {s}: complete {p['complete']} (plan {p['plan_count']}), "
                       f"predicted {p['predicted']:.1f}, observed {p['observed']}, fixed "
                       f"[{p['fixed']['lo']:.1f}, {p['fixed']['hi']:.1f}] -> "
                       f"{'FAILED PREDICTION' if p['failed'] else 'inside'}; contradiction 1 "
                       f"{p['contradiction_1'] or 'no'}; contradiction 2 "
                       f"{'YES' if p['contradiction_2'] else 'no'}")
        for c in g["comparisons"]:
            out.append(f"[{which}] {c['a']} - {c['b']} on {c['population']} ({c['n_questions']} q): "
                       f"{c['difference']:+d}, fixed [{c['fixed']['lo']:+.1f}, {c['fixed']['hi']:+.1f}], "
                       f"clustered [{c['clustered']['lo']:+.1f}, {c['clustered']['hi']:+.1f}]")
        for s, r in g["repair"].items():
            out.append(f"[{which}] repair {s}: {r['before']} -> {r['after']} ({r['gain']:+d}); "
                       f"failed {r['failed_first_answers']} ({r['failed_first_answers_49']} answerable, "
                       f"saved {r['saved_failed_49']}); records {r['repair_records']}; ran "
                       f"{r['second_answers_ran']}; passed {r['repaired_passed']}; ceiling "
                       f"{r['ceiling']} {'FAILED' if r['ceiling_failed'] else 'holds'}"
                       + (f"; sharp {r['sharp']} {'FAILED' if r['sharp_failed'] else 'holds'}"
                          if r["sharp"] is not None else "")
                       + ("; PARTIAL" if r["partial"] else ""))
        sd = g["same_day"]
        out.append(f"[{which}] same day: C0 {sd['C0']} vs C4 {sd['C4']} of {sd['attempts']} -> "
                   f"{'replicated' if sd['replicated'] else 'NOT replicated'}")
        for label, a in g["ahead"].items():
            out.append(f"[{which}] full schema ahead on the {label}: {a['ahead']} "
                       f"(lead {a['lead']:+d} over {', '.join(a['closest'])})")
    tf = {k: v for k, v in res["transport_failures"].items() if v}
    out.append(f"transport failures left out: {tf or 'none'}")
    out.append(f"spent by the runner's count ${res['spent_by_the_runners_count']:.4f} of "
               f"${res['cap_usd']:.2f}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="The second run's result "
                                             "(docs/predictions/second_run.md).")
    ap.add_argument("--stand-in", metavar="DIR",
                    help="dry run: build stand-in logs from first-edition logs in DIR (outside "
                         "the repository, empty) and write the report there only")
    args = ap.parse_args(argv)
    if args.stand_in:
        rundir = build_stand_ins(args.stand_in)
        out_md = os.path.join(rundir, "second_run_result.md")
        out_json = os.path.join(rundir, "second_run_result.json")
    else:
        rundir, out_md, out_json = second_run.RUNDIR, OUT_MD, OUT_JSON
    res, problems = compute(rundir, stand_in=bool(args.stand_in))
    if problems:
        for p in problems[:40]:
            print(f"PROBLEM: {p}")
        if len(problems) > 40:
            print(f"... and {len(problems) - 40} more")
        print("STOP: nothing written.")
        return 1
    for line in summary_lines(res):
        print(line)
    with open(out_json, "w") as fh:
        fh.write(to_json(res))
    with open(out_md, "w") as fh:
        fh.write(render(res) + "\n")
    print(f"wrote {out_md} and {out_json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
