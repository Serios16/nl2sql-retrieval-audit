"""
tests/second_run_result.py — checks for reports/second_run_result.py, the second run's result
report.

NO MODEL IS CALLED. The report is run on stand-in logs: first-edition logs relabelled as the
second run's, written to a temporary folder outside the repository. Each check says what input
makes it fail, and most plant that input. The expected values are read first, from the plan
(docs/predictions/second_run.md), from reports/corrected_grading.json and from the committed
report, before the code under test is imported.

The test passes with runs/second_run/ empty or holding the second run's logs. It never writes
there or in reports/: the real mode is run as its own process with its log folder and its two
output paths pointed at a temporary folder.

Needs the database built at the reference anchor (opened read-only). About five minutes: the
report grades seven logs twice, once for the stand-ins, once for a copy of the committed logs
and once per planted folder that gets as far as grading.

Run: python3 tests/second_run_result.py
"""
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

# ---- expected values, read before anything under test is imported --------------------------

with open(os.path.join(ROOT, "docs", "predictions", "second_run.md")) as _fh:
    PLAN = _fh.read()
PLAN_RULE = tuple(int(x) for x in re.search(r"passed (\d+) of (\d+) attempts, 51\.1%", PLAN).groups())
PLAN_TABLE = {m[0]: (int(m[1]), float(m[2])) for m in re.findall(
    r"^\| (C[789]) [^|]+\| (\d+) of 49 \| \d+ \| ([\d.]+) \| [\d.]+% \|$", PLAN, re.M)}
PLAN_CEILING = {m[0]: int(m[1]) for m in re.findall(r"^\| (C[04]) [^|]+\| (\d+) \(\d+ database", PLAN, re.M)}
PLAN_SHARP = int(re.search(r"Repair\s+gains at most the other (\d+)", PLAN).group(1))
PLAN_MAJORITY = int(re.search(r"passes in (\d+) or\s+more\s+of\s+its\s+5\s+runs", PLAN).group(1))
with open(os.path.join(ROOT, "reports", "corrected_grading.json")) as _fh:
    GRADED = {row["log"]: row for row in json.load(_fh)["logs"]}
SAVED_LOGS = sorted(os.listdir(os.path.join(ROOT, "runs", "generation")))
OUTPUTS = [os.path.join(ROOT, "reports", f"second_run_result.{x}") for x in ("md", "json")]
REAL_LOGS_DIR = os.path.join(ROOT, "runs", "second_run")


def _sha(path):
    with open(path, "rb") as _f:
        return hashlib.sha256(_f.read()).hexdigest()


def _tracked_state():
    """Content and time of last write of everything this test must leave alone: the committed
    report's two files and every file of runs/second_run/. A missing file is recorded as
    missing. The time of last write is there so that a file rewritten with the same bytes
    still counts as touched."""
    paths = list(OUTPUTS)
    if os.path.isdir(REAL_LOGS_DIR):
        paths += [os.path.join(REAL_LOGS_DIR, n) for n in sorted(os.listdir(REAL_LOGS_DIR))]
    return {os.path.relpath(p, ROOT): ((_sha(p), os.stat(p).st_mtime_ns) if os.path.isfile(p) else None)
            for p in paths}


STATE_BEFORE = _tracked_state()
COMMITTED = {}
for _p in OUTPUTS:
    if os.path.isfile(_p):
        with open(_p) as _fh:
            COMMITTED[os.path.basename(_p)] = _fh.read()


def own_fixed(x, y, n):
    """The fixed-question interval, written again here from its definition."""
    v = sum(x[q] * (n - x[q]) / (n - 1) + y[q] * (n - y[q]) / (n - 1) for q in x)
    t = sum(x[q] - y[q] for q in x)
    return t - 1.96 * math.sqrt(v), t + 1.96 * math.sqrt(v)


def own_clustered(x, y):
    d = [x[q] - y[q] for q in x]
    h = 1.96 * statistics.stdev(d) * math.sqrt(len(d))
    return sum(d) - h, sum(d) + h


import duckdb                                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from generation import second_run                                          # noqa: E402
from grading import grader                                                 # noqa: E402
from reports import corrected_grading as cg                                # noqa: E402
from reports import costs                                                  # noqa: E402
from reports import second_run_result as res_mod                           # noqa: E402

FAILURES = []
ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{': ' + str(detail) if detail else ''}")


def raised(fn, *a, **k):
    try:
        fn(*a, **k)
    except (Exception, SystemExit) as e:                  # noqa: BLE001  (the kind is checked)
        return type(e).__name__, str(e)
    return None, None


def good_record(**over):
    r = {"config_id": "C8", "model_requested": second_run.MODEL, "question_id": "T04",
         "build_fingerprint": second_run.REFERENCE_FINGERPRINT, "run_index": 1,
         "question_order_hash": second_run.ORDER_HASH}
    r.update(over)
    return r


REAL_MODE = """
import sys
sys.path.insert(0, sys.argv[1])
from reports import second_run_result as m
m.second_run.RUNDIR = sys.argv[2]
m.OUT_MD, m.OUT_JSON = sys.argv[3], sys.argv[4]
sys.exit(m.main([]))
"""


def real_mode(rundir, outdir):
    """The report's real mode, as its own process, reading `rundir` in place of
    runs/second_run/ and writing its two files into `outdir` in place of reports/. Returns
    (exit status, stdout, the two output paths)."""
    outs = [os.path.join(outdir, os.path.basename(p)) for p in OUTPUTS]
    rc = subprocess.run([sys.executable, "-c", REAL_MODE, ROOT, rundir] + outs,
                        cwd=ROOT, capture_output=True, text=True)
    return rc.returncode, rc.stdout, outs


def rewrite(path, fn):
    """Rewrite a JSONL log through fn(records) -> records."""
    recs = orch.load_records(path)
    with open(path, "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in fn(recs))


def counts_of(log, which):
    """Per-question passes of a saved log, by the corrected-grading code (not the report's)."""
    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        ref_o = grader.build_reference_cache(con, 2)
        g = cg.grade_log(con, orch.load_records(os.path.join(ROOT, "runs", "generation", log)),
                         ref_o, cg.corrected_cache(con, ref_o))
    finally:
        con.close()
    return g, {q: sum(g[which].get((q, r)) == "PASS" for r in range(1, 6)) for q in ANSWERABLE}


def main():
    print("second run result checks (no model is called)")
    porcelain_before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                      capture_output=True, text=True).stdout

    # 1. The report's constants are the plan's. Fails if either is edited alone.
    check("the rule is the plan's 97 of 190", (res_mod.RULE_PASSES, res_mod.RULE_ATTEMPTS) == PLAN_RULE
          == (97, 190), PLAN_RULE)
    check("the planned counts are the plan's table",
          res_mod.PLAN_COUNTS == {s: v[0] for s, v in PLAN_TABLE.items()} and len(PLAN_TABLE) == 3)
    check("the Repair ceilings are the plan's 4 and 31, and the sharper one its 9",
          res_mod.REPAIR_CEILING == PLAN_CEILING == {"C0": 4, "C4": 31}
          and res_mod.REPAIR_SHARP == {"C4": PLAN_SHARP} and PLAN_SHARP == 9)
    check("the threshold of contradiction 1 is the plan's 3", res_mod.MAJORITY == PLAN_MAJORITY == 3)
    check("the report reads the plan's controls and setups",
          res_mod.CONTROLS == {"C0": "C0_raw_v3.jsonl", "C4": "C4_raw.jsonl"}
          and res_mod.SETUPS == ["C0", "C4", "C7", "C8", "C9"] and res_mod.VERDICT_GRADING == "original")

    # The prices the runner charges were read again before the paid run. Fails if the latest
    # reading for the model is not after the quote, or gives a rate PRICES doesn't hold.
    def latest_agrees(entries, model=second_run.MODEL):
        mine = sorted((e for e in entries if e["model"] == model), key=lambda e: e["read_on"])
        return bool(mine) and mine[-1]["read_on"] > costs.QUOTED_ON and (
            mine[-1]["input"], mine[-1]["output"]) == (costs.PRICES[model]["input"],
                                                       costs.PRICES[model]["output"])
    check("prices: the latest reading is dated after the quote and gives the rates charged",
          latest_agrees(costs.REREAD), costs.REREAD)
    check("prices, planted: a later reading with another rate is caught",
          not latest_agrees(costs.REREAD + [dict(costs.REREAD[-1], read_on="2026-12-17", input=0.35)]))
    check("prices, planted: no reading at all is caught", not latest_agrees([]))

    # 2. Pure helpers, each against a planted input.
    for s, (n, pred) in PLAN_TABLE.items():
        check(f"{s}: predicted passes are the plan's {pred}", round(res_mod.predicted(n, 5), 1) == pred,
              res_mod.predicted(n, 5))
    x = {"A": 5, "B": 2, "C": 0, "D": 3}
    y = {"A": 1, "B": 2, "C": 4, "D": 0}
    d = res_mod.intervals(x, y, 5)
    lo, hi = own_fixed(x, y, 5)
    clo, chi = own_clustered(x, y)
    check("intervals: fixed-question as defined",
          abs(d["fixed"]["lo"] - lo) < 1e-9 and abs(d["fixed"]["hi"] - hi) < 1e-9, (d["fixed"], lo, hi))
    check("intervals: clustered as defined",
          abs(d["clustered"]["lo"] - clo) < 1e-9 and abs(d["clustered"]["hi"] - chi) < 1e-9)
    check("intervals: refuses two different question sets",
          raised(res_mod.intervals, x, {"A": 1}, 5)[0] == "ValueError")
    check("excludes zero: a span over zero does not, either sign does, a bound at zero does not",
          [res_mod.excludes_zero(*p) for p in ((-1, 1), (0.1, 2), (-2, -0.1), (0, 3))]
          == [False, True, True, False])
    check("outside: below, inside, above", [res_mod.outside(v, 1, 2) for v in (0.9, 1.5, 2.1)]
          == [True, False, True])
    check("contradiction 1: 3 of 5 on an incomplete question fires, 2 does not, a complete one never",
          res_mod.majority_without_table({"A": 3, "B": 2, "C": 5}, ["A", "B"]) == ["A"])
    entry = {"reference_tables": ["sku", "invoice_line"], "chunks": ["_preamble", "sku"],
             "reference_complete": True}
    check("completeness: a reference_complete flag the chunks contradict is refused",
          raised(res_mod.complete_questions, {"T04": entry}, ["T04"])[0] == "ValueError")
    check("completeness: read from the chunks",
          res_mod.complete_questions({"T04": dict(entry, chunks=["sku", "invoice_line"])}, ["T04"]) == ["T04"])
    check("a record of the plan raises nothing", res_mod.record_problems("C8", [good_record()], False) == [])
    plants = {"another setup": good_record(config_id="C7"),
              "another model": good_record(model_requested="gemini-3.6-flash"),
              "another database": good_record(build_fingerprint="0" * 32),
              "run 6": good_record(run_index=6),
              "no order hash": good_record(question_order_hash=None),
              "a stand-in": good_record(stand_in_from="C1_raw.jsonl"),
              "unknown question": good_record(question_id="T99")}
    for name, rec in plants.items():
        got = res_mod.record_problems("C8", [rec], False)
        check(f"record plant, {name}: one problem", len(got) == 1, got)
    check("record plant, the same pair twice", len(res_mod.record_problems("C8", [good_record()] * 2, False)) == 1)
    check("record plant, a real record in a dry run",
          len(res_mod.record_problems("C8", [good_record()], True)) == 1)
    check("a Repair record must say step repair",
          len(res_mod.record_problems("C8", [good_record()], False, step="repair")) == 1)

    tmp = tempfile.mkdtemp(prefix="second_run_result_")
    try:
        # 3. The real mode, run as its own process on a scratch folder, never on the
        #    repository's runs/second_run/ or reports/.
        #    Without logs it stops and writes nothing. Fails if it writes a report from nothing.
        empty, out_empty = os.path.join(tmp, "no_logs"), os.path.join(tmp, "out_no_logs")
        os.makedirs(empty)
        os.makedirs(out_empty)
        code, stdout, outs = real_mode(empty, out_empty)
        check("real mode without logs exits 1 and writes nothing",
              code == 1 and "STOP" in stdout and not any(map(os.path.exists, outs)),
              (code, stdout.strip().splitlines()[-1:]))
        #    Planted: the same call on a folder that holds the plan's logs exits 0 and writes
        #    both files, so the refusal above comes from the missing logs and not from the
        #    scratch paths. Skipped, and said so, when the repository holds no log yet.
        real_logs = sorted(n for n in os.listdir(REAL_LOGS_DIR) if n.endswith(".jsonl")) \
            if os.path.isdir(REAL_LOGS_DIR) else []
        if real_logs:
            copy, out_copy = os.path.join(tmp, "logs_copy"), os.path.join(tmp, "out_copy")
            os.makedirs(copy)
            os.makedirs(out_copy)
            for n in real_logs:
                shutil.copy(os.path.join(REAL_LOGS_DIR, n), os.path.join(copy, n))
            code, stdout, outs = real_mode(copy, out_copy)
            check("planted, real mode on a copy of the committed logs: exits 0 and writes both files",
                  code == 0 and all(map(os.path.isfile, outs)), (code, stdout.strip().splitlines()[-1:]))
            #    The committed report is what the script writes from the committed logs. Fails
            #    if a log, the script or the report was changed without the others.
            fresh = {}
            for p in outs:
                if os.path.isfile(p):
                    with open(p) as fh:
                        fresh[os.path.basename(p)] = fh.read()
            check("the committed report and its JSON are what the script writes now",
                  len(COMMITTED) == 2 and fresh == COMMITTED,
                  [n for n in sorted(set(fresh) | set(COMMITTED)) if fresh.get(n) != COMMITTED.get(n)])
            #    Planted: with one passing answer of the copy replaced (T16, run 1 of C7, a
            #    setup with no Repair pass), the report is still written and differs from the
            #    committed one. Fails if the comparison above can't see a changed log.
            rewrite(os.path.join(copy, "C7.jsonl"),
                    lambda rs: [dict(r, raw_response="SELECT 1")
                                if (r["question_id"], r["run_index"]) == ("T16", 1) else r for r in rs])
            out_plant = os.path.join(tmp, "out_plant")
            os.makedirs(out_plant)
            code, stdout, outs = real_mode(copy, out_plant)
            changed = {}
            for p in outs:
                if os.path.isfile(p):
                    with open(p) as fh:
                        changed[os.path.basename(p)] = fh.read()
            check("planted, one answer of the copy changed: the fresh report is no longer the committed one",
                  code == 0 and len(changed) == 2 and all(changed[n] != COMMITTED.get(n) for n in changed),
                  (code, sorted(changed)))
        else:
            print("  [NOTE] runs/second_run/ holds no log: the real mode is checked on the empty folder only")

        # 4. Stand-ins are refused inside the repository and in a folder that isn't empty.
        check("stand-ins refused inside the repository, and nothing there is touched",
              raised(res_mod.build_stand_ins, os.path.join(ROOT, "runs", "second_run"))[0] == "SystemExit"
              and _tracked_state() == STATE_BEFORE)
        busy = os.path.join(tmp, "busy")
        os.makedirs(busy)
        open(os.path.join(busy, "x"), "w").close()
        check("stand-ins refused in a folder that isn't empty",
              raised(res_mod.build_stand_ins, busy)[0] == "SystemExit")

        # 5. The dry run itself.
        base = res_mod.build_stand_ins(os.path.join(tmp, "base"))
        res, problems = res_mod.compute(base, stand_in=True, verbose=False)
        check("the dry run computes", res is not None and not problems, problems[:3])
        if res is None:
            raise SystemExit(1)
        check("five complete runs, nothing unused",
              res["complete_runs"] == 5 and not any(res["unused_records"].values()))
        for which in ("original", "corrected"):
            g = res["grading"][which]
            got = {s: g["setups"][s]["pass_49"] for s in res_mod.SETUPS}
            want = {s: GRADED[log][which]["pass_49"] for s, log in res_mod.STAND_INS.items()}
            check(f"{which}: each setup's passes are its stand-in's in corrected_grading.json",
                  got == want, (got, want))
            got27 = {s: g["setups"][s]["pass_27"] for s in res_mod.SETUPS}
            want27 = {s: GRADED[log][which]["pass_27"] for s, log in res_mod.STAND_INS.items()}
            check(f"{which}: passes on the 27, the same", got27 == want27, (got27, want27))
            gotd = {s: g["setups"][s]["decline_correct"] for s in res_mod.SETUPS}
            wantd = {s: GRADED[log][which]["decline_correct"] for s, log in res_mod.STAND_INS.items()}
            check(f"{which}: correct declines, the same", gotd == wantd, (gotd, wantd))
            for s, log in res_mod.CONTROLS.items():
                dr = g["drift"][s]
                check(f"{which}: drift {s} is the stand-in's passes minus {log}'s",
                      (dr["x"], dr["y"]) == (GRADED[res_mod.STAND_INS[s]][which]["pass_49"],
                                             GRADED[log][which]["pass_49"]), (dr["x"], dr["y"]))
            for s, (n, pred) in PLAN_TABLE.items():
                p = g["predictions"][s]
                check(f"{which}: {s} prediction from {n} complete questions",
                      p["complete"] == n and round(p["predicted"], 1) == pred)
        # the drift interval, recomputed from per-question counts graded by other code
        _, x0 = counts_of(res_mod.STAND_INS["C4"], "original")
        _, y0 = counts_of("C4_raw.jsonl", "original")
        lo, hi = own_fixed(x0, y0, 5)
        dr = res["grading"]["original"]["drift"]["C4"]
        check("drift C4 interval, recomputed", abs(dr["fixed"]["lo"] - lo) < 1e-9
              and abs(dr["fixed"]["hi"] - hi) < 1e-9 and dr["drifted"] == res_mod.excludes_zero(lo, hi),
              (dr["fixed"], lo, hi))
        check("the stand-in C4 (C4R) drifts from C4 under the original grading; C0 (v2) does not",
              dr["drifted"] and not res["grading"]["original"]["drift"]["C0"]["drifted"])
        # Repair: after - before is the repaired answers whose stand-in second answer passed
        for s, second in res_mod.STAND_IN_SECOND.items():
            gsec, _ = counts_of(second, "original")
            reps = orch.load_records(second_run.repair_log(base, s))
            want_gain = sum(1 for r in reps if r["question_id"] in ANSWERABLE
                            and gsec["original"][(r["question_id"], r["run_index"])] == "PASS")
            rp = res["grading"]["original"]["repair"][s]
            check(f"Repair {s}: the gain is the repaired answers that pass, counted apart",
                  rp["gain"] == want_gain and rp["repair_records"] == len(reps)
                  and not rp["missing_repair_records"], (rp["gain"], want_gain))
        check("Repair: the saved runs' failed answers are the plan's 4 and 31",
              {s: res["grading"]["original"]["repair"][s]["saved_failed_49"] for s in ("C0", "C4")}
              == PLAN_CEILING)
        check("the runner's count is the sum of the parts when every reply has token counts",
              abs(res["spent_by_the_runners_count"]
                  - sum(u["usd_reported"] for u in list(res["usage"].values())
                        + list(res["usage_repair"].values()))) < 1e-9)
        md = res_mod.render(res)
        check("the dry run's report says so first", md.split("\n")[2].startswith("**DRY RUN ON STAND-IN"))
        check("the report names the drifted control first",
              md.index("**C4 drifted.**") < md.index("## Predictions"))
        rows = {s: next(ln for ln in md.splitlines() if ln.startswith(f"| {s} ") and "of 49" in ln)
                for s in res_mod.NEW}
        fails = {s: res["grading"]["original"]["predictions"][s]["failed"] for s in res_mod.NEW}
        check("a failed prediction is written as one, and only where it failed",
              all(("failed prediction" in rows[s]) == fails[s] for s in rows) and any(fails.values())
              and not all(fails.values()), fails)
        real = dict(res, dry_run=False, stand_ins=None)
        check("a real result carries no dry-run banner", "DRY RUN" not in res_mod.render(real))
        check("the JSON is written", json.loads(res_mod.to_json(res))["complete_runs"] == 5)

        # 6. The real mode refuses the stand-ins. Fails if it would report them as a result.
        _, prob = res_mod.compute(base, stand_in=False, verbose=False)
        check("the real mode refuses stand-in records", any("a stand-in record" in p for p in prob), prob[:1])

        # 7. Planted folders.
        def planted(name, fn):
            d = os.path.join(tmp, name)
            shutil.copytree(base, d)
            fn(d)
            try:
                return res_mod.compute(d, stand_in=True, verbose=False)
            except Exception as e:                        # noqa: BLE001  (a crash is a finding)
                return None, [f"raised {type(e).__name__}: {e}"]

        r4, p = planted("run5_short", lambda d: rewrite(second_run.first_log(d, "C8"), lambda rs: rs[:-1]))
        check("one answer missing from run 5 of C8: four runs analysed, 274 records unused",
              r4 is not None and r4["complete_runs"] == 4
              and sum(v for k, v in r4["unused_records"].items() if "repair" not in k) == 274
              and r4["grading"]["original"]["drift"]["C0"]["n_runs"] == 4,
              p or (r4["complete_runs"], r4["unused_records"]))
        if r4:
            check("with four runs the report says what it decided",
                  "uses runs 1 to 4 of each saved log" in res_mod.render(r4))
        rm, p = planted("repair_missing", lambda d: rewrite(second_run.repair_log(d, "C4"), lambda rs: rs[1:]))
        check("a failed first answer with no Repair record is reported",
              rm is not None and len(rm["grading"]["original"]["repair"]["C4"]["missing_repair_records"]) == 1,
              p)
        check("Repair with a missing record is labelled partial, and only for that control",
              rm is not None and rm["grading"]["original"]["repair"]["C4"]["partial"]
              and not rm["grading"]["original"]["repair"]["C0"]["partial"]
              and "**C4: partial.**" in res_mod.render(rm) and "**C0: partial.**" not in res_mod.render(rm)
              and not any(r["partial"] for r in res["grading"]["original"]["repair"].values())
              and "partial.**" not in md)

        # The second addendum, section 1: a record whose every attempt failed in transport is
        # not an answer. Fails if one is graded, makes a run complete, or stops the report as a
        # pair seen twice.
        def transport(rec):
            return dict(rec, error_class="ERROR_TRANSPORT", error_detail="503", raw_response=None,
                        prompt_tokens=None, completion_tokens=None, usage_reported=False, attempts=3)

        def failed_then_answered(d):
            recs = orch.load_records(second_run.first_log(d, "C8"))
            rewrite(second_run.first_log(d, "C8"), lambda rs: [transport(recs[0])] + rs)
        rt, p = planted("transport_then_answer", failed_then_answered)
        check("a transport failure before the answer of the same pair: counted apart, nothing else moves",
              rt is not None and rt["transport_failures"] == dict(res["transport_failures"], C8=1)
              and all(rt["grading"][w]["setups"][s]["pass_49"] == res["grading"][w]["setups"][s]["pass_49"]
                      for w in ("original", "corrected") for s in res_mod.SETUPS)
              and rt["complete_runs"] == 5 and "C8 1" in res_mod.render(rt), p or rt["transport_failures"])
        check("with no transport failure the report says none", "left out of every count" in md
              and not any(res["transport_failures"].values()))
        ro, p = planted("transport_only", lambda d: rewrite(second_run.first_log(d, "C8"),
                                                            lambda rs: rs[:-1] + [transport(rs[-1])]))
        check("a pair with only a transport failure has no answer: run 5 is not complete",
              ro is not None and ro["complete_runs"] == 4 and ro["transport_failures"]["C8"] == 1, p)
        rr, p = planted("repair_transport_only", lambda d: rewrite(
            second_run.repair_log(d, "C4"), lambda rs: [transport(rs[0])] + rs[1:]))
        check("a Repair call failed in transport is not a Repair answer: partial, and the gain doesn't count it",
              rr is not None and rr["grading"]["original"]["repair"]["C4"]["partial"]
              and rr["transport_failures"]["C4_repair"] == 1
              and rr["grading"]["original"]["repair"]["C4"]["repair_records"]
              == res["grading"]["original"]["repair"]["C4"]["repair_records"] - 1, p)

        # The second addendum, section 3: replicated when C0 passes more than C4 on the 49.
        for which in ("original", "corrected"):
            sd, st = res["grading"][which]["same_day"], res["grading"][which]["setups"]
            check(f"{which}: the same-day rule reads C0's and C4's passes on the 49",
                  (sd["C0"], sd["C4"], sd["replicated"]) == (st["C0"]["pass_49"], st["C4"]["pass_49"],
                                                             st["C0"]["pass_49"] > st["C4"]["pass_49"]))
        sd = res["grading"]["original"]["same_day"]
        check("the report writes the same-day verdict", ("**replicated**" if sd["replicated"]
                                                         else "**not replicated**") in md)

        def c4_is_c0(d):
            recs = [dict(r, config_id="C4") for r in orch.load_records(second_run.first_log(d, "C0"))]
            with open(second_run.first_log(d, "C4"), "w") as fh:
                fh.writelines(json.dumps(r) + "\n" for r in recs)
            os.remove(second_run.repair_log(d, "C4"))
        re_, p = planted("c4_is_c0", c4_is_c0)
        check("C4 passing as many as C0 is not replicated: the rule wants more",
              re_ is not None and re_["grading"]["original"]["same_day"]["C0"]
              == re_["grading"]["original"]["same_day"]["C4"]
              and not re_["grading"]["original"]["same_day"]["replicated"]
              and "**not replicated**" in res_mod.render(re_), p)

        def stray(d):
            ok = next(r for r in orch.load_records(second_run.first_log(d, "C0"))
                      if r["question_id"] == "T04" and r["run_index"] == 1)
            rec = dict(orch.load_records(second_run.repair_log(d, "C0"))[0],
                       question_id="T04", run_index=1, first_raw_response=ok["raw_response"])
            with open(second_run.repair_log(d, "C0"), "a") as fh:
                fh.write(json.dumps(rec) + "\n")
        _, p = planted("repair_stray", stray)
        check("a Repair record for an answer that ran stops the report",
              any("Repair records for answers that ran" in x for x in p), p[:1])
        _, p = planted("repair_other_first", lambda d: rewrite(
            second_run.repair_log(d, "C0"),
            lambda rs: [dict(rs[0], first_raw_response="SELECT 1")] + rs[1:]))
        check("a Repair record of another first answer stops the report",
              any("not the logged one" in x for x in p), p[:1])
        _, p = planted("model", lambda d: rewrite(
            second_run.first_log(d, "C9"), lambda rs: [dict(rs[0], model_requested="x")] + rs[1:]))
        check("a record of another model stops the report", any("model 'x'" in x for x in p), p[:1])
        _, p = planted("extra_log", lambda d: open(os.path.join(d, "C5.jsonl"), "w").close())
        check("a log the plan doesn't name stops the report", any("doesn't name" in x for x in p), p[:1])
        _, p = planted("no_c7", lambda d: os.remove(second_run.first_log(d, "C7")))
        check("a missing log stops the report", any("C7.jsonl: no log" in x for x in p), p[:1])

        def same_c4(d):
            recs = [dict(r, config_id="C4", stand_in_from="C4_raw.jsonl")
                    for r in orch.load_records(os.path.join(ROOT, "runs", "generation", "C4_raw.jsonl"))]
            with open(second_run.first_log(d, "C4"), "w") as fh:
                fh.writelines(json.dumps(r) + "\n" for r in recs)
            os.remove(second_run.repair_log(d, "C4"))
        rs, p = planted("c4_is_saved", same_c4)
        dd = rs and rs["grading"]["original"]["drift"]["C4"]
        check("C4 rerun equal to its saved run: difference 0, no drift",
              rs is not None and dd["difference"] == 0 and not dd["drifted"], p or dd)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 8. Nothing was written where the first edition's files live, or anywhere tracked. The
    #    committed report and every file of runs/second_run/ have the bytes and the time of
    #    last write they had before the first import: fails if this test, or the report it
    #    runs, rewrites one of them, even with the same content.
    check("the committed report and runs/second_run/ are untouched",
          _tracked_state() == STATE_BEFORE and bool(STATE_BEFORE),
          [k for k in sorted(set(STATE_BEFORE) | set(_tracked_state()))
           if STATE_BEFORE.get(k) != _tracked_state().get(k)])
    check("runs/generation/ holds the same 19 files",
          sorted(os.listdir(os.path.join(ROOT, "runs", "generation"))) == SAVED_LOGS and len(SAVED_LOGS) == 19)
    check("git status is as it was",
          subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                         text=True).stdout == porcelain_before)

    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
