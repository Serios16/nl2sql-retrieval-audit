"""
eval/stage5/c4_measure.py — C4's $0 report. No API call.

Reports against the criterion pre-registered in docs/build_map.md BEFORE this ran:
    run generation iff completeness >= 38/49.

The degraded-seven line always carries its n inline — the metric is exercised on 3 tables
across 6 questions and its interval spans ~59 points, so a bare fraction would read as a
result when it is noise.
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from core import gold_questions as gold_spec                                           # noqa: E402
from retrieval import freeze_manifest as freeze_mod                    # noqa: E402
from retrieval import metrics as metrics_mod                  # noqa: E402
from retrieval import retriever as retr_mod                   # noqa: E402

CRITERION = 38
CEILING = 46
UNREACHABLE = [("T04", "product_sku"), ("T11", "territory_assignment_current"),
               ("T40", "party_contact_permission")]


def main():
    r = retr_mod.Retriever()
    refs = metrics_mod.all_reference_sets({c["id"] for c in r.chunks
                                           if not c["id"].startswith("_")})
    c1 = freeze_mod.load("C1")
    c4 = freeze_mod.load("C4")
    ANS = metrics_mod.ANSWERABLE

    c1_complete = {q for q in ANS if c1["entries"][q]["reference_complete"]}
    c4_complete = {q for q in ANS if c4["entries"][q]["reference_complete"]}
    gained, lost = sorted(c4_complete - c1_complete), sorted(c1_complete - c4_complete)

    a = []
    p = a.append
    p("=" * 78)
    p("C4 — cross-encoder rerank, measured. No API call. ($0)")
    p("=" * 78)
    p(f"  cross-encoder {c4.get('cross_encoder')}   union top-{c4.get('union_top_k_each')} each")
    p(f"  order hash {c4['question_order_hash']}   budget {c4['budget']}   hard stop")
    p("")
    p(f"  COMPLETENESS: C1 {len(c1_complete)}/49  ->  C4 {len(c4_complete)}/49"
      f"   (ceiling {CEILING}, 3 pairs unreachable by construction)")
    p(f"    gained {len(gained):2}  {gained or '—'}")
    p(f"    lost   {len(lost):2}  {lost or '—'}")
    p("")
    met = len(c4_complete) >= CRITERION
    p(f"  PRE-REGISTERED CRITERION: run generation iff completeness >= {CRITERION}/49")
    p(f"    measured {len(c4_complete)}/49  ->  "
      f"{'RUN' if met else 'NO RUN — C4 closes as measured, no generation call'}")
    p("")
    # the 30 C1-missed pairs, with the reranker's position
    p("  THE 30 C1-MISSED PAIRS — where the reranker put each, and did it enter budget:")
    p(f"    {'q':5} {'table':28} {'rerank':>6} {'inC4?':>6}  note")
    rows = []
    for qid in ANS:
        for t in (c1["entries"][qid]["missed_reference_tables"] or []):
            e4 = c4["entries"][qid]
            order = e4.get("fused_top") or []
            pos = (order.index(t) + 1) if t in order else None
            inb = t in e4["chunks"]
            unreach = (qid, t) in UNREACHABLE
            rows.append((qid, t, pos, inb, unreach))
    for qid, t, pos, inb, unreach in sorted(rows, key=lambda x: (x[2] is None, x[2] or 99, x[0])):
        note = "unreachable — absent from the union" if unreach else ""
        p(f"    {qid:5} {t:28} {str(pos or '-'):>6} {'YES' if inb else 'no':>6}  {note}")
    entered = sum(1 for _, _, _, inb, _ in rows if inb)
    p(f"    entered budget: {entered} of {len(rows)}")
    p("")
    toks = [c4["entries"][q]["gemini_est_total"] for q in ANS]
    n_ch = [len(c4["entries"][q]["chunks"]) for q in ANS]
    reg = sum(c4["entries"][q]["register_retrieved"] for q in ANS)
    p(f"  context: median {statistics.median(toks):.0f} tok  max {max(toks)}   "
      f"chunks median {statistics.median(n_ch):.0f}   register {reg}/49")
    p("")
    need = [(q, t) for q in ANS for t in sorted(refs[q]) if t in metrics_modUNDER()]
    before = sum(1 for q, t in need if t in c1["entries"][q]["chunks"])
    after = sum(1 for q, t in need if t in c4["entries"][q]["chunks"])
    lo, hi = _wilson(after, len(need))
    p(f"  DEGRADED SEVEN: {before}/{len(need)} -> {after}/{len(need)} pairs "
      f"(n={len(need)} pairs, 3 tables across 6 questions), 95% CI [{lo:.2f}, {hi:.2f}]")
    for q, t in need:
        was, isn = t in c1["entries"][q]["chunks"], t in c4["entries"][q]["chunks"]
        p(f"    {q} -> {t:26} {'already' if was else ('RECOVERED' if isn else 'missed')}")
    return "\n".join(a)


def metrics_modUNDER():
    return metrics_mod.UNDERDOCUMENTED


def _wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    pp = k / n
    d = 1 + z * z / n
    c = pp + z * z / (2 * n)
    s = z * ((pp * (1 - pp) / n + z * z / (4 * n * n)) ** 0.5)
    return max(0.0, (c - s) / d), min(1.0, (c + s) / d)


if __name__ == "__main__":
    print(main())
