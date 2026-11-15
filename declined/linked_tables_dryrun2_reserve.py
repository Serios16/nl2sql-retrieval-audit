"""
declined/linked_tables_dryrun2_reserve.py — measure the three pre-registered C3 changes. No API call, $0.

  1. leaf-reach expansion ranking (adjacency, cost asc, bridge tiebreak)
  2. gate reduced to a budget-headroom check (NO_MATCH abandoned)
  3. reserve-for-expansion: base fill stops at BUDGET - RESERVE

Reports completeness in BOTH directions, because the reserve shrinks the base fill and can
drop a reference table C1 retrieved:

    newly complete    incomplete at C1, complete under the redesign
    newly incomplete  complete at C1, incomplete under the redesign
    net               the number the pre-registered >=3 criterion is applied to

The pass rate is not computed here. The run/no-run decision is made on completeness alone,
as pre-registered.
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
from declined import linked_tables_join_graph as fk                           # noqa: E402
from retrieval import freeze_manifest as freeze_mod                    # noqa: E402
from declined import linked_tables_decision_gate as gate_mod                        # noqa: E402
from retrieval import metrics as metrics_mod                  # noqa: E402
from retrieval import retriever as retr_mod                   # noqa: E402

ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
RESERVE = 1200          # pre-registered, ~2 median table blocks (median 598)
K = 5                   # C1's fused cap, unchanged


def build(r, adj, by_id, refs, reserve=RESERVE, k=K, leaf_reach=True):
    """Base fill to BUDGET-reserve, then expansion into the reserve."""
    out = {}
    cost_of = (lambda cid: by_id[cid]["gemini_est"]) if leaf_reach else None
    for qid in ANSWERABLE:
        q = gold_questions.PROSE[qid]["q"]
        fused = r.rrf(r.bm25_ranking(q), r.dense_ranking(q))
        base_cap = retr_mod.BUDGET - reserve
        base, total = [], retr_mod.PROMPT_OVERHEAD
        for cid in fused[:k]:
            c = by_id[cid]["gemini_est"]
            if base and total + c > base_cap:
                break
            base.append(cid)
            total += c
        gate = gate_mod.headroom_check(total, retr_mod.BUDGET, reserve)
        cands = gate_mod.expansion_candidates(base, adj, fused, cost_of=cost_of)
        added = []
        for cand, _adj_n, _cost, _br, _fr in cands:
            c = by_id[cand]["gemini_est"]
            if total + c > retr_mod.BUDGET:
                continue          # try the next, cheaper candidate — the reserve is a pool
            added.append(cand)
            total += c
        picked = base + added
        tables = {c for c in picked if not c.startswith("_")}
        out[qid] = {"base": base, "added": added, "chunks": picked, "total": total,
                    "gate": gate, "complete": refs[qid] <= tables,
                    "missing": sorted(refs[qid] - tables)}
    return out


def main():
    r = retr_mod.Retriever()
    edges, adj = fk.build_graph()
    by_id = {c["id"]: c for c in r.chunks}
    refs = metrics_mod.all_reference_sets({c["id"] for c in r.chunks
                                           if not c["id"].startswith("_")})
    c1 = freeze_mod.load("C1")
    c1_complete = {q for q in ANSWERABLE if c1["entries"][q]["reference_complete"]}

    new = build(r, adj, by_id, refs)
    now = {q for q in ANSWERABLE if new[q]["complete"]}

    gained = sorted(now - c1_complete)
    lost = sorted(c1_complete - now)
    net = len(gained) - len(lost)

    a = []
    p = a.append
    p("=" * 78)
    p("C3 REDESIGN — measured, no API call. Decision on completeness only.")
    p("=" * 78)
    p(f"  reserve {RESERVE}   base cap {retr_mod.BUDGET - RESERVE}   budget {retr_mod.BUDGET}"
      f"   k={K}   ranking: leaf-reach")
    p("")
    p(f"  reference-complete: C1 {len(c1_complete)}/49  ->  redesign {len(now)}/49")
    p(f"    newly complete   {len(gained):2}  {gained or '—'}")
    p(f"    newly INCOMPLETE {len(lost):2}  {lost or '—'}   (cost of the smaller base fill)")
    p(f"    net              {net:+d}")
    p("")
    crit = len(gained) >= 3
    p(f"  PRE-REGISTERED CRITERION: run iff >= 3 newly reference-complete")
    p(f"    newly complete = {len(gained)}  ->  {'RUN' if crit else 'NO RUN — C3 closes as a measured null'}")
    p("")
    tot = [new[q]["total"] for q in ANSWERABLE]
    nadd = [len(new[q]["added"]) for q in ANSWERABLE]
    p(f"  context: median {statistics.median(tot):.0f} tok  max {max(tot)}   "
      f"expansion added median {statistics.median(nadd):.0f} tables, max {max(nadd)}")
    p("")
    p("  PER QUESTION — the 16 that were incomplete at C1:")
    for q in [x for x in ANSWERABLE if x not in c1_complete]:
        e = new[q]
        mark = "COMPLETE" if e["complete"] else "still missing " + ", ".join(e["missing"])
        p(f"    {q}: {mark}")
        p(f"        added {e['added'] or '[]'}")
    if lost:
        p("")
        p("  REGRESSIONS — complete at C1, incomplete now (the reserve's cost):")
        for q in lost:
            p(f"    {q}: missing {', '.join(new[q]['missing'])}   base {len(new[q]['base'])} chunks")
    p("")
    need = [(q, t) for q in ANSWERABLE for t in sorted(refs[q]) if t in metrics_mod.UNDERDOCUMENTED]
    after = sum(1 for q, t in need if t in new[q]["chunks"])
    before = sum(1 for q, t in need if t in c1["entries"][q]["chunks"])
    lo, hi = _wilson(after, len(need))
    p(f"  DEGRADED SEVEN: {before}/{len(need)} -> {after}/{len(need)}   95% CI [{lo:.2f}, {hi:.2f}]")
    for q, t in need:
        was = t in c1["entries"][q]["chunks"]
        isn = t in new[q]["chunks"]
        p(f"    {q} -> {t:26} {'already' if was else ('RECOVERED' if isn else 'missed')}")
    text = "\n".join(a)
    with open(os.path.join(HERE, "linked_tables_dryrun2_reserve.json"), "w") as fh:
        json.dump({q: {k: v for k, v in new[q].items()} for q in new}, fh,
                  indent=1, sort_keys=True, default=list)
    return text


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
