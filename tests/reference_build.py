"""
tests/reference_build.py — planted values in the reference build file.

warehouse/verify.py and freeze/tools/precondition.py take the reference seed, the reference
anchor and the fingerprints from warehouse/reference_build.json. Each case below writes a
planted copy of that file to a temporary folder and runs one of the two scripts against it, as
its own process. The tracked file is never written. What is tested is the exit status of that
process, and, for a planted case, that its output names the planted field: a script that failed
for another reason (no database, say) would not count.

What makes each case fail:
  control     the script exits non-zero on an unchanged copy (no database, a database that is
              not the reference build, or a script that now fails on a correct file).
  planted     the script exits 0, or exits non-zero without naming the planted field.

Needs the database built at the reference anchor. Opens it read-only.

Run: python3 tests/reference_build.py
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REFERENCE = os.path.join(ROOT, "warehouse", "reference_build.json")

# Each runs the script's own entry point with the path of the reference file replaced, and
# ends with the script's own exit status.
RUNNERS = {
    "verify.py": ("import sys; sys.path.insert(0, 'warehouse'); import verify; "
                  "verify.REFERENCE = sys.argv[1]; "
                  "verify.BUILD_META = sys.argv[2] if len(sys.argv) > 2 else verify.BUILD_META; "
                  "sys.exit(verify.run())"),
    "precondition.py": ("import sys; sys.path.insert(0, 'freeze/tools'); import precondition as p; "
                        "p.verify.REFERENCE = sys.argv[1]; p.main()"),
}

MISSING = object()


def with_seed(value):
    def plant(d):
        if value is MISSING:
            del d["seed"]
        else:
            d["seed"] = value
    return plant


def other_fingerprint(d):
    for e in d["fingerprints"]:
        fp = e["content_fingerprint"]
        e["content_fingerprint"] = ("0" if fp[0] != "0" else "1") + fp[1:]


def other_anchor(d):
    d["reference_anchor"] = "2026-07-25"


# (label, plant, {script: words the output must contain, all of them})
SEED = {"verify.py": ("FINGERPRINT: FAIL", "seed"), "precondition.py": ("[FAIL]", "seed")}
CASES = [
    ("the seed is another integer", with_seed(20260724), SEED),
    ("the seed is a string of the right digits", with_seed("20260723"), SEED),
    ("the seed is a float of the right value", with_seed(20260723.0), SEED),
    ("the seed is true", with_seed(True), SEED),
    ("the seed is null", with_seed(None), SEED),
    ("the seed key is missing", with_seed(MISSING), SEED),
    ("one character of every fingerprint differs", other_fingerprint,
     {"verify.py": ("FINGERPRINT: FAIL",), "precondition.py": ("[FAIL] recomputed ==",)}),
    # verify.py is not asked here: at another reference anchor it reports that the comparison
    # does not apply, and exits 0. precondition.py is the script that holds the anchor.
    ("the reference anchor is another date", other_anchor,
     {"precondition.py": ("[FAIL] build_anchor() ==",)}),
]

FAILURES = []


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{': ' + detail if detail else ''}")


def run(script, path, *more):
    p = subprocess.run([sys.executable, "-c", RUNNERS[script], path, *more], cwd=ROOT,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def main():
    print("reference build file: planted values")
    with open(REFERENCE) as fh:
        tracked_text = fh.read()
    good = json.loads(tracked_text)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "reference_build.json")

        with open(path, "w") as fh:
            fh.write(tracked_text)
        for script in RUNNERS:
            code, _ = run(script, path)
            check(f"control: {script} exits 0 on an unchanged copy", code == 0, f"exit {code}")

        for label, plant, scripts in CASES:
            d = copy.deepcopy(good)
            plant(d)
            with open(path, "w") as fh:
                json.dump(d, fh)
            for script, words in scripts.items():
                code, out = run(script, path)
                absent = [w for w in words if w not in out]
                check(f"{script} fails when {label}", code == 1 and not absent,
                      f"exit {code}" + (f", output lacks {absent}" if absent else ""))

        # A database built with another seed, told by its sidecar. With a correct reference
        # file verify.py still says the comparison does not apply and exits 0 (fails if the
        # seed check now refuses every other seed). With a wrong reference seed it must fail
        # even there, where the recorded fingerprint cannot show the contradiction.
        with open(os.path.join(ROOT, "warehouse", "build_meta.json")) as fh:
            sidecar = dict(json.load(fh), seed=45)
        other = os.path.join(tmp, "build_meta.json")
        with open(other, "w") as fh:
            json.dump(sidecar, fh)
        with open(path, "w") as fh:
            fh.write(tracked_text)
        code, out = run("verify.py", path, other)
        check("control: verify.py exits 0 for a sidecar of seed 45 and an unchanged copy",
              code == 0 and "comparison N/A at this seed" in out, f"exit {code}")
        with open(path, "w") as fh:
            json.dump(dict(good, seed=45), fh)
        code, out = run("verify.py", path, other)
        check("verify.py fails when the sidecar and the file both say seed 45",
              code == 1 and "FINGERPRINT: FAIL" in out and "seed" in out, f"exit {code}")

        os.remove(path)
        for script in RUNNERS:
            code, out = run(script, path)
            named = "reference_build.json" in out and "missing" in out
            check(f"{script} fails when the file is missing", code == 1 and named,
                  f"exit {code}" + ("" if named else ", output does not say the file is missing"))

    with open(REFERENCE) as fh:
        check("the tracked file was not written", fh.read() == tracked_text)
    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
