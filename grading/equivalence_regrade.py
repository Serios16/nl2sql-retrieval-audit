"""
eval/audit/regrade.py — re-grade every committed record under rule E1.

Produces TWO columns per record and never edits the first:

  strict        the published verdict, reproduced from the run file by the same harness
  adjudicated   the verdict after rule E1 admits an entity-identifier substitution

Rule E1 lives in eval/audit/equivalence.py and was committed BEFORE this script ran, with the
per-config distribution of the affected records deliberately uncomputed. See
docs/equivalence_rules.md for the derivation, the reach prediction and both branches.

TWO ASSERTIONS, both of which void the run rather than produce a result:

  [SUPERSET]  every record that passes strictly must pass under adjudication. E1 admits
              equivalences and removes none, so a strict PASS that stops passing means the
              implementation does something the rule does not say.
  [REACH]     no question other than T21 may change outcome. The reach prediction was
              pre-registered; a question moving outside it means the trigger is wider than
              its derivation and the run is void.

Run: python3 eval/audit/regrade.py
"""
import collections
import glob
import json
import os
import re
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions as gold_spec                        # noqa: E402
from grading import grader as harness                          # noqa: E402
from generation import orchestrator as orch  # noqa: E402
from grading import equivalence as eq      # noqa: E402

RUNS = os.path.join(ROOT, "runs", "generation")
DB = os.path.join(ROOT, "warehouse", "wine.duckdb")
PREDICTED_REACH = {"T21"}
PASSING = {"PASS"}

# ---------------------------------------------------------------------------------------
# ROUTE DIAGNOSTIC — reported, NOT enforced.
#
# E1 delegates route-correctness to the shape gate, and the shape gate is blind to date
# arithmetic: it checks which tables and columns a candidate names, never what its temporal
# predicate evaluates to. So a candidate that reads the RIGHT columns at the WRONG INSTANT
# passes shape, and E1 then admits it on the identifier renaming.
#
# This diagnostic measures how often that happens. It changes no verdict. Amending E1 is a
# rule change and rule changes are not made from inside a run that has seen its own outcome.
# ---------------------------------------------------------------------------------------
DATE_EXPR = re.compile(
    r"date_trunc\s*\(\s*'(\w+)'\s*,\s*CURRENT_DATE\s*\)(\s*[+-]\s*INTERVAL\s*'?\d+\s*\w+'?)?",
    re.I)


def reference_instants(con, qid):
    """The set of CURRENT_DATE-derived instants the REFERENCE query asks about."""
    out = set()
    for m in DATE_EXPR.finditer(harness.load_reference_sql(qid)):
        try:
            out.add(str(harness.run_sql(con, f"SELECT {m.group(0)}")[0][0][0]))
        except Exception:
            pass
    return out


def candidate_instants(con, sql):
    out = set()
    for m in DATE_EXPR.finditer(sql):
        try:
            out.add(str(harness.run_sql(con, f"SELECT {m.group(0)}")[0][0][0]))
        except Exception:
            pass
    return out


def load():
    out = {}
    for path in sorted(glob.glob(os.path.join(RUNS, "*.jsonl"))):
        name = os.path.basename(path)[:-len(".jsonl")]
        out[name] = [json.loads(line) for line in open(path) if line.strip()]
    return out


def adjudicate(con, qid, record, strict, ref_cache):
    """The adjudicated outcome for one record. Returns strict unchanged unless E1 applies.

    E1 acts only on the result comparison. The shape gate is re-run afterwards exactly as the
    harness runs it, so a candidate whose result E1 admits still lands on PASS_WRONG_SHAPE if
    its route was rejected.
    """
    if strict != "FAIL_WRONG_RESULT":
        return strict
    if not eq.triggers(gold_spec.PROSE[qid]["q"]):
        return strict
    cand = orch.to_candidate(record)
    # to_candidate hands the RAW response text over in "sql" on purpose — harness.extract_sql
    # owns extraction, so duplicating it there would create a second rule that could drift.
    # Executing that field directly is therefore wrong: a response whose SQL is still inside a
    # ```sql fence fails to run and is silently not adjudicated. The fenced path skipped
    # SEVEN movers, not one: fixing it took the count from 24 to 31 and C5-b from 4/5 to 5/5.
    # It was also first misreported as a defect in to_candidate, which is correct as written.
    sql = harness.extract_sql(cand["sql"] or "")
    if not sql:
        return strict
    rows, err, _ = harness.run_sql(con, sql)
    if err is not None:
        return strict
    if not eq.equivalent(con, gold_spec.PROSE[qid]["q"],
                         ref_cache[qid], harness.normalize(rows)):
        return strict
    shape_ok, _ = harness.check_shape(sql, gold_spec.SPEC[qid])
    return "PASS" if shape_ok else "PASS_WRONG_SHAPE"


def main():
    con = duckdb.connect(DB, read_only=True)
    ref_cache = harness.build_reference_cache(con, 2)
    logs = load()
    total = sum(len(v) for v in logs.values())
    print(f"re-grading {total} records across {len(logs)} committed run files\n")

    moved = []          # (log, run_index, qid, strict, adjudicated)
    violations = []
    per_config = collections.defaultdict(lambda: collections.Counter())

    for name, records in logs.items():
        for ri in sorted({r["run_index"] for r in records}):
            graded = {g["question_id"]: g
                      for g in orch.grade_run(records, ri, "audit", persist=False,
                                              partial=True)["results"]}
            for rec in (r for r in records if r["run_index"] == ri):
                qid = rec["question_id"]
                strict = graded[qid]["outcome"]
                adj = adjudicate(con, qid, rec, strict, ref_cache)
                per_config[name][(strict in PASSING, adj in PASSING)] += 1
                if adj != strict:
                    cand_sql = harness.extract_sql(orch.to_candidate(rec)["sql"] or "") or ""
                    ci = candidate_instants(con, cand_sql)
                    ri_ = reference_instants(con, qid)
                    route_ok = bool(ci) and ci == ri_
                    moved.append((name, ri, qid, strict, adj, route_ok,
                                  sorted(ci), sorted(ri_)))
                    if qid not in PREDICTED_REACH:
                        violations.append(f"[REACH] {name} run{ri} {qid}: {strict} -> {adj}")
                if strict in PASSING and adj not in PASSING:
                    violations.append(f"[SUPERSET] {name} run{ri} {qid}: {strict} -> {adj}")

    print(f"records whose outcome changed under E1: {len(moved)}\n")
    by_cfg = collections.Counter((m[0], m[3], m[4]) for m in moved)
    for (cfg, s, a), n in sorted(by_cfg.items()):
        print(f"   {cfg:34} {s:18} -> {a:18} {n}")

    newly = collections.Counter(m[0] for m in moved if m[4] in PASSING)
    print("\nNEWLY PASSING under adjudication, per config (the decision rule):")
    if not newly:
        print("   none")
    for cfg, n in sorted(newly.items()):
        flag = "  <- majority of 5" if n >= 3 else ""
        print(f"   {cfg:34} {n}/5{flag}")

    fired = any(n >= 3 for n in newly.values())
    print(f"\nBRANCH as adjudicated by E1 as committed: "
          f"{'FIRES' if fired else 'DOES NOT FIRE'} (>=3 newly passing in a single config)")

    # ---- route diagnostic: reported beside the verdict, enforced nowhere ----
    okc = collections.Counter(m[0] for m in moved if m[4] in PASSING and m[5])
    badc = collections.Counter(m[0] for m in moved if m[4] in PASSING and not m[5])
    print("\nROUTE DIAGNOSTIC (reported, not enforced) — of the newly passing records,")
    print("does the candidate's temporal predicate ask about the reference's instant?")
    print("CAVEAT: every admitted candidate returns byte-identical output on this build, so")
    print("this split grades PREDICATE TEXT, not results. On a May-anchored build the two")
    print("groups would be indistinguishable by any means, including this one.")
    print(f"   right instant : {sum(okc.values())}      wrong instant : {sum(badc.values())}")
    for cfg in sorted(set(okc) | set(badc)):
        wrong = badc[cfg]
        note = f"   ({wrong} admitted on a DIFFERENT instant)" if wrong else ""
        print(f"   {cfg:34} {okc[cfg]}/5 on the right instant{note}")
    would = any(n >= 3 for n in okc.values())
    print(f"\n   Were the wrong-instant admissions refused, the branch would "
          f"{'STILL FIRE' if would else 'NOT FIRE'}, on: "
          f"{sorted(c for c, n in okc.items() if n >= 3)}")
    print("   Refusing them requires amending E1. That amendment is NOT made here: the")
    print("   defect was found from this run's own output, and a rule edited to fit an")
    print("   outcome it has already seen is not a rule. Diagnosed and reported; waiting.")

    print("\nassertions:")
    if violations:
        for v in violations:
            print(f"   {v}")
        print(f"\nRUN VOID — {len(violations)} assertion violation(s)")
        return 1
    print("   [SUPERSET] ok — every strict PASS still passes under adjudication")
    print(f"   [REACH]    ok — every moved record is in {sorted(PREDICTED_REACH)}")

    out = os.path.join(ROOT, "runs", "equivalence_regrade.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as fh:
        json.dump({"records": total, "moved": moved, "fired": fired}, fh, indent=2)
    print(f"\nwrote {out} (generated artifact, not committed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
