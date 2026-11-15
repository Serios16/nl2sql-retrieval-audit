"""
reports/by_reference_completeness.py — the C1/C2 generation report.

pass_rates.py owns the C0-comparable figures (pass rate, false refusals, fingerprint guard).
This adds what stage 5 is actually judged on:

  - pass rate CONDITIONED on reference_complete. A fail with incomplete references is a
    retrieval miss; a fail with complete references is a generation failure. Pooling them
    would blur the one distinction stage 5 exists to measure.
  - the falsifier, checked by name against the 13 zero-pass and 5 borderline ids
  - deltas over BOTH denominators: 49, and the contested 16 that can actually move
  - register-retrieved rate, order-hash equality with the baseline, cost
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                    # noqa: E402
from retrieval import freeze_manifest                                  # noqa: E402

ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
THE_13 = "R03 T02 T08 T12 T18 T20 T21 T26 T31 T33 T37 T38 T40".split()
BORDERLINE_5 = "T01 T06 T11 T22 T39".split()
CONTESTED_16 = ("B06 B08 T03 T05 T09 T10 T14 T15 T17 T19 T23 T25 T29 T34 T35 T36").split()
THE_18 = THE_13 + BORDERLINE_5
C0_RATE, C0_MEAN = 0.486, 23.80
C0_CONTESTED = None   # computed from the v3 log so the comparison is measured, not quoted


def per_question_counts(records, runs):
    out = {}
    graded = {}
    for i in runs:
        res = orch.grade_run(records, i, "A", persist=False, partial=False)["results"]
        graded[i] = {x["question_id"]: x["outcome"] for x in res}
    for q in ANSWERABLE:
        out[q] = sum(graded[i].get(q) == "PASS" for i in runs)
    return out, graded


def main(log_path, config_id):
    records = orch.load_records(log_path)
    runs = sorted({r["run_index"] for r in records})
    counts, graded = per_question_counts(records, runs)

    v3 = orch.load_records(os.path.join(ROOT, "runs", "generation", "C0_raw_v3.jsonl"))
    v3_counts, _ = per_question_counts(v3, sorted({r["run_index"] for r in v3}))

    man = freeze_manifest.load(config_id)
    complete = {q: man["entries"][q]["reference_complete"] for q in ANSWERABLE}
    reg = {q: man["entries"][q]["register_retrieved"] for q in ANSWERABLE}

    a = []
    a.append("=" * 78)
    a.append(f"STAGE 5 — {config_id} generation, {len(records)} records, {len(runs)} runs")
    a.append("=" * 78)
    hashes = {r.get("question_order_hash") for r in records}
    a.append(f"  order hash {hashes} == baseline 6146ae72add9: "
             f"{hashes == {'6146ae72add9'}}")
    a.append(f"  manifest sha {sorted({r.get('retrieval_manifest_sha') for r in records})}"
             f"   k={man['k']}  budget={man['budget']}")
    ctx = [r.get("context_gemini_est") for r in records if r.get("context_gemini_est")]
    pt = [r["prompt_tokens"] for r in records if r.get("prompt_tokens")]
    # the same sum over the C0 v3 log, computed here and not quoted
    c0_total = sum(r["prompt_tokens"] for r in v3 if r.get("prompt_tokens"))
    a.append(f"  context gemini-est: median {statistics.median(ctx):.0f}  max {max(ctx)}")
    a.append(f"  prompt_tokens actual: median {statistics.median(pt):.0f}  "
             f"total {sum(pt):,}  (C0 total {c0_total:,})")
    a.append("")

    per_run = [sum(graded[i].get(q) == "PASS" for q in ANSWERABLE) for i in runs]
    mean = statistics.mean(per_run)
    a.append(f"  ACCURACY over 49:  {per_run}  mean {mean:.2f} = {100*mean/49:.1f}%")
    a.append(f"    C0 baseline      [22, 23, 24, 25, 25]  mean 23.80 = 48.6%")
    a.append(f"    delta            {100*mean/49 - 48.6:+.1f} points")
    cont_mean = statistics.mean(
        [sum(graded[i].get(q) == "PASS" for q in CONTESTED_16) for i in runs])
    v3_cont = statistics.mean([1 if v3_counts[q] >= 3 else 0 for q in CONTESTED_16]) * 16
    a.append(f"  ACCURACY over the contested 16: mean {cont_mean:.2f} = "
             f"{100*cont_mean/16:.1f}%   (C0 majority-pass on the 16: {v3_cont:.0f}/16)")
    a.append("")

    # the conditioning that stage 5 exists to do
    a.append("  CONDITIONED ON reference_complete (the retrieval-miss / generation-failure split):")
    for label, want in (("complete", True), ("incomplete", False)):
        qs = [q for q in ANSWERABLE if complete[q] is want]
        p = [sum(graded[i].get(q) == "PASS" for q in qs) for i in runs]
        m = statistics.mean(p) if qs else 0
        v3m = statistics.mean([v3_counts[q] for q in qs]) if qs else 0
        a.append(f"    refs {label:10} n={len(qs):2}  {config_id} mean {m:5.2f}/{len(qs)} = "
                 f"{100*m/len(qs):5.1f}%   C0 same set {v3m*len(qs)/len(qs):.2f} avg pass/5 "
                 f"({100*v3m/5:.1f}%)")
    inc = [q for q in ANSWERABLE if complete[q] is False]
    passed_anyway = [q for q in inc if counts[q] >= 3]
    a.append(f"    PASSED DESPITE incomplete references: {passed_anyway or 'none'}")
    if passed_anyway:
        a.append("      -> the model answered without its reference tables. Read these; do not")
        a.append("         celebrate them. Either the reference set is wider than the question")
        a.append("         needs, or the answer is right by a route the reference does not take.")
    a.append("")

    # falsifier, by name
    a.append("  FALSIFIER (docs/build_map.md — stated over the 18, checked by name):")
    maj18 = [q for q in THE_18 if counts[q] >= 3]
    maj13 = [q for q in THE_13 if counts[q] >= 3]
    a.append(f"    clause 1 — >=3 of the 18 at majority-pass: {len(maj18)} -> {maj18 or 'none'}"
             f"   {'DISPROVED' if len(maj18) >= 3 else 'not fired'}")
    a.append(f"    clause 2 — any of the 13 zero-pass at majority: {maj13 or 'none'}"
             f"   {'DISPROVED' if maj13 else 'not fired'}")
    a.append(f"    the 13:  " + "  ".join(f"{q} {counts[q]}/5" for q in THE_13))
    a.append(f"    borderline 5: " + "  ".join(
        f"{q} {counts[q]}/5 (C0 {v3_counts[q]}/5)" for q in BORDERLINE_5))
    a.append("")

    fr = [(q, i) for q in ANSWERABLE for i in runs
          if graded[i].get(q) == "DECLINE_INCORRECT"]
    a.append(f"  FALSE REFUSALS: {len(fr)} of {len(ANSWERABLE)*len(runs)}   "
             f"(C0 v3 baseline 0 of 245; v4 worst case 128)")
    if fr:
        a.append(f"    questions: {sorted({q for q, _ in fr})}")
    a.append(f"  REGISTER retrieved: {sum(1 for q in ANSWERABLE if reg[q])}/49 answerable")
    a.append("")

    a.append("  MOVED vs C0 (majority-pass flips, both directions):")
    gained = [q for q in ANSWERABLE if counts[q] >= 3 > v3_counts[q]]
    lost = [q for q in ANSWERABLE if v3_counts[q] >= 3 > counts[q]]
    a.append(f"    gained: {gained or 'none'}")
    a.append(f"    lost:   {lost or 'none'}")
    for q in lost:
        a.append(f"      {q}: refs_complete={complete[q]}"
                 f"{'  <- retrieval miss' if complete[q] is False else '  <- generation failure'}")
    return "\n".join(a)


if __name__ == "__main__":
    cfg = sys.argv[2] if len(sys.argv) > 2 else "C1"
    print(main(sys.argv[1], cfg))
