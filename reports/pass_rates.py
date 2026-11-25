#!/usr/bin/env python3
"""
reports/pass_rates.py — the producer of every published stage-4 number.

Reads a raw generation log (`runs/generation/C0_raw.jsonl`), replays each recorded response
through `grading/grader.py`, and emits the figures quoted in README.md and
`docs/predictions/full_schema_result.md`:

  * per-run pass counts over the 49 answerable questions, the mean and the range
  * the per-question flip count, and the intersection / union pass rates
  * traps avoided — per run, in all runs, in at least one run
  * the counterfactual result over the discriminating subset (with --counterfactual)

Before this module existed the numbers were produced by code that was never committed, so a
published figure could not be recomputed from the repository. That is what a cold review found
and it is what this file closes: every number below is derived here, from the log, on demand.

No API calls. The model was called once, during generation; grading replays what it returned.

  python reports/pass_rates.py                    the headline, from the log alone
  python reports/pass_rates.py --counterfactual   adds the dual-anchor pass (rebuilds twice)
  python reports/pass_rates.py --json             machine-readable, for a regression check
  python reports/pass_rates.py --allow-mismatch   grade a log from a different build anyway

Grading replays recorded SQL against the database that is currently built, so the log and the
database must be the same build. check_fingerprint() refuses when they are not. The default
log fails that check today — see its docstring — which is what makes the guard a test.

--counterfactual rebuilds warehouse/wine.duckdb at 2027-01-24 and restores the primary anchor in a
finally. If it is interrupted the database is left at the second anchor; `make build` restores
it, and `warehouse/verify.py` will fail the fingerprint until it is.
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import duckdb                                                # noqa: E402
from core import gold_questions                                             # noqa: E402
from grading import grader                                               # noqa: E402
from generation import orchestrator as orch                      # noqa: E402

DEFAULT_LOG = os.path.join(ROOT, "runs", "generation", "C0_raw.jsonl")
DB = grader.DB_PATH                             # grading/dates.py: WINE_DB, or warehouse/

ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
DECLINES = [q for q, s in gold_questions.SPEC.items() if s["category"] == "DECLINE"]
TRAPS = [q for q, s in gold_questions.SPEC.items() if s["category"] == "TRAP"]


def load(path):
    if not os.path.exists(path):
        raise SystemExit(
            f"no generation log at {os.path.relpath(path, ROOT)}.\n"
            "The published numbers are derived from it; without it there is nothing to report.")
    return [json.loads(ln) for ln in open(path) if ln.strip()]


def check_fingerprint(records, allow_mismatch=False):
    """Refuse to grade a log against a database it was not generated against.

    Grading replays recorded SQL against whatever database is currently built. If that
    database is not the one the responses were generated against, every number produced is a
    silent hybrid: the model's answers from one build, the reference results from another.

    This is not hypothetical. A generator fix (delisted_date tied to is_active) moved
    runs/generation/C0_raw.jsonl from its published [15,15,15,14,18] / 31.4% to
    [15,15,15,15,18] / 31.8% — B03 run 4, the exact record the closure changed — and nothing
    reported that the log and the database had come apart. That log is this script's default,
    so the failing input ships with the check.

    Returns (log_fingerprint, built_fingerprint, matches)."""
    logged = sorted({r.get("build_fingerprint") for r in records if r.get("build_fingerprint")})
    built, _anchor = orch.build_fingerprint()
    matches = len(logged) == 1 and logged[0] == built
    if not matches and not allow_mismatch:
        raise SystemExit(
            "FINGERPRINT MISMATCH — refusing to grade.\n"
            f"  log records were generated against  {', '.join(logged) or '(none recorded)'}\n"
            f"  the database currently built is     {built}\n"
            "\nThe references would come from a different build than the responses, so every\n"
            "figure below would be a hybrid of two databases. Rebuild to the log's fingerprint,\n"
            "or pass --allow-mismatch to grade anyway and have the header say so.")
    return logged, built, matches


def grade_all(records, db_path=DB):
    """Every recorded response graded against the currently built database.

    One connection and one reference cache for the whole log: build_reference_cache runs all
    49 references, and doing that per record would dominate the runtime."""
    con = duckdb.connect(db_path, read_only=True)
    try:
        ref = grader.build_reference_cache(con, 2)
        return {(r["question_id"], r["run_index"]):
                grader.grade_one(con, r["question_id"], orch.to_candidate(r), ref, 2)
                for r in records}
    finally:
        con.close()


def _passed(graded, qid, run):
    rec = graded.get((qid, run))
    return rec is not None and rec["outcome"] == "PASS"


def summarise(records, graded, built_fingerprint=None, fingerprint_matches=True):
    runs = sorted({r["run_index"] for r in records})
    per_run = [sum(_passed(graded, q, ri) for q in ANSWERABLE) for ri in runs]
    declines = [sum(graded[(q, ri)]["outcome"] == "DECLINE_CORRECT"
                    for q in DECLINES if (q, ri) in graded) for ri in runs]
    traps_per_run = [sum(_passed(graded, q, ri) for q in TRAPS) for ri in runs]

    # False refusals — an ANSWERABLE question the model declined.
    #
    # grader.grade_one gives this the same outcome as its opposite: a DECLINE question the
    # model answered. Both are DECLINE_INCORRECT, separated only by the `reason` string. Pooled
    # into one bucket they cancel, and a configuration can trade one for the other while the
    # bucket total barely moves. The v4 run is the measured proof that this is not theoretical:
    # rewriting a single prompt rule took false refusals from 0 to 128 of 245 while the decline
    # metric IMPROVED, and the answerable rate fell 19 points.
    #
    # Derived from the question's category and the outcome, never from the reason text — a
    # string match would break silently the first time that wording changed.
    false_refusals = [(q, ri) for q in ANSWERABLE for ri in runs
                      if (q, ri) in graded and graded[(q, ri)]["outcome"] == "DECLINE_INCORRECT"]
    fr_per_run = [sum(1 for q, r in false_refusals if r == ri) for ri in runs]

    # Flip count, per the design: questions whose OUTCOME is not constant across all runs.
    # Reported beside the narrower PASS/not-PASS count, because the two differ here and the
    # design's definition is the wider one.
    flips = [q for q in ANSWERABLE
             if len({graded[(q, ri)]["outcome"] for ri in runs if (q, ri) in graded}) > 1]
    flips_pass = [q for q in ANSWERABLE
                  if len({_passed(graded, q, ri) for ri in runs}) > 1]

    return {
        "runs": runs,
        "answerable_total": len(ANSWERABLE),
        "per_run_pass": per_run,
        "mean_pass": sum(per_run) / len(per_run),
        "mean_rate": sum(per_run) / len(per_run) / len(ANSWERABLE),
        "range": [min(per_run), max(per_run)],
        "decline_total": len(DECLINES),
        "decline_per_run": declines,
        "false_refusals": len(false_refusals),
        "false_refusals_total": len(ANSWERABLE) * len(runs),
        "false_refusals_per_run": fr_per_run,
        "false_refusal_questions": sorted({q for q, _ in false_refusals}),
        "flip_count_outcome": len(flips),
        "flip_questions": sorted(flips),
        "flip_count_pass": len(flips_pass),
        "intersection": sorted(q for q in ANSWERABLE if all(_passed(graded, q, r) for r in runs)),
        "union": sorted(q for q in ANSWERABLE if any(_passed(graded, q, r) for r in runs)),
        "traps_total": len(TRAPS),
        "traps_per_run": traps_per_run,
        "traps_mean": sum(traps_per_run) / len(traps_per_run),
        "traps_all_runs": sorted(q for q in TRAPS if all(_passed(graded, q, r) for r in runs)),
        "traps_any_run": sorted(q for q in TRAPS if any(_passed(graded, q, r) for r in runs)),
        "outcomes": dict(collections.Counter(v["outcome"] for v in graded.values())),
        "models": sorted({r.get("model_version_returned") for r in records}),
        "models_requested": sorted({r.get("model_requested") for r in records}),
        "git_sha": sorted({r.get("git_sha") for r in records}),
        "build_fingerprint": sorted({r.get("build_fingerprint") for r in records}),
        "built_fingerprint": built_fingerprint,
        "fingerprint_matches": fingerprint_matches,
        "anchor": sorted({r.get("anchor") for r in records}),
        "n_records": len(records),
    }


def counterfactual(records, graded):
    """Replay the same recorded responses against a build at the second anchor.

    Only the primary-anchor PASSes are interesting: the question the counterfactual answers is
    whether a pass survives a change of calendar, so anything that already failed is out of
    scope. Reported over the DISCRIMINATING subset — the questions whose reference result
    actually differs between the two anchors — because on the rest a hardcoded constant passes
    both executions and a pass there is not evidence of anything.
    """
    from grading.dates import KNOWN_NON_PORTABLE
    excluded = set(KNOWN_NON_PORTABLE)

    con = duckdb.connect(DB, read_only=True)
    primary_ref = {q: grader.normalize(grader.run_sql(con, grader.load_reference_sql(q))[0], 2)
                   for q in ANSWERABLE}
    con.close()

    orch.rebuild(orch.COUNTERFACTUAL_ANCHOR)
    try:
        con = duckdb.connect(DB, read_only=True)
        cf_ref = {q: grader.normalize(grader.run_sql(con, grader.load_reference_sql(q))[0], 2)
                  for q in ANSWERABLE}
        con.close()
        cf_graded = grade_all(records)
    finally:
        orch.rebuild(orch.PRIMARY_ANCHOR)

    discriminating = sorted(q for q in ANSWERABLE if primary_ref[q] != cf_ref[q])
    subset = [q for q in discriminating if q not in excluded]

    runs = sorted({r["run_index"] for r in records})
    held, broke = [], []
    for q in subset:
        for ri in runs:
            if _passed(graded, q, ri):
                (held if _passed(cf_graded, q, ri) else broke).append((q, ri))
    return {
        "discriminating": discriminating,
        "discriminating_count": len(discriminating),
        "excluded_non_portable": sorted(excluded),
        "subset": subset,
        "subset_count": len(subset),
        "primary_passes_on_subset": len(held) + len(broke),
        "held_at_second_anchor": len(held),
        "broke_at_second_anchor": sorted(broke),
        "second_anchor": orch.COUNTERFACTUAL_ANCHOR,
    }


def render(s, cf=None):
    out = []
    a = out.append
    a("=" * 72)
    a(f"STAGE 4 — C0 baseline, recomputed from {s['n_records']} recorded responses")
    a("=" * 72)
    a(f"  model requested   {', '.join(x for x in s['models_requested'] if x)}")
    a(f"  model returned    {', '.join(x for x in s['models'] if x)}")
    a(f"  git sha / anchor  {', '.join(x for x in s['git_sha'] if x)}  /  "
      f"{', '.join(x for x in s['anchor'] if x)}")
    a(f"  fingerprint (log) {', '.join(x for x in s['build_fingerprint'] if x)}")
    a(f"  fingerprint (db)  {s['built_fingerprint']}"
      f"{'' if s['fingerprint_matches'] else '   <-- MISMATCH, graded with --allow-mismatch'}")
    if not s["fingerprint_matches"]:
        a("  WARNING: responses and references come from different builds. Every figure")
        a("           below is a hybrid of two databases and is not a published number.")
    a("")
    a(f"  PASS per run over {s['answerable_total']} answerable   {s['per_run_pass']}")
    a(f"  mean                             {s['mean_pass']:.2f}  =  {100*s['mean_rate']:.1f}%")
    a(f"  range                            {s['range'][0]}-{s['range'][1]}")
    a(f"  flip count (outcome varies)      {s['flip_count_outcome']} of {s['answerable_total']}")
    a(f"  flip count (PASS/not-PASS)       {s['flip_count_pass']} of {s['answerable_total']}")
    a(f"  intersection of all runs         {len(s['intersection'])} = "
      f"{100*len(s['intersection'])/s['answerable_total']:.1f}%")
    a(f"  union over all runs              {len(s['union'])} = "
      f"{100*len(s['union'])/s['answerable_total']:.1f}%")
    a("")
    a(f"  decline, separate metric         {s['decline_per_run']} of {s['decline_total']}")
    a(f"  false refusals (answerable, refused): {s['false_refusals']} of "
      f"{s['false_refusals_total']}   per run {s['false_refusals_per_run']}")
    if s["false_refusal_questions"]:
        a(f"      questions refused: {', '.join(s['false_refusal_questions'])}")
    a(f"  traps avoided per run            {s['traps_per_run']}  mean {s['traps_mean']:.1f}"
      f" of {s['traps_total']}")
    a(f"  traps avoided in all runs        {len(s['traps_all_runs'])}")
    a(f"  traps avoided in >=1 run         {len(s['traps_any_run'])}")
    a("")
    a("  outcomes over every record:")
    for k, v in sorted(s["outcomes"].items(), key=lambda kv: -kv[1]):
        a(f"      {k:<20} {v:>4}  {100*v/s['n_records']:>5.1f}%")
    a(f"\n  flip set: {', '.join(s['flip_questions'])}")
    if cf:
        a("")
        a("-" * 72)
        a(f"  COUNTERFACTUAL — second anchor {cf['second_anchor']}")
        a(f"    discriminating questions       {cf['discriminating_count']} of "
          f"{s['answerable_total']}")
        a(f"    minus non-portable {cf['excluded_non_portable']}      {cf['subset_count']}")
        a(f"    primary passes on that subset  {cf['primary_passes_on_subset']}")
        a(f"    still passing at both anchors  {cf['held_at_second_anchor']}")
        if cf["broke_at_second_anchor"]:
            a(f"    BROKE: {cf['broke_at_second_anchor']}")
        else:
            a("    no primary pass failed the second anchor — no candidate caught hardcoding")
        a(f"    coverage: the check is blind on {s['answerable_total'] - cf['discriminating_count']}"
          " questions whose reference result is identical at both anchors")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="recompute every published stage-4 number")
    ap.add_argument("--log", default=DEFAULT_LOG)
    ap.add_argument("--counterfactual", action="store_true",
                    help="also replay at the second anchor (rebuilds the database twice)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-mismatch", action="store_true",
                    help="grade even if the log's build_fingerprint does not match the built "
                         "database; the header says so and the figures are not publishable")
    args = ap.parse_args()

    records = load(args.log)
    _logged, built, matches = check_fingerprint(records, args.allow_mismatch)
    graded = grade_all(records)
    s = summarise(records, graded, built_fingerprint=built, fingerprint_matches=matches)
    cf = counterfactual(records, graded) if args.counterfactual else None

    if args.json:
        print(json.dumps({"summary": s, "counterfactual": cf}, indent=2))
    else:
        print(render(s, cf))


if __name__ == "__main__":
    main()
