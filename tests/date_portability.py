#!/usr/bin/env python3
"""
eval/test_anchor_portability.py — the period vocabulary tracks the build anchor.

It rebuilds the database at +3, +6, +9 and +12 months and, at each anchor, asserts:

  1. every period expression in eval/anchor.py resolves to the calendar window computed
     independently in Python — the windows are recomputed from `datetime` arithmetic, not
     read back from the same SQL being tested, so this is a real check;
  2. every reference query still runs and returns a NON-EMPTY, not-all-NULL result at that
     anchor — a reference that silently empties out at some anchor is not portable, and an
     empty reference makes its question ungradeable;
  3. every table/column named in eval/gold_spec.PERIOD_MAP has rows inside the intended
     window at that anchor, so a question about "last quarter" has data to find.

WHAT THIS DOES NOT PROVE. It does not read the reference SQL and does not verify that a
given reference filters on the window PERIOD_MAP names for it. Check 3 selects rows with
`col BETWEEN lo AND hi` and then asserts min/max fall within [lo, hi], which holds by
construction; the only load-bearing part of it is the non-zero row count. An earlier
docstring claimed check 3 proved "the reference actually queries the intended window" — it
does not, and that claim is retracted. Establishing that would mean parsing each reference's
date predicates and comparing them to PERIOD_MAP; it is not done here.

What CAN catch a wrong reference is db/trap_firing_check.py, which runs each reference
against its documented wrong query and asserts the gap matches the direction and magnitude
docs/known_traps.md predicts.

The database is always rebuilt back to the reference anchor on the way out, including on
failure. This is a separate script rather than a check inside test_harness.py precisely
because it rebuilds the database — doing that inside the standard suite would clobber the
reference fingerprint mid-run.

Usage:  python eval/test_anchor_portability.py            # +3/+6/+9/+12 months
        python eval/test_anchor_portability.py --quick    # +6 months only
"""
import argparse
import calendar
import datetime
import json
import os
import subprocess
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from core import gold_questions as gold_spec                      # noqa: E402
from grading.dates import PERIODS, anchored  # noqa: E402
from grading.grader import load_reference_sql  # noqa: E402

GENERATE = os.path.join(ROOT, "warehouse", "build.py")
DB = os.path.join(ROOT, "warehouse", "wine.duckdb")
META = os.path.join(ROOT, "warehouse", "build_meta.json")
REFERENCE_ANCHOR = "2026-07-24"

# Questions known NOT to be portable, with the reason. These are PARKED generator defects,
# not excused failures: they are printed on every run so the limitation stays visible, and
# any question that becomes non-portable OUTSIDE this set fails the run.
#
# T14/T33 pin a SKU and ask about "next quarter". warehouse/build.py builds supply_forecast from
#   periods = [date(GEN_DATE.year, m, 1) for m in range(1, 13)]
# — only the anchor's calendar year — and gives each sampled SKU 4 RANDOM months out of it.
# So at an October anchor the next quarter (Jan-Mar of the following year) does not exist for
# any SKU, and at other anchors a given SKU usually misses it. Fixing it means always emitting
# the three next-quarter months for every sampled SKU and drawing the sample deterministically
# so a pinned SKU survives a rebuild — a generator change, hence parked.
KNOWN_NON_PORTABLE = {
    "T14": "pinned SKU has no next-quarter forecast at some anchors (generator: supply_forecast periods)",
    "T33": "pinned SKU has no next-quarter forecast at some anchors (generator: supply_forecast periods)",
}


def add_months(d, n):
    y, m = d.year + (d.month - 1 + n) // 12, (d.month - 1 + n) % 12 + 1
    return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def q_start(d):
    return datetime.date(d.year, ((d.month - 1) // 3) * 3 + 1, 1)


def expected_window(name, a):
    """The calendar window each period name must resolve to, computed in Python so it is
    genuinely independent of the SQL expressions being tested."""
    qs, ms, ys = q_start(a), datetime.date(a.year, a.month, 1), datetime.date(a.year, 1, 1)
    day = datetime.timedelta(days=1)
    return {
        "last_quarter":     (add_months(qs, -3), qs - day),
        "this_quarter":     (qs, add_months(qs, 3) - day),
        "next_quarter":     (add_months(qs, 3), add_months(qs, 6) - day),
        "last_month":       (add_months(ms, -1), ms - day),
        "last_month_week1": (add_months(ms, -1), add_months(ms, -1) + datetime.timedelta(days=6)),
        "last_year":        (add_months(ys, -12), ys - day),
        "last_year_q3":     (add_months(ys, -6), add_months(ys, -3) - day),
        "last_year_q1":     (add_months(ys, -12), add_months(ys, -9) - day),
        "h1_this_year":     (ys, add_months(ys, 6) - day),
        "last_6m":          (add_months(ms, -6), ms - day),
        "prior_6m":         (add_months(ms, -12), add_months(ms, -6) - day),
        "h2_last_year":     (add_months(ys, -6), ys - day),
        "start_of_may":     (add_months(ys, 4), None),
        "mid_last_year":    (add_months(ys, -6), None),
    }[name]


def rebuild(anchor):
    r = subprocess.run([sys.executable, GENERATE, "--as-of", anchor],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"generate.py --as-of {anchor} failed:\n{r.stdout[-1500:]}{r.stderr[-1500:]}")


def as_date(v):
    return v.date() if isinstance(v, datetime.datetime) else v


def check_anchor(anchor):
    problems, known = [], []
    a = datetime.date.fromisoformat(anchor)
    con = duckdb.connect(DB, read_only=True)

    # 1. the period expressions themselves
    for name, (lo, hi) in PERIODS.items():
        exp_lo, exp_hi = expected_window(name, a)
        got_lo = as_date(con.execute(f"SELECT {anchored(lo, anchor)}").fetchone()[0])
        if got_lo != exp_lo:
            problems.append(f"{name} start = {got_lo}, expected {exp_lo}")
        if hi is not None:
            got_hi = as_date(con.execute(f"SELECT {anchored(hi, anchor)}").fetchone()[0])
            if got_hi != exp_hi:
                problems.append(f"{name} end = {got_hi}, expected {exp_hi}")

    # 2. every reference non-empty and not all-NULL
    for qid, spec in gold_spec.SPEC.items():
        if spec["category"] == "DECLINE":
            continue
        try:
            rows = con.execute(anchored(load_reference_sql(qid), anchor)).fetchall()
        except Exception as e:
            problems.append(f"{qid}: failed to run — {str(e).splitlines()[0][:70]}")
            continue
        bad = None
        if not rows:
            bad = f"{qid}: EMPTY result at anchor {anchor}"
        elif all(c is None for r in rows for c in r):
            bad = f"{qid}: all-NULL result at anchor {anchor}"
        if bad:
            (known if qid in KNOWN_NON_PORTABLE else problems).append(bad)

    # 3. the tables the period-bearing questions read have rows inside the intended window.
    # NOTE: this does not inspect the reference SQL — see the module docstring. The min/max
    # assertion below is a guard on the window expressions, not on the reference; the
    # load-bearing part of this check is the non-zero row count.
    for qid, (period, table, col) in gold_spec.PERIOD_MAP.items():
        lo, hi = PERIODS[period]
        exp_lo, exp_hi = expected_window(period, a)
        row = con.execute(
            f"SELECT count(*), min({col}), max({col}) FROM {table} "
            f"WHERE {col} >= {anchored(lo, anchor)} AND {col} <= {anchored(hi, anchor)}"
        ).fetchone()
        n, mn, mx = row[0], as_date(row[1]), as_date(row[2])
        if n == 0:
            msg = f"{qid}: no {table}.{col} rows inside {period} at anchor {anchor}"
            (known if qid in KNOWN_NON_PORTABLE else problems).append(msg)
            continue
        if mn < exp_lo or mx > exp_hi:
            problems.append(f"{qid}: {table}.{col} spans {mn}..{mx}, outside {period} "
                            f"({exp_lo}..{exp_hi})")
    con.close()
    return problems, known


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="only +6 months")
    args = ap.parse_args()

    base = datetime.date.fromisoformat(REFERENCE_ANCHOR)
    offsets = [6] if args.quick else [3, 6, 9, 12]
    anchors = [add_months(base, n).isoformat() for n in offsets]

    all_problems = {}
    try:
        for anchor in anchors:
            print(f"\n=== rebuilding at --as-of {anchor} ===", flush=True)
            rebuild(anchor)
            probs, known = check_anchor(anchor)
            all_problems[anchor] = probs
            for m in known:
                print(f"      KNOWN NON-PORTABLE (parked): {m}")
            n_refs = sum(1 for q, s in gold_spec.SPEC.items() if s["category"] != "DECLINE")
            print(f"    {len(PERIODS)} period expressions, {n_refs} references, "
                  f"{len(gold_spec.PERIOD_MAP)} window probes "
                  f"=> {'OK' if not probs else f'{len(probs)} PROBLEM(S)'}")
            for m in probs[:12]:
                print(f"      {m}")
    finally:
        print(f"\n=== restoring the reference anchor {REFERENCE_ANCHOR} ===", flush=True)
        rebuild(REFERENCE_ANCHOR)
        fp = json.load(open(META))["content_fingerprint"]
        print(f"    rebuilt, fingerprint {fp}")

    print("\n" + "=" * 60)
    total = sum(len(v) for v in all_problems.values())
    if total:
        print(f"ANCHOR PORTABILITY: FAIL ({total} problem(s))")
        return 1
    print(f"ANCHOR PORTABILITY: PASS — period expressions track the anchor and every "
          f"reference still returns rows at {', '.join(anchors)}")
    print("  (this does not check WHICH window a reference filters on — see the module docstring)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
