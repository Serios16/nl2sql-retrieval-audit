"""
declined/linked_tables_decision_gate.py — the structural sufficiency gate.

CAN_ANSWER / PARTIAL / NO_MATCH from retrieval structure ONLY. It never sees model output,
never parses a refusal, and never reads the question's category or its reference tables.

That constraint is measured, not stylistic (docs/build_map.md, "The gate constraint"): at C1
the refusal SIGNAL was directionally valid — 43.8% on reference-incomplete against 10.9% on
complete — while the refusal TEXT was fabricated on both sides. T08 invented a dependency on
`field_representative` it did not have; B01 described the contents of `trade_party`, a table
it was never shown. A gate reading explanations inherits that; a gate reading structure
inherits only retrieval's own error, which is separately measured.

Thresholds are calibrated on the ANSWERABLE questions' signal distributions only. The six
DECLINE questions are held out entirely, so the confusion matrix against them is a test and
not a fit. One shot: a poor matrix is the finding, not a cue to iterate. v4 is the standing
measurement of what tuning a decline path against a single metric costs.
"""
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from retrieval import bm25 as bm25_mod                        # noqa: E402
from declined import linked_tables_join_graph as fk                           # noqa: E402

CAN_ANSWER, PARTIAL, NO_MATCH = "CAN_ANSWER", "PARTIAL", "NO_MATCH"

# Percentiles used to calibrate, fixed before any measurement was taken.
NM_PERCENTILE = 5      # bm25_top below the 5th percentile of answerable questions
AG_PERCENTILE = 25     # ranker_agreement below the 25th percentile


def signals(question, retriever, adjacency, retrieved_ids, fused_ranking,
            budget_used=None):
    """Structure-only signals. `_preamble` and `_register` are excluded from every one:
    they are not tables, carry no FK edges, and must neither trigger nor suppress a label."""
    tables = [c for c in retrieved_ids if not c.startswith("_")]
    qtok = bm25_mod.tokenize(question)
    scores = dict(retriever.bm25.rank(qtok, retriever.ids))
    tbl_scores = sorted((scores[t] for t in retriever.ids if not t.startswith("_")),
                        reverse=True)
    b = retriever.bm25_ranking(question)
    d = retriever.dense_ranking(question)
    # top-5 TABLE chunks from each ranker; agreement is their Jaccard
    b_top = [x for x in b if not x.startswith("_")][:5]
    d_top = [x for x in d if not x.startswith("_")][:5]
    inter = len(set(b_top) & set(d_top))
    union = len(set(b_top) | set(d_top))
    comps = fk.components(tables, adjacency)
    return {
        "bm25_top": tbl_scores[0] if tbl_scores else 0.0,
        "bm25_mass": sum(tbl_scores[:3]),
        "ranker_agreement": inter / union if union else 0.0,
        "n_components": len(comps),
        "components": comps,
        "n_tables": len(tables),
        "budget_used": budget_used,
    }


def calibrate(sig_by_qid, answerable_ids):
    """Thresholds from the ANSWERABLE distributions only — the 6 DECLINE are held out."""
    tops = sorted(sig_by_qid[q]["bm25_top"] for q in answerable_ids)
    ags = sorted(sig_by_qid[q]["ranker_agreement"] for q in answerable_ids)

    def pct(xs, p):
        if not xs:
            return 0.0
        k = (len(xs) - 1) * p / 100.0
        lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
        return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)

    return {"theta_nm": pct(tops, NM_PERCENTILE),
            "theta_ag": pct(ags, AG_PERCENTILE),
            "nm_percentile": NM_PERCENTILE,
            "ag_percentile": AG_PERCENTILE,
            "calibrated_on": "answerable only; the 6 DECLINE questions are held out",
            "n_calibration": len(answerable_ids)}


def classify(sig, thresholds):
    """First match wins. Returns (label, reason)."""
    nm, ag = thresholds["theta_nm"], thresholds["theta_ag"]
    if sig["bm25_top"] < nm and sig["ranker_agreement"] < ag:
        return NO_MATCH, (f"no table block shares meaningful vocabulary "
                          f"(bm25_top {sig['bm25_top']:.2f} < {nm:.2f}) and the rankers "
                          f"disagree (agreement {sig['ranker_agreement']:.2f} < {ag:.2f})")
    if sig["n_components"] >= 2:
        return PARTIAL, (f"retrieved tables form {sig['n_components']} disconnected "
                         f"components — a join path is missing: {sig['components']}")
    if sig["ranker_agreement"] < ag:
        return PARTIAL, (f"rankers disagree (agreement {sig['ranker_agreement']:.2f} < "
                         f"{ag:.2f}); the set is uncertain")
    return CAN_ANSWER, (f"one connected component of {sig['n_tables']} tables, "
                        f"rankers agree ({sig['ranker_agreement']:.2f})")


def expansion_candidates(retrieved_ids, adjacency, fused_ranking, cost_of=None,
                         order="leaf_reach"):
    """FK-adjacent tables not already retrieved. Returns 5-tuples:
    (table, adjacency_count, cost, bridge_score, fused_rank).

    `order` selects the ranking, and BOTH are kept so each measurement reproduces the
    ordering it documents rather than whichever one is current:
      "bridge"     — bridge desc, adjacency desc, fused rank, id. The first design, measured
                     and rejected; linked_tables_dryrun1_gate.py pins this to reproduce its recorded table.
      "leaf_reach" — adjacency desc, cost asc, bridge desc, fused rank, id. The redesign.

    Bridge-first was measured and rejected. It ranks hubs highest, and hubs are exactly the
    tables lexical retrieval already finds; the tables it misses are peripheral (degree 1-2),
    thinly documented and small — `party_contact_permission` sat at candidate rank 16 with
    2,127 tokens of headroom. Adjacency count is evidence of relevance that does not require
    the candidate to be lexically findable, and cost-ascending maximises coverage per token
    under a hard budget. Bridge score still repairs disconnected sets, as a tiebreak.

    `cost_of` is injected so the ranking can be measured without importing the chunk store;
    without it the cost term is inert and the order degrades to adjacency-then-bridge.
    """
    tables = {c for c in retrieved_ids if not c.startswith("_")}
    comps = fk.components(tables, adjacency)
    rank_of = {c: i for i, c in enumerate(fused_ranking)}
    cands = {}
    for t in tables:
        for n in adjacency.get(t, ()):
            if n in tables:
                continue
            cands.setdefault(n, set()).add(t)
    out = []
    for cand, touching in cands.items():
        bridged = sum(1 for comp in comps if set(comp) & touching)
        cost = cost_of(cand) if cost_of else 0
        out.append((cand, len(touching), cost, bridged, rank_of.get(cand, 10**6)))
    if order == "bridge":
        out.sort(key=lambda x: (-x[3], -x[1], x[4], x[0]))
    elif order == "leaf_reach":
        out.sort(key=lambda x: (-x[1], x[2], -x[3], x[4], x[0]))
    else:
        raise ValueError(f"unknown order {order!r}")
    return out


def headroom_check(base_total, budget, reserve):
    """C3's remaining gate. NOT a sufficiency classifier — that was abandoned on measurement
    (0/6 recall on the held-out DECLINE questions, its one firing a false decline).

    Structural signals are table-grained; the DECLINE questions fail on column-grained
    absences, so no threshold over these signals can see them. This decides one thing: is
    there budget room to expand. Nothing is declined here and no question is refused by
    structure.
    """
    room = budget - base_total
    return {"room": room, "can_expand": room > 0, "reserve": reserve,
            "reason": f"{room} tokens available for expansion (reserve {reserve})"}
