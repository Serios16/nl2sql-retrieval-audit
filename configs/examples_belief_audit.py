"""
eval/stage6/belief_audit.py — extract the evidence the belief audit is written from.

For each question, the recorded candidate SQL from every config that has one, so a belief
statement can be checked against what the model actually wrote rather than against a
remembered summary. Five configs x 5 runs = 25 candidates per question.

Persistence is the point. A belief visible in one config is a context artifact; one that
survives the full schema, two retrieval configs, a narrowed one and a register-pinned one is
a property of the model against this corpus. Every statement in docs/belief_audit.md carries
its own "n of 5 configs", including the ten that predate C4 and C4R — those were derived from
at most three configs and are re-checked here, not inherited.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from core import gold_questions as gold_spec                                           # noqa: E402
from grading import grader as harness                                             # noqa: E402
from generation import orchestrator as orch                    # noqa: E402

CONFIGS = [("C0", "C0_raw_v3.jsonl"), ("C1", "C1_raw.jsonl"), ("C2", "C2_raw.jsonl"),
           ("C4", "C4_raw.jsonl"), ("C4R", "C4R_raw.jsonl")]

THE_ELEVEN = "R03 T02 T08 T12 T20 T21 T26 T31 T33 T38 T40".split()
SHAPE_ARTIFACTS = ["T18", "T37"]
THE_18 = ("R03 T01 T02 T06 T08 T11 T12 T18 T20 T21 T22 T26 T31 T33 T37 T38 T39 T40").split()
SPECIMENS = ["T17", "T27"]        # not falsifier members; the cleanest C4->C4R contrast


def load_all():
    out = {}
    for cfg, fn in CONFIGS:
        path = os.path.join(EVAL, "runs", "generation", fn)
        recs = orch.load_records(path)
        graded = {}
        for i in sorted({r["run_index"] for r in recs}):
            for x in orch.grade_run(recs, i, "A", persist=False, partial=False)["results"]:
                graded[(x["question_id"], i)] = x["outcome"]
        out[cfg] = {"records": recs, "graded": graded}
    return out


def evidence(qid, data):
    """Per config: pass count, outcomes, and the distinct candidate SQL actually written."""
    rows = {}
    for cfg, _ in CONFIGS:
        d = data[cfg]
        recs = [r for r in d["records"] if r["question_id"] == qid]
        outs = [d["graded"].get((qid, r["run_index"])) for r in recs]
        sqls = []
        for r in sorted(recs, key=lambda x: x["run_index"]):
            txt = (r.get("raw_response") or "").strip()
            sql = harness.extract_sql(txt) if hasattr(harness, "extract_sql") else txt
            sql = re.sub(r"\s+", " ", (sql or txt)).strip()
            if sql and sql not in sqls:
                sqls.append(sql)
        rows[cfg] = {"passes": sum(o == "PASS" for o in outs), "n": len(outs),
                     "outcomes": outs, "distinct_sql": sqls}
    return rows


def main():
    data = load_all()
    targets = SPECIMENS + THE_18
    out = {}
    print("=" * 78)
    print("BELIEF AUDIT — evidence extract, 5 configs x 5 runs per question")
    print("=" * 78)
    print(f"  eleven (falsifier) : {' '.join(THE_ELEVEN)}")
    print(f"  shape artifacts    : {' '.join(SHAPE_ARTIFACTS)}  (reported, never counted)")
    print(f"  specimens          : {' '.join(SPECIMENS)}  (not in the 18)")
    print()
    print(f"  {'q':5} {'C0':>5} {'C1':>5} {'C2':>5} {'C4':>5} {'C4R':>5}   distinct SQL  group")
    for qid in targets:
        ev = evidence(qid, data)
        out[qid] = ev
        grp = ("ELEVEN" if qid in THE_ELEVEN else
               "shape" if qid in SHAPE_ARTIFACTS else
               "specimen" if qid in SPECIMENS else "18-other")
        cells = "".join(f"{ev[c]['passes']:>3}/{ev[c]['n']:<2}" for c, _ in CONFIGS)
        nd = sum(len(ev[c]["distinct_sql"]) for c, _ in CONFIGS)
        print(f"  {qid:5} {cells}   {nd:>11}  {grp}")
    with open(os.path.join(HERE, "examples_belief_evidence.json"), "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print(f"\n  written: configs/examples_belief_evidence.json")


if __name__ == "__main__":
    main()
