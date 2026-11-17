"""
reports/held_out_split.py — the held-out split, graded from the list alone.

Reads reports/held_out_list.json, written once by post_freeze/derive_heldout.py, and nothing from
git: the list is the only thing the held-out rule contributes, so this runs unchanged in a
repository that has none of the history the rule was evaluated over. Writes
reports/held_out_split.json and prints the same figures.

Grading goes through the committed path, orchestrator.grade_run, exactly as
reports/paired_comparison.py counts() calls it: every run of every log, persist=False, partial=False.
reports/pass_rates.py grades by a different call — grader.grade_one over one shared reference
cache — so every record's outcome is also taken from pass_rates.grade_all and the two are compared;
a disagreement is printed and stops nothing, because it is a finding about the grader rather
than about the split.

Each log must match the built database's fingerprint, checked by pass_rates.check_fingerprint, the
guard pass_rates.py itself uses. One log is let through on a mismatch: C0 v1, which the audit's
history table needs and which carries the superseded build 28da1563…. Its figures are a HYBRID —
the model's responses from one build, the reference results from another — and are labelled so
everywhere they appear.

Counts are raw: passes, the records present, and the denominator (questions x runs). A record
that is absent scores as a failure, as the harness's own denominator rule requires, so records
and denominator are printed separately and a gap between them is visible.

    python3 reports/held_out_split.py
    python3 reports/held_out_split.py --allow-mismatch     every log, at a database of another
                                                           seed; each row is marked hybrid

The database is warehouse/wine.duckdb, or the one WINE_DB names (grading/dates.py).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                            # noqa: E402
from generation import orchestrator as orch                     # noqa: E402
from reports import pass_rates                                   # noqa: E402

LIST = os.path.join(HERE, "held_out_list.json")
OUT = os.path.join(HERE, "held_out_split.json")
LOGS = os.path.join("runs", "generation")

# Every configuration docs/audits/audit-statistics-and-grader-2026-08-25.md §3 grades on the
# split: the rows of "C0 → later-config delta, by group" and the two of "What the split does
# expose: the baseline's own history". (label, log, mismatch allowed)
BASELINE = "C0 v3"
CONFIGS = [
    (BASELINE, "C0_raw_v3.jsonl", False),
    ("C1", "C1_raw.jsonl", False),
    ("C2", "C2_raw.jsonl", False),
    ("C4", "C4_raw.jsonl", False),
    ("C4R", "C4R_raw.jsonl", False),
    ("C5a", "C5a_raw.jsonl", False),
    ("C5b", "C5b_raw.jsonl", False),
    ("C5n", "C5n_raw.jsonl", False),
    ("C6", "C6_raw.jsonl", False),
    ("C0R", "C0R_raw.jsonl", False),
    ("C0 v1", "C0_raw.jsonl", True),
]
# The population the published "every retrieval and exemplar configuration" range is over.
RETRIEVAL_AND_EXEMPLAR = ["C1", "C2", "C4", "C4R", "C5a", "C5b", "C5n", "C6"]


def load_list():
    d = json.load(open(LIST, encoding="utf-8"))
    held, edited = d["held_out_ids"], d["edited_ids"]
    answerable = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
    if set(held) & set(edited):
        raise SystemExit(f"held-out and edited overlap: {sorted(set(held) & set(edited))}")
    if set(held) | set(edited) != set(answerable):
        raise SystemExit("held-out + edited is not the answerable set of core/gold_questions.py: "
                         f"missing {sorted(set(answerable) - set(held) - set(edited))}, "
                         f"extra {sorted((set(held) | set(edited)) - set(answerable))}")
    return {"held_out": sorted(held), "edited": sorted(edited), "all_answerable": answerable}


def grade(path, allow_mismatch):
    records = orch.load_records(path)
    keys = [(r["question_id"], r["run_index"]) for r in records]
    if len(keys) != len(set(keys)):
        raise SystemExit(f"{os.path.relpath(path, ROOT)} repeats a (question, run) pair; "
                         "grade_run would keep only the last")
    logged, built, matches = pass_rates.check_fingerprint(records, allow_mismatch)
    runs = sorted({r["run_index"] for r in records})
    outcome = {}
    for i in runs:
        for x in orch.grade_run(records, i, "A", persist=False, partial=False)["results"]:
            outcome[(x["question_id"], i)] = x["outcome"]
    other = pass_rates.grade_all(records)
    disagree = sorted(f"{q} run {i}: grade_run {outcome.get((q, i))} / grade_one {g['outcome']}"
                      for (q, i), g in other.items() if outcome.get((q, i)) != g["outcome"])
    return records, runs, outcome, {"logged": logged, "built": built, "matches": matches}, disagree


def tally(qs, runs, outcome, present):
    per_run = [sum(outcome.get((q, i)) == "PASS" for q in qs) for i in runs]
    den = len(qs) * len(runs)
    return {"questions": len(qs), "runs": len(runs), "denominator": den,
            "records": sum(1 for q in qs for i in runs if (q, i) in present),
            "passes": sum(per_run), "per_run": per_run,
            "rate_pct": round(100 * sum(per_run) / den, 1)}


def main(allow_mismatch=False):
    lists = load_list()
    rows = []
    for label, log, allow in CONFIGS:
        path = os.path.join(ROOT, LOGS, log)
        records, runs, outcome, fp, disagree = grade(path, allow or allow_mismatch)
        present = {(r["question_id"], r["run_index"]) for r in records}
        rows.append({
            "config": label,
            "log": os.path.join(LOGS, log).replace(os.sep, "/"),
            "records_in_log": len(records),
            "fingerprint": fp,
            "hybrid": not fp["matches"],
            "lists": {k: tally(qs, runs, outcome, present) for k, qs in lists.items()},
            "grade_run_vs_report_grade_all": {"records_compared": len(present),
                                              "disagree": disagree},
        })

    by = {r["config"]: r for r in rows}
    base = by[BASELINE]["lists"]
    for r in rows:
        r["delta_passes_vs_C0_v3"] = {k: r["lists"][k]["passes"] - base[k]["passes"]
                                      for k in lists}

    ho = {c: by[c]["lists"]["held_out"] for c in RETRIEVAL_AND_EXEMPLAR}
    lo = min(ho, key=lambda c: ho[c]["passes"])
    hi = max(ho, key=lambda c: ho[c]["passes"])
    held_range = {
        "configs": RETRIEVAL_AND_EXEMPLAR,
        "min": {"passes": ho[lo]["passes"], "denominator": ho[lo]["denominator"],
                "rate_pct": ho[lo]["rate_pct"],
                "configs": [c for c in ho if ho[c]["passes"] == ho[lo]["passes"]]},
        "max": {"passes": ho[hi]["passes"], "denominator": ho[hi]["denominator"],
                "rate_pct": ho[hi]["rate_pct"],
                "configs": [c for c in ho if ho[c]["passes"] == ho[hi]["passes"]]},
        "C0_v3": {"passes": base["held_out"]["passes"],
                  "denominator": base["held_out"]["denominator"],
                  "rate_pct": base["held_out"]["rate_pct"]},
    }

    v1, v3 = by["C0 v1"]["lists"], base
    rise = {k: {"v1_passes": v1[k]["passes"], "v3_passes": v3[k]["passes"],
                "rise": v3[k]["passes"] - v1[k]["passes"], "denominator": v3[k]["denominator"]}
            for k in lists}
    total = rise["all_answerable"]["rise"]
    v1_to_v3 = {
        "HYBRID": "C0 v1 is graded against a database it was not generated against "
                  f"(log {by['C0 v1']['fingerprint']['logged']}, built "
                  f"{by['C0 v1']['fingerprint']['built']}); every v1 figure here is a hybrid",
        "by_list": rise,
        "share_of_rise_on_edited": (round(rise["edited"]["rise"] / total, 3) if total else None),
        "share_of_rise_on_held_out": (round(rise["held_out"]["rise"] / total, 3) if total else None),
    }

    out = {"what": "Each committed log graded on the held-out and edited lists of "
                   "post_freeze/heldout.json, through orchestrator.grade_run",
           "list": "post_freeze/heldout.json",
           "configs": rows, "held_out_range": held_range, "v1_to_v3": v1_to_v3}
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(out, indent=1, ensure_ascii=False) + "\n")

    print(f"lists: held_out {len(lists['held_out'])}, edited {len(lists['edited'])}, "
          f"all_answerable {len(lists['all_answerable'])}")
    print(f"{'config':7} {'list':15} {'passes':>6} {'records':>7} {'denom':>5} {'rate':>6} "
          f"{'d vs C0v3':>9}  per run")
    for r in rows:
        tag = "  HYBRID" if r["hybrid"] else ""
        for k in lists:
            t = r["lists"][k]
            print(f"{r['config']:7} {k:15} {t['passes']:6} {t['records']:7} "
                  f"{t['denominator']:5} {t['rate_pct']:5.1f}% "
                  f"{r['delta_passes_vs_C0_v3'][k]:+9d}  {t['per_run']}{tag}")
        g = r["grade_run_vs_report_grade_all"]
        print(f"        grade_run vs report.grade_all: {g['records_compared']} records, "
              f"{len(g['disagree'])} disagree {g['disagree'][:5]}")
    h = held_range
    print(f"held-out range over {', '.join(h['configs'])}: "
          f"{h['min']['passes']}/{h['min']['denominator']} = {h['min']['rate_pct']}% "
          f"{h['min']['configs']} .. {h['max']['passes']}/{h['max']['denominator']} = "
          f"{h['max']['rate_pct']}% {h['max']['configs']};  C0 v3 "
          f"{h['C0_v3']['passes']}/{h['C0_v3']['denominator']} = {h['C0_v3']['rate_pct']}%")
    print("v1 -> v3 (HYBRID: v1 graded across builds):")
    for k, v in v1_to_v3["by_list"].items():
        print(f"  {k:15} v1 {v['v1_passes']:4}  v3 {v['v3_passes']:4}  rise {v['rise']:+4}  "
              f"of {v['denominator']}")
    print(f"  share of the rise on edited {v1_to_v3['share_of_rise_on_edited']}, "
          f"on held-out {v1_to_v3['share_of_rise_on_held_out']}")
    print(f"wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="The held-out split, graded from the list alone.")
    ap.add_argument("--allow-mismatch", action="store_true",
                    help="grade every log even when its fingerprint differs from the built "
                         "database's (a new seed); each such row is marked hybrid")
    main(ap.parse_args().allow_mismatch)
