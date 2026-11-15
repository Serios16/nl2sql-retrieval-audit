"""
configs/rerank_dryrun1_precheck.py — the C4 go/no-go measurement. No API call, $0.

A cross-encoder reorders fusion's returns; it does not search. So whether C4 can help is a
property of fusion's OUTPUT, measurable before any C4 code exists: for every reference table
budget-fill did not admit, where does fusion rank it?

Criterion pre-registered in docs/build_map.md before this ran:
    C4 is planned only if >= 5 missed reference tables sit within fusion's top-15.
Below that, C4 closes as a measured null — a reranker cannot admit what the candidate list
does not contain.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402
from retrieval import freeze_manifest as freeze_mod                    # noqa: E402
from retrieval import metrics as metrics_mod                  # noqa: E402
from retrieval import retriever as retr_mod                   # noqa: E402

TOP_N = 15          # the pre-registered window
CRITERION = 5


def main():
    r = retr_mod.Retriever()
    refs = metrics_mod.all_reference_sets({c["id"] for c in r.chunks
                                           if not c["id"].startswith("_")})
    c1 = freeze_mod.load("C1")
    n_tables = len([c for c in r.chunks if not c["id"].startswith("_")])

    rows = []
    for qid in metrics_mod.ANSWERABLE:
        e = c1["entries"][qid]
        missed = e["missed_reference_tables"] or []
        if not missed:
            continue
        q = gold_questions.PROSE[qid]["q"]
        b = [x for x in r.bm25_ranking(q) if not x.startswith("_")]
        d = [x for x in r.dense_ranking(q) if not x.startswith("_")]
        f = [x for x in r.rrf(r.bm25_ranking(q), r.dense_ranking(q))
             if not x.startswith("_")]
        for t in missed:
            rows.append({
                "qid": qid, "table": t,
                "fusion": f.index(t) + 1,
                "bm25": b.index(t) + 1,
                "dense": d.index(t) + 1,
                "degraded7": t in metrics_mod.UNDERDOCUMENTED,
            })

    inside = [x for x in rows if x["fusion"] <= TOP_N]
    a = []
    p = a.append
    p("=" * 78)
    p("C4 GO/NO-GO — is the missed table on the list a reranker would see?  ($0)")
    p("=" * 78)
    p(f"  fusion ranks over {n_tables} table chunks; window = top-{TOP_N}")
    p(f"  missed (question, table) pairs at C1: {len(rows)}")
    p("")
    p(f"  {'q':5} {'table':28} {'fusion':>6} {'bm25':>6} {'dense':>6}  in top-15?")
    for x in sorted(rows, key=lambda y: (y["fusion"], y["qid"])):
        mark = "YES" if x["fusion"] <= TOP_N else "no"
        seven = " *" if x["degraded7"] else ""
        p(f"  {x['qid']:5} {x['table']:28} {x['fusion']:>6} {x['bm25']:>6} "
          f"{x['dense']:>6}  {mark}{seven}")
    p("")
    p(f"  within fusion top-{TOP_N}: {len(inside)} of {len(rows)}")
    p(f"  CRITERION: plan C4 iff >= {CRITERION}  ->  "
      f"{'PLAN C4' if len(inside) >= CRITERION else 'NO — C4 closes as a measured null'}")
    p("")
    # the degraded seven specifically
    seven = [x for x in rows if x["degraded7"]]
    p(f"  degraded-seven misses: {len(seven)}")
    for x in seven:
        p(f"    {x['qid']} -> {x['table']:26} fusion {x['fusion']:>3}  "
          f"bm25 {x['bm25']:>3}  dense {x['dense']:>3}")
    p("")
    # does either single ranker do better than the fusion on the missed set?
    for name in ("fusion", "bm25", "dense"):
        n = sum(1 for x in rows if x[name] <= TOP_N)
        med = sorted(x[name] for x in rows)[len(rows) // 2]
        p(f"  {name:7} median rank of a missed table {med:>3}   within top-{TOP_N}: {n}/{len(rows)}")
    with open(os.path.join(HERE, "rerank_dryrun1_precheck.json"), "w") as fh:
        json.dump(rows, fh, indent=1, sort_keys=True)
    return "\n".join(a)


if __name__ == "__main__":
    print(main())
