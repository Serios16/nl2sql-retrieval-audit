"""
freeze/tools/precondition.py — the freeze's precondition, checked from the database itself.

Every graded number depends on warehouse/wine.duckdb and warehouse/build_meta.json, both gitignored, and
dates.build_anchor() falls back to the wall clock when the sidecar is missing. This
prints, and exits non-zero unless all of them agree:

  * warehouse/build_meta.json present, its anchor_date and content_fingerprint
  * the fingerprint RECOMPUTED from the database by warehouse/verify.py's own compute_fingerprint
  * the entry warehouse/reference_build.json records for this (architecture, numpy dispatch),
    via warehouse/verify.py's own reference_fingerprint. The printed label still says
    "warehouse/README.md row", where the values were read until 2026-12-16, so that the saved
    output lines and their declared changes stay as they are.
  * dates.build_anchor()
  * the two values the freeze was commissioned against: 2026-07-24 and f8f97ef8...
  * the seed warehouse/reference_build.json states, via warehouse/verify.py's own
    reference_seed_problem: it must be an integer equal to the generator's default seed. This
    check prints a line only when it fails, so the saved output lines stay as they are.

Opens the database read-only. Reads the wall clock once, only to print it beside the anchor
so a fallback would be visible; no checked value depends on it.
"""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "warehouse"))
sys.path.insert(0, ROOT)

import duckdb                      # noqa: E402
import verify                      # noqa: E402
from grading import dates                      # noqa: E402

EXPECTED_ANCHOR = "2026-07-24"
EXPECTED_FINGERPRINT = "f8f97ef80d95314acbe461458bece08c"


def main():
    meta_path = os.path.join(ROOT, "warehouse", "build_meta.json")
    ok = True
    if not os.path.exists(meta_path):
        print("build_meta.json            MISSING")
        meta = {}
        ok = False
    else:
        meta = json.load(open(meta_path))
        print(f"build_meta.json            present")
    print(f"sidecar anchor_date        {meta.get('anchor_date')}")
    print(f"sidecar content_fingerprint {meta.get('content_fingerprint')}")

    con = duckdb.connect(os.path.join(ROOT, "warehouse", "wine.duckdb"), read_only=True)
    try:
        recomputed = verify.compute_fingerprint(con)
    finally:
        con.close()
    print(f"recomputed fingerprint     {recomputed}   (warehouse/verify.py compute_fingerprint)")

    ref_anchor, ref_fp, arch, dispatch = verify.reference_fingerprint()
    print(f"warehouse/README.md row    ({arch}, {dispatch}) -> {ref_fp}, reference anchor {ref_anchor}")

    built_anchor = dates.build_anchor()
    print(f"anchor.build_anchor()      {built_anchor}")
    print(f"wall clock (display only)  {datetime.date.today().isoformat()}")

    checks = [
        ("sidecar present", bool(meta)),
        ("recomputed == sidecar", recomputed == meta.get("content_fingerprint")),
        ("recomputed == warehouse/README.md row", recomputed == ref_fp),
        (f"recomputed == {EXPECTED_FINGERPRINT}", recomputed == EXPECTED_FINGERPRINT),
        (f"build_anchor() == {EXPECTED_ANCHOR}", built_anchor == EXPECTED_ANCHOR),
        ("build_anchor() == sidecar anchor_date", built_anchor == meta.get("anchor_date")),
        ("build_anchor() == warehouse/README.md reference anchor", built_anchor == ref_anchor),
    ]
    print()
    for label, good in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {label}")
        ok = ok and good
    seed_problem = verify.reference_seed_problem()
    if seed_problem is not None:
        print(f"  [FAIL] warehouse/reference_build.json states the reference seed: {seed_problem}")
        ok = False
    print(f"\nPRECONDITION {'HOLDS' if ok else 'FAILS'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
