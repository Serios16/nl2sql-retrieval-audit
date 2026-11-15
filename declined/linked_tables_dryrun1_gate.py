"""
declined/linked_tables_dryrun1_gate.py — C3 steps 2 and 3, no API call, $0.

2. Gate-only over all 55 from C1's frozen retrieval: label distribution, confusion matrix
   on the 6 held-out DECLINE questions, false-NO_MATCH on the 49 with reasons quoted.
3. Expansion over the reference-incomplete questions: recovered / not, added tokens, and —
   per UNRECOVERED table — WHICH HOP FAILED. Recovered pairs are reported separately and are
   never counted as failures; an earlier version of this split did, inflating RANKING from 7
   to 11.
     TOPOLOGY  no FK partner of the missing table was retrieved. One-hop expansion cannot
               reach it, and no ranking change fixes that.
     BUDGET    a partner WAS retrieved, but the block did not fit the remaining headroom.
     RANKING   a partner was retrieved AND there was room; other candidates out-ranked it.
               This is the expansion policy, not the corpus.
   The three are asserted to sum with the recovered count to the total missing.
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
DECLINES = [q for q, s in gold_questions.SPEC.items() if s["category"] == "DECLINE"]


def run():
    r = retr_mod.Retriever()
    edges, adj = fk.build_graph()
    by_id = {c["id"]: c for c in r.chunks}
    c1 = freeze_mod.load("C1")
    refs = metrics_mod.all_reference_sets({c["id"] for c in r.chunks
                                           if not c["id"].startswith("_")})

    # ---- signals over C1's frozen sets ----
    sig, fused = {}, {}
    for qid in orch.QUESTION_ORDER:
        q = gold_questions.PROSE[qid]["q"]
        e = c1["entries"][qid]
        fused[qid] = r.rrf(r.bm25_ranking(q), r.dense_ranking(q))
        sig[qid] = gate_mod.signals(q, r, adj, e["chunks"], fused[qid],
                                    budget_used=e["gemini_est_total"] / retr_mod.BUDGET)

    th = gate_mod.calibrate(sig, ANSWERABLE)
    labels = {qid: gate_mod.classify(sig[qid], th) for qid in orch.QUESTION_ORDER}

    out = []
    a = out.append
    a("=" * 78)
    a("C3 DRY RUN — gate + expansion, no API call")
    a("=" * 78)
    a(f"  graph: {len(edges)} declared edges, {sum(1 for e in edges if e[0]==e[2])} self-loops, "
      f"{len(adj)} tables")
    a(f"  thresholds (calibrated on {th['n_calibration']} answerable, DECLINE held out):")
    a(f"    theta_nm = {th['theta_nm']:.4f}  (p{th['nm_percentile']} of bm25_top)")
    a(f"    theta_ag = {th['theta_ag']:.4f}  (p{th['ag_percentile']} of ranker_agreement)")
    a("")

    # ---- step 2 ----
    dist = {}
    for qid in orch.QUESTION_ORDER:
        dist[labels[qid][0]] = dist.get(labels[qid][0], 0) + 1
    a("  [2] LABEL DISTRIBUTION over all 55:")
    for lab in (gate_mod.CAN_ANSWER, gate_mod.PARTIAL, gate_mod.NO_MATCH):
        a(f"      {lab:12} {dist.get(lab,0):3}")
    a("")
    a("  CONFUSION MATRIX on the 6 DECLINE questions (held out from calibration):")
    a(f"      {'q':5} {'gate label':12} correct?")
    tp = 0
    for qid in DECLINES:
        lab, why = labels[qid]
        ok = lab == gate_mod.NO_MATCH
        tp += ok
        a(f"      {qid:5} {lab:12} {'YES' if ok else 'no'}")
    a(f"      NO_MATCH recall on the 6: {tp}/6")
    a("")
    fnm = [q for q in ANSWERABLE if labels[q][0] == gate_mod.NO_MATCH]
    a(f"  FALSE NO_MATCH on the 49 answerable: {len(fnm)}")
    for q in fnm:
        a(f"      {q}: {labels[q][1]}")
    if not fnm:
        a("      none — the gate declines no answerable question")
    a("")

    # ---- step 3 ----
    a("  [3] EXPANSION over C1's reference-incomplete questions")
    incomplete = [q for q in ANSWERABLE if not c1["entries"][q]["reference_complete"]]
    a(f"      {len(incomplete)} questions: {' '.join(incomplete)}")
    a("")
    recovered_tables, topo, budget_bucket, ranking = [], [], [], []
    tot_missing = 0
    per_q = {}
    for qid in incomplete:
        e = c1["entries"][qid]
        base = list(e["chunks"])
        missing = set(e["missed_reference_tables"])
        tot_missing += len(missing)
        # "bridge" pinned: this script documents the ORIGINAL dry run, which used
        # bridge-first. The redesign's leaf-reach ordering is measured by linked_tables_dryrun2_reserve.py.
        cands = gate_mod.expansion_candidates(base, adj, fused[qid], order="bridge")
        # re-fill under the same hard-stop policy: base first, then candidates in order
        picked, total = [], retr_mod.PROMPT_OVERHEAD
        for cid in base + [c[0] for c in cands]:
            cost = by_id[cid]["gemini_est"]
            if picked and total + cost > retr_mod.BUDGET:
                break
            picked.append(cid)
            total += cost
        added = [c for c in picked if c not in base]
        got = missing & set(added)
        still = missing - set(picked)
        per_q[qid] = {"added": added, "added_tokens": total - e["gemini_est_total"],
                      "recovered": sorted(got), "still_missing": sorted(still),
                      "now_complete": not still}
        recovered_tables += sorted(got)
        cand_names = {c[0] for c in cands}
        cost_of = {c[0]: by_id[c[0]]["gemini_est"] for c in cands}
        headroom = retr_mod.BUDGET - e["gemini_est_total"]
        for t in sorted(still):
            partners = adj.get(t, set())
            retrieved_partners = partners & set(base)
            if not retrieved_partners:
                topo.append((qid, t, sorted(partners)))
            elif cost_of.get(t, 10**6) > headroom:
                budget_bucket.append((qid, t, cost_of.get(t), headroom))
            else:
                ranking.append((qid, t, cost_of.get(t), headroom,
                                [c[0] for c in cands].index(t) if t in cand_names else None))
        a(f"      {qid}: {'COMPLETE' if not still else 'still missing ' + ', '.join(sorted(still))}"
          f"   added {added or '[]'}  (+{per_q[qid]['added_tokens']} tok)")
    a("")
    now_complete = sum(1 for q in incomplete if per_q[q]["now_complete"])
    a(f"      recovered to complete: {now_complete}/{len(incomplete)}")
    adds = [per_q[q]["added_tokens"] for q in incomplete]
    a(f"      added tokens: median {statistics.median(adds):.0f}  max {max(adds)}")
    a("")
    nun = len(topo) + len(budget_bucket) + len(ranking)
    a(f"  WHICH HOP FAILED — over the {nun} UNRECOVERED pairs. The {len(recovered_tables)} "
      f"recovered pairs are stated separately above and are NOT failures.")
    a(f"      TOPOLOGY ({len(topo)}): no FK partner of the missing table was retrieved.")
    a("               One-hop expansion cannot reach these; no ranking change fixes it.")
    for qid, t, partners in topo:
        a(f"        {qid} needs {t:26} degree {len(partners)}  partners {partners}")
    a(f"      BUDGET ({len(budget_bucket)}): partner retrieved, but no room for the block.")
    for qid, t, cost, head in budget_bucket:
        a(f"        {qid} needs {t:26} cost {cost:>5}  headroom {head:>5}")
    a(f"      RANKING ({len(ranking)}): partner retrieved, room existed, out-ranked.")
    a("               This is the expansion policy, not the corpus. C3 could fix these.")
    for qid, t, cost, head, rank in ranking:
        a(f"        {qid} needs {t:26} cost {cost:>5}  headroom {head:>5}  cand-rank {rank}")
    assert nun + len(recovered_tables) == tot_missing, (
        f"buckets {nun} + recovered {len(recovered_tables)} != missing {tot_missing}")
    a("")

    # ---- the degraded seven, with the interval ----
    a("  DEGRADED SEVEN — before/after expansion (measured caveat: exercised on 3 tables")
    a("  across 6 questions, so report the count and the interval, not a bare percentage):")
    need = [(q, t) for q in ANSWERABLE for t in sorted(refs[q]) if t in metrics_mod.UNDERDOCUMENTED]
    before = sum(1 for q, t in need if t in c1["entries"][q]["chunks"])
    after = 0
    for q, t in need:
        e = c1["entries"][q]
        if t in e["chunks"]:
            after += 1
            continue
        if q in per_q and t in per_q[q]["recovered"]:
            after += 1
    n = len(need)
    lo, hi = _wilson(after, n)
    a(f"      (question, table) pairs needing one of the seven: {n}")
    a(f"      retrieved before expansion: {before}/{n}")
    a(f"      retrieved after expansion : {after}/{n}   95% CI [{lo:.2f}, {hi:.2f}]")
    a(f"      the interval spans {100*(hi-lo):.0f} points on n={n} — a point estimate here")
    a("      would be reporting noise as a result")
    for q, t in need:
        state = ("already" if t in c1["entries"][q]["chunks"]
                 else "recovered" if (q in per_q and t in per_q[q]["recovered"]) else "MISSED")
        a(f"        {q} -> {t:26} {state}")
    return "\n".join(out), {"thresholds": th, "labels": {k: v[0] for k, v in labels.items()},
                            "reasons": {k: v[1] for k, v in labels.items()},
                            "signals": {k: {kk: vv for kk, vv in s.items() if kk != "components"}
                                        for k, s in sig.items()},
                            "expansion": per_q}


def _wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    s = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return max(0.0, (c - s) / d), min(1.0, (c + s) / d)


if __name__ == "__main__":
    text, data = run()
    print(text)
    with open(os.path.join(HERE, "linked_tables_dryrun1_gate.json"), "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True, default=list)
