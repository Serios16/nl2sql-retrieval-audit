"""
freeze/tools/seed_search.py — the seed search of docs/predictions/new_seed_replication.md,
reproduced from scratch.

    python3 freeze/tools/seed_search.py [--scratch DIR] [--first N] [--last N] [--keep]
    python3 freeze/tools/seed_search.py --check CLONE

The first form clones HEAD of this repository into a scratch folder outside it (DIR, which
must not exist yet; default: a new temporary folder), and for each seed from --first to --last
(default 1 to 50), in order, builds the database in the clone with
`python3 warehouse/build.py --as-of 2026-07-24 --seed N` and applies rule b to it. It prints
one row per seed and stops at the first seed that passes. The clone is deleted at the end
unless --keep is given. Nothing in this repository is read or written but its git history,
which the clone is made from.

--check applies rule b, with no build, to the database already built in CLONE (a checkout of
this repository): this is how the rule itself is tested against planted violations.

Rule b, as section b of the pre-registration states it. A seed passes only if all hold:
  1. `python3 warehouse/verify.py` exits 0, prints "assertions: 86/86 passed" and
     "NULL GUARD: PASS", and its fingerprint line is the "comparison N/A at this seed" line;
  2. the reference gate holds: grading/grader.py build_reference_cache(con, 2) returns, so
     every one of the 49 reference queries runs, returns a row, and not only NULL cells;
  3. the pin queries P1 to P5 each return exactly 1.
The trap-firing check, grading/check_traps_fire.py, is run and its exit status reported; it
is not part of the rule.

Each check is run by the clone's own code, in a separate process, with the clone's build
sidecar giving every date. Exit 0: a seed passed. Exit 1: none did (or, with --check, the
database fails the rule). Exit 2: bad usage or a build that could not run.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ANCHOR = "2026-07-24"
ASSERTIONS = 86

PINS = {
    "P1": "SELECT count(*) FROM allocation_release WHERE allocation_release_id = 'AR000000000101' "
          "AND release_name = 'Release 101'",
    "P2": "SELECT count(*) FROM product_sku WHERE product_sku_id = 'SKU000000003115' "
          "AND sku_code = 'SKU0003114'",
    "P3": "SELECT count(*) FROM label WHERE label_name = 'Cuvee 15' AND label_id = 'LB000000000015' "
          "AND (SELECT count(*) FROM label WHERE label_name = 'Cuvee 15') = 1",
    "P4": "SELECT count(*) FROM label WHERE label_name = 'Chateau Reserve 3'",
    "P5": "SELECT count(*) FROM producer WHERE producer_name = 'Producer 12'",
}

# parts 2 and 3, run inside the clone by its own code; prints one JSON object
PROBE = r'''
import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, ".")
import duckdb
from grading import grader
pins = json.loads(sys.argv[1])
con = duckdb.connect("warehouse/wine.duckdb", read_only=True)
out = {"gate": "PASS", "gate_offenders": [], "pins": {}}
try:
    out["gate_references"] = len(grader.build_reference_cache(con, 2))
except SystemExit as e:
    out["gate"] = "FAIL"
    out["gate_offenders"] = [l.strip() for l in str(e).splitlines() if l.startswith("  ")]
for k, sql in pins.items():
    out["pins"][k] = con.execute(sql).fetchone()[0]
con.close()
print(json.dumps(out))
'''


def run(cmd, cwd):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("WINE_DB", None)                 # the clone's own warehouse/ database, always
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


def rule_b(clone):
    """(passed, reason, content fingerprint) for the database built in `clone`."""
    reasons = []
    v = run([sys.executable, "warehouse/verify.py"], clone)
    table = v.stdout.split("\nassertions:")[0]          # the assertion rows only
    fails = [ln.split()[0] for ln in table.splitlines()
             if (m := re.search(r"\s(PASS|FAIL)\s", ln)) and m.group(1) == "FAIL"]
    asrt = re.search(r"^assertions: (\d+)/(\d+) passed$", v.stdout, re.M)
    ok1 = (v.returncode == 0 and asrt is not None
           and asrt.group(1) == asrt.group(2) == str(ASSERTIONS)
           and re.search(r"^NULL GUARD: PASS", v.stdout, re.M) is not None
           and re.search(r"^FINGERPRINT: .*comparison N/A at this seed$", v.stdout, re.M) is not None)
    if not ok1:
        reasons.append(f"verify exit {v.returncode}, "
                       f"{asrt.group(0) if asrt else 'no assertions line'}"
                       + (f" (fail: {','.join(fails)})" if fails else "")
                       + ("" if re.search(r"^NULL GUARD: PASS", v.stdout, re.M) else ", null guard not PASS")
                       + ("" if re.search(r"comparison N/A at this seed$", v.stdout, re.M)
                          else ", fingerprint line is not the N/A line"))
    p = run([sys.executable, "-c", PROBE, json.dumps(PINS)], clone)
    try:
        probe = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        probe = None
        reasons.append(f"gate/pin probe did not run (exit {p.returncode}): "
                       f"{(p.stderr.strip().splitlines() or [''])[-1][:120]}")
    if probe is not None:
        if probe["gate"] != "PASS":
            reasons.append("gate: " + "; ".join(probe["gate_offenders"]))
        bad = [f"{k}={n}" for k, n in probe["pins"].items() if n != 1]
        if bad:
            reasons.append("pins: " + ", ".join(bad))
    t = run([sys.executable, "grading/check_traps_fire.py"], clone)
    unfired = re.findall(r"^\s+(T\d+) \(trap \d+\): predicted", t.stdout, re.M)
    traps = f"traps exit {t.returncode}" + (f" ({','.join(unfired)} not as predicted)" if unfired else "")
    try:
        with open(os.path.join(clone, "warehouse", "build_meta.json")) as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        meta = {}
    passed = not reasons
    return passed, "; ".join(reasons) or "86/86, null guard, gate 49, P1-P5 = 1", traps, meta


def main():
    ap = argparse.ArgumentParser(description="Seed search of the phase 4 pre-registration.")
    ap.add_argument("--scratch", metavar="DIR")
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--last", type=int, default=50)
    ap.add_argument("--keep", action="store_true", help="keep the scratch clone")
    ap.add_argument("--check", metavar="CLONE", help="apply rule b to CLONE's built database")
    args = ap.parse_args()

    if args.check:
        passed, reason, traps, meta = rule_b(os.path.abspath(args.check))
        print(f"check | {'PASS' if passed else 'FAIL'} | {reason} | {traps} | "
              f"seed {meta.get('seed')} fingerprint {meta.get('content_fingerprint')}")
        return 0 if passed else 1

    if not 1 <= args.first <= args.last:
        print("seed_search: need 1 <= --first <= --last", file=sys.stderr)
        return 2
    scratch = os.path.abspath(args.scratch) if args.scratch else tempfile.mkdtemp(prefix="seed_search_")
    if os.path.realpath(scratch).startswith(os.path.realpath(ROOT) + os.sep):
        print("seed_search: the scratch folder must be outside the repository", file=sys.stderr)
        return 2
    if args.scratch:
        if os.path.exists(scratch):
            print(f"seed_search: {scratch} exists; give a new folder", file=sys.stderr)
            return 2
        os.makedirs(scratch)
    clone = os.path.join(scratch, "clone")
    c = subprocess.run(["git", "clone", "-q", ROOT, clone], capture_output=True, text=True)
    if c.returncode != 0:
        print(f"seed_search: git clone failed: {c.stderr.strip()}", file=sys.stderr)
        return 2
    head = run(["git", "rev-parse", "HEAD"], clone).stdout.strip()
    print(f"seed search: clone of {head}, anchor {ANCHOR}, seeds {args.first}..{args.last}")
    print("seed | result | reason | trap check (reported, not required) | content fingerprint")
    found = None
    try:
        for n in range(args.first, args.last + 1):
            b = run([sys.executable, "warehouse/build.py", "--as-of", ANCHOR, "--seed", str(n)], clone)
            if b.returncode != 0:
                print(f"{n} | FAIL | build exit {b.returncode}: "
                      f"{(b.stderr.strip().splitlines() or [''])[-1][:120]} | - | -")
                continue
            passed, reason, traps, meta = rule_b(clone)
            if meta.get("seed") != n or meta.get("anchor_date") != ANCHOR:
                passed, reason = False, f"sidecar says seed {meta.get('seed')} anchor {meta.get('anchor_date')}"
            print(f"{n} | {'PASS' if passed else 'FAIL'} | {reason} | {traps} | "
                  f"{meta.get('content_fingerprint')}", flush=True)
            if passed:
                found = n
                break
    finally:
        if not args.keep:
            shutil.rmtree(scratch, ignore_errors=True)
    if found is None:
        print(f"NO SEED PASSED in {args.first}..{args.last}")
        return 1
    print(f"ACCEPTED seed {found}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
