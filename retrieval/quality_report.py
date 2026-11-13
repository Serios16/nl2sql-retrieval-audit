"""
eval/stage5/retrieval_report.py — retrieval quality, no LLM, $0.

The first result of stage 5. Measures reference-table recall and precision for BM25 alone,
dense alone, and RRF fusion, on all 49 answerable questions, against the reference table
sets extracted from the reference SQL (D18-hardened). Reports:

  - recall/precision at k = 3, 5, 8 per component, with per-question token cost at each k,
    against the 6,500 budget line — the decision is recall-inside-budget, not max recall
  - the budget-fill set (the actual C1 policy) as the primary row
  - the A2 breakout: BM25-only recall on the seven under-documented tables vs the rest
  - phrasing breakout: entity-flavoured vs activity-flavoured questions, recall on FACT
    tables specifically (venue vocabulary lives in trade_party, not visit_activity, so
    venue-phrased activity questions may retrieve the entity table and miss the fact table)
  - every missed reference table, by question, by name
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from core import gold_questions as gold_spec                                           # noqa: E402
from retrieval import chunks as chunks_mod                    # noqa: E402
from retrieval import metrics as metrics_mod                  # noqa: E402
from retrieval import retriever as retr_mod                   # noqa: E402

KS = (3, 5, 8)

# Fact tables, from warehouse/column_inventory.csv table_type — measured, not assumed.
def fact_tables():
    import csv
    facts = set()
    with open(os.path.join(ROOT, "warehouse", "column_inventory.csv")) as fh:
        for row in csv.DictReader(fh):
            if row["table_type"] == "fact":
                facts.add(row["table_name"])
    return facts


# Phrasing classifier: a question is ACTIVITY-flavoured if its reference reads any fact
# table AND its text names an activity; ENTITY-flavoured if its text names a venue/entity
# word. Lexicons are stated here so the classification is auditable; membership is printed.
ENTITY_WORDS = {"restaurant", "hotel", "bar", "wholesaler", "producer", "importer",
                "retailer", "chain", "group", "account", "customer", "venue"}
ACTIVITY_WORDS = {"visit", "visits", "visited", "pour", "poured", "tasting", "order",
                  "orders", "ordered", "invoice", "invoiced", "sold", "sales", "shipped",
                  "depletion", "depletions", "attended", "event", "emailed", "messaged"}


def classify(question_text):
    toks = set(question_text.lower().replace("?", " ").replace(",", " ").split())
    ent = bool(toks & ENTITY_WORDS)
    act = bool(toks & ACTIVITY_WORDS)
    if ent and act:
        return "entity+activity"
    if ent:
        return "entity"
    if act:
        return "activity"
    return "neither"


def evaluate(r, refs):
    """Per question: rankings from each component, metrics at each k and at budget-fill."""
    out = {}
    for qid in metrics_mod.ANSWERABLE:
        q = gold_spec.PROSE[qid]["q"]
        b = r.bm25_ranking(q)
        d = r.dense_ranking(q)
        f = r.rrf(b, d)
        picked, total = r.budget_fill(f)
        row = {"bm25": b, "dense": d, "fused": f,
               "budget_set": picked, "budget_tokens": total,
               "register_retrieved": chunks_mod.REGISTER_ID in picked,
               "phrasing": classify(q)}
        for name, ranking in (("bm25", b), ("dense", d), ("fused", f)):
            for k in KS:
                top = ranking[:k]
                m = metrics_mod.recall_precision(top, refs[qid])
                m["tokens"] = sum(r.by_id[c]["gemini_est"] for c in top) + retr_mod.PROMPT_OVERHEAD
                row[f"{name}@{k}"] = m
        row["budget_metrics"] = metrics_mod.recall_precision(picked, refs[qid])
        out[qid] = row
    return out


def render(res, refs, r):
    a = []
    n = len(res)
    facts = fact_tables()

    def agg(key):
        strict = sum(res[q][key]["strict"] for q in res)
        trec = statistics.mean(res[q][key]["table_recall"] for q in res)
        prec = statistics.mean(res[q][key]["precision"] for q in res)
        toks = [res[q][key]["tokens"] for q in res] if "tokens" in res[next(iter(res))][key] else None
        return strict, trec, prec, toks

    a.append("=" * 78)
    a.append(f"STAGE 5 — retrieval quality, no LLM ($0)   chunks=42   budget=6,500 (hard stop)")
    a.append("=" * 78)
    a.append(f"  questions: {n} answerable   reference sets from reference SQL (D18-checked)")
    a.append("")
    a.append("  PRIMARY — the C1 policy (RRF fused, budget-fill, hard stop):")
    strict = sum(res[q]["budget_metrics"]["strict"] for q in res)
    trec = statistics.mean(res[q]["budget_metrics"]["table_recall"] for q in res)
    prec = statistics.mean(res[q]["budget_metrics"]["precision"] for q in res)
    bt = [res[q]["budget_tokens"] for q in res]
    nsets = [len(res[q]["budget_set"]) for q in res]
    reg = sum(res[q]["register_retrieved"] for q in res)
    a.append(f"    strict recall (all ref tables present)  {strict}/{n}")
    a.append(f"    table recall {trec:.3f}   precision {prec:.3f}")
    a.append(f"    context tokens: median {statistics.median(bt):.0f}  min {min(bt)}  max {max(bt)}"
             f"   chunks/question: median {statistics.median(nsets):.0f} ({min(nsets)}-{max(nsets)})")
    a.append(f"    register retrieved: {reg}/{n} answerable"
             f"   (policy: ranked as any chunk, flag recorded per run)")
    a.append("")
    a.append("  COMPONENTS at fixed k — recall/precision, with token cost vs the budget line:")
    a.append(f"    {'':14}{'strict':>9} {'t-recall':>9} {'precision':>10}"
             f" {'tok med':>8} {'tok max':>8}  vs 6,500")
    for name in ("bm25", "dense", "fused"):
        for k in KS:
            s, t, p, toks = agg(f"{name}@{k}")
            over = sum(1 for x in toks if x > retr_mod.BUDGET)
            a.append(f"    {name+'@'+str(k):14}{s:>6}/{n} {t:>9.3f} {p:>10.3f}"
                     f" {statistics.median(toks):>8.0f} {max(toks):>8}"
                     f"  {'%d over budget' % over if over else 'all inside'}")
        a.append("")

    # A2 breakout — BM25 only, before any dense or fusion component
    a.append("  A2 — the seven under-documented tables, BM25 ONLY (lexical reachability):")
    touch7 = [q for q in res if set(refs[q]) & metrics_mod.UNDERDOCUMENTED]
    other = [q for q in res if q not in touch7]
    for label, qs in (("questions touching the 7", touch7), ("other questions", other)):
        if not qs:
            continue
        # recall restricted to the relevant table subset
        def sub_recall(qids, subset_only):
            got, tot = 0, 0
            for q in qids:
                want = set(refs[q]) & metrics_mod.UNDERDOCUMENTED if subset_only else set(refs[q])
                if not want:
                    continue
                top = set(res[q]["bm25"][:8])
                got += len(want & top)
                tot += len(want)
            return got, tot
        g, t = sub_recall(qs, subset_only=(label.startswith("questions")))
        a.append(f"    {label:28} n={len(qs):2}  bm25@8 recall on "
                 f"{'the 7' if label.startswith('questions') else 'their tables'}: {g}/{t}"
                 f" = {g/t:.3f}" if t else f"    {label}: n/a")
    # per-table view of the seven
    a.append("    per-table (bm25@8, over questions whose reference needs it):")
    for tbl in sorted(metrics_mod.UNDERDOCUMENTED):
        qs = [q for q in res if tbl in refs[q]]
        if not qs:
            a.append(f"      {tbl:28} needed by 0 questions")
            continue
        hit = sum(tbl in res[q]["bm25"][:8] for q in qs)
        a.append(f"      {tbl:28} needed by {len(qs):2}  found {hit}/{len(qs)}")
    a.append("")

    # Phrasing breakout — recall on FACT tables specifically
    a.append("  PHRASING — recall on FACT tables (fused, budget set). Venue vocabulary lives")
    a.append("  in trade_party, not visit_activity; classification lexicons in this file:")
    groups = {}
    for q in res:
        groups.setdefault(res[q]["phrasing"], []).append(q)
    for label in ("entity", "activity", "entity+activity", "neither"):
        qs = groups.get(label, [])
        got, tot = 0, 0
        for q in qs:
            want = set(refs[q]) & facts
            top = set(res[q]["budget_set"])
            got += len(want & top)
            tot += len(want)
        rate = f"{got}/{tot} = {got/tot:.3f}" if tot else "no fact tables needed"
        a.append(f"    {label:16} n={len(qs):2}  fact-table recall: {rate}")
        a.append(f"      {' '.join(sorted(qs))}")
    a.append("")

    # every miss, by name
    a.append("  MISSES (fused, budget set) — every reference table not retrieved:")
    any_miss = False
    for q in sorted(res):
        m = res[q]["budget_metrics"]["missed"]
        if m:
            any_miss = True
            a.append(f"    {q}: {', '.join(m)}")
    if not any_miss:
        a.append("    none — every reference table retrieved for all 49")
    return "\n".join(a)


def main():
    r = retr_mod.Retriever()
    valid = {c["id"] for c in r.chunks if not c["id"].startswith("_")}
    refs = metrics_mod.all_reference_sets(valid)
    res = evaluate(r, refs)
    print(render(res, refs, r))
    out = os.path.join(HERE, "manifests")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "quality_report.json"), "w") as fh:
        json.dump({q: {k: v for k, v in res[q].items() if not k.startswith(("bm25@", "dense@", "fused@"))}
                   for q in res}, fh, indent=1, default=list)


if __name__ == "__main__":
    main()
