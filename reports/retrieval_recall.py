"""
reports/retrieval_recall.py — retrieval recall measured on its own, with no model call.

The plan is docs/predictions/retrieval_recall.md, committed before this script existed. Writes
reports/retrieval_recall.md and reports/retrieval_recall.json.

1a  per saved manifest: questions with every needed table, share of needed tables.
1b  C4's selection rule at budgets 6,500 / 8,000 / 10,000 / 13,000 / 16,000 and with no budget.
    Gate: at 6,500 every entry must equal retrieval/manifests/C4.json.
1c  for each question C4 misses at 6,500, the cause of each missed table.
1d  the dense model's input limit, and 1b again with a windowed dense variant.

The windowed variant is a subclass of the published Retriever defined in this file, used only
here and only when --dense-variant is "windowed" (the default). retrieval/retriever.py, the
configs and the manifests are read, never written.

    python3 reports/retrieval_recall.py                         everything; writes the report
    python3 reports/retrieval_recall.py --dense-variant none    1a to 1c only; writes nothing

Exit 0: report written (or, with none, all steps ran). Exit 1: a stop rule of the plan fired
(1a differs from the expected counts, or the gate failed); nothing is written.
"""
import argparse
import hashlib
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402

MANIFEST_DIR = os.path.join(ROOT, "retrieval", "manifests")
SETUPS = ["C1", "C2", "C4", "C4R", "C5a", "C5b", "C5n", "C6"]
BUDGETS = [6500, 8000, 10000, 13000, 16000, None]           # None: no budget
GATE_BUDGET = 6500
OUT_MD = os.path.join(HERE, "retrieval_recall.md")
OUT_JSON = os.path.join(HERE, "retrieval_recall.json")

# The plan's stop rule for 1a: the project lead's own count, written before measurement.
EXPECTED_1A = {"C1": 33, "C2": 36, "C4": 38, "C4R": 34, "C5a": 34, "C5b": 38, "C5n": 38,
               "C6": 38}
EXPECTED_C4_TABLES = (57, 79)

QUESTION_ORDER = list(gold_questions.SPEC)
ANSWERABLE = [q for q in QUESTION_ORDER if gold_questions.SPEC[q]["category"] != "DECLINE"]
HEADER_PREFIXES = ("## ", "**Grain", "**Description")


# ---------------------------------------------------------------- pure helpers (tested)

def question_order_hash(order):
    return hashlib.sha256("\n".join(order).encode()).hexdigest()[:12]


def recall_counts(chunks_by_q, refs_by_q, qids):
    """(questions with every needed table, needed tables retrieved, needed tables)."""
    complete = got = need = 0
    for q in qids:
        ref = set(refs_by_q[q])
        tables = {c for c in chunks_by_q[q] if not c.startswith("_")}
        complete += ref <= tables
        got += len(ref & tables)
        need += len(ref)
    return complete, got, need


def fill(order, cost, budget, overhead):
    """C4's fill: in order, hard stop at the first chunk that doesn't fit; the first chunk
    always enters. budget None takes every chunk. Returns (picked, total, stop_chunk)."""
    picked, total = [], overhead
    for cid in order:
        c = cost[cid]
        if budget is not None and picked and total + c > budget:
            return picked, total, cid
        picked.append(cid)
        total += c
    return picked, total, None


def classify_miss(table, candidates, order, picked, total, stop, cost, budget):
    """One of the plan's three causes for a needed table that `picked` lacks."""
    if table not in candidates:
        return "not a candidate", None
    # the table is the stop itself, or ranked after it; the stop never fits the room left
    assert table not in picked and stop is not None and order.index(table) >= order.index(stop)
    if budget - total >= cost[table]:
        return "would have fitted but for a larger table above it", stop
    return "ranked below the budget cut", stop


def gate_diffs(rebuilt, saved):
    """Question ids whose rebuilt entry differs from the saved one, in any field, plus ids
    present on one side only."""
    out = []
    for q in sorted(set(rebuilt) | set(saved)):
        if rebuilt.get(q) != saved.get(q):
            out.append(q)
    return out


def windows(text, n_tokens, limit, is_table=True, header_prefixes=HEADER_PREFIXES):
    """The plan's windows for one chunk. n_tokens(s) is the model's token count of s,
    special tokens included. A chunk that fits is returned unchanged, as one window. A table
    chunk's header is its lines that start with header_prefixes; any other chunk's header is
    its first line. Body lines follow in order, never split, no overlap; a window always takes
    at least one body line."""
    if n_tokens(text) <= limit:
        return [text]
    lines = text.splitlines(keepends=True)
    if is_table:
        hidx = {i for i, ln in enumerate(lines) if ln.startswith(header_prefixes)}
    else:
        hidx = {0}
    head = "".join(lines[i] for i in sorted(hidx))
    body = [ln for i, ln in enumerate(lines) if i not in hidx]
    out, i = [], 0
    while i < len(body):
        j = i + 1
        while j < len(body) and n_tokens(head + "".join(body[i:j + 1])) <= limit:
            j += 1
        out.append(head + "".join(body[i:j]))
        i = j
    return out or [head]


def median(xs):
    return statistics.median(xs)


# ---------------------------------------------------------------- the measurement

def load_manifest(cfg):
    with open(os.path.join(MANIFEST_DIR, f"{cfg}.json")) as fh:
        return json.load(fh)


def part_1a(manifests):
    refs = {q: manifests["C4"]["entries"][q]["reference_tables"] for q in ANSWERABLE}
    problems = []
    for cfg, m in manifests.items():
        if m["question_order_hash"] != question_order_hash(QUESTION_ORDER):
            problems.append(f"{cfg}: question order hash differs")
        for q in ANSWERABLE:
            if m["entries"][q]["reference_tables"] != refs[q]:
                problems.append(f"{cfg} {q}: reference_tables differ from C4's")
    rows = {}
    for cfg, m in manifests.items():
        chunks = {q: m["entries"][q]["chunks"] for q in ANSWERABLE}
        complete, got, need = recall_counts(chunks, refs, ANSWERABLE)
        # question by question, not by count: two fields wrong in opposite directions leave
        # the count as it was
        for q in ANSWERABLE:
            derived = recall_counts(chunks, refs, [q])[0] == 1
            flag = m["entries"][q]["reference_complete"]
            if flag is not derived:
                problems.append(f"{cfg} {q}: reference_complete field is {flag}, "
                                f"chunks give {derived}")
        rows[cfg] = {"complete": complete, "tables_retrieved": got, "tables_needed": need}
    return refs, rows, problems


class WindowedRetriever:
    """Factory for the plan's 1d variant: the published Retriever with only the chunk side of
    the dense search replaced. Built lazily so the published class is imported only here."""

    @staticmethod
    def make():
        from retrieval import retriever as retr_mod

        class _W(retr_mod.Retriever):
            def _ensure_dense(self):
                if self._embeddings is not None:
                    return
                import numpy as np
                super()._ensure_dense()           # the published embeddings, computed as published
                tok = self._model.tokenizer
                limit = self._model.max_seq_length
                n = lambda s: len(tok(s)["input_ids"])          # noqa: E731
                self.window_counts, self.window_overlong = {}, 0
                self._chunk_vecs = []
                for c, e in zip(self.chunks, self._embeddings):
                    ws = windows(c["text"], n, limit, not c["id"].startswith("_"))
                    self.window_counts[c["id"]] = len(ws)
                    if len(ws) == 1 and ws[0] == c["text"]:
                        self._chunk_vecs.append(np.asarray([e]))
                        continue
                    self.window_overlong += sum(n(w) > limit for w in ws)
                    v = self._model.encode(ws, normalize_embeddings=True)
                    self._chunk_vecs.append(np.asarray(v, dtype=np.float64))

            def dense_ranking(self, question):
                self._ensure_dense()
                import numpy as np
                q = np.asarray(self._model.encode([question], normalize_embeddings=True)[0],
                               dtype=np.float64)
                dists = [1.0 - float((v @ q).max()) for v in self._chunk_vecs]
                ranking = [i for i, _ in sorted(zip(self.ids, dists), key=lambda t: (t[1], t[0]))]
                assert len(ranking) == len(self.ids)
                return ranking

        return _W()


def run_rerank(r, refs_all):
    """C4's path for every question: rankings, candidates, reranked order. Budget-free."""
    from configs import rerank_cross_encoder as rerank_mod
    rr = rerank_mod.Reranker(r)
    per_q = {}
    for qid in QUESTION_ORDER:
        question = gold_questions.PROSE[qid]["q"]
        b = r.bm25_ranking(question)
        d = r.dense_ranking(question)
        full_fused = r.rrf(b, d)
        order, _, cands = rr.rerank(question, full_fused)
        nontable = [c for c in full_fused[:5] if c.startswith("_")]
        per_q[qid] = {"bm25": b, "dense": d, "fused": nontable + list(order),
                      "candidates": set(cands)}
    return per_q, rr


def entries_at(r, per_q, refs_all, budget):
    from retrieval import retriever as retr_mod
    cost = {c["id"]: c["gemini_est"] for c in r.chunks}
    out, stops = {}, {}
    for qid in QUESTION_ORDER:
        p = per_q[qid]
        picked, total, stop = fill(p["fused"], cost, budget, retr_mod.PROMPT_OVERHEAD)
        tables = {c for c in picked if not c.startswith("_")}
        ref = refs_all.get(qid)
        out[qid] = {
            "chunks": picked,
            "gemini_est_total": total,
            "register_retrieved": "_register" in picked,
            "reference_tables": sorted(ref) if ref is not None else None,
            "reference_complete": (ref <= tables) if ref is not None else None,
            "missed_reference_tables": sorted(ref - tables) if ref is not None else None,
            "bm25_top": p["bm25"][:10],
            "dense_top": p["dense"][:10],
            "fused_top": p["fused"][:10],
        }
        stops[qid] = stop
    return out, stops, cost


def budget_row(entries, refs):
    chunks = {q: entries[q]["chunks"] for q in ANSWERABLE}
    complete, got, need = recall_counts(chunks, refs, ANSWERABLE)
    return {"complete": complete, "tables_retrieved": got, "tables_needed": need,
            "median_tokens": median([entries[q]["gemini_est_total"] for q in ANSWERABLE])}


def budget_table(r, per_q, refs_all, refs):
    rows, at = [], {}
    for b in BUDGETS:
        e, stops, cost = entries_at(r, per_q, refs_all, b)
        at[b] = (e, stops, cost)
        rows.append({"budget": b, **budget_row(e, refs)})
    return rows, at


def misses(per_q, entries, stops, cost, budget):
    lines = []
    for q in ANSWERABLE:
        e = entries[q]
        if e["reference_complete"]:
            continue
        for t in e["missed_reference_tables"]:
            order = per_q[q]["fused"]
            cause, stop = classify_miss(t, per_q[q]["candidates"], order, e["chunks"],
                                        e["gemini_est_total"], stops[q], cost, budget)
            lines.append({"question": q, "table": t, "cause": cause,
                          "rank": order.index(t) + 1 if t in order else None,
                          "cost": cost[t], "room_at_stop": budget - e["gemini_est_total"],
                          "stopped_by": stop, "stopped_by_cost": cost[stop] if stop else None})
    return lines


def dense_limit(r):
    r._ensure_dense()
    tok = r._model.tokenizer
    limit = r._model.max_seq_length
    lens = {c["id"]: len(tok(c["text"])["input_ids"]) for c in r.chunks}
    return limit, lens


# ---------------------------------------------------------------- report

def fmt_budget(b):
    return "no budget" if b is None else f"{b:,}"


def pct(a, b):
    return f"{100 * a / b:.1f}%"


def render(res):
    L = []
    w = L.append
    w("# Retrieval recall, measured on its own")
    w("")
    w("Written by `reports/retrieval_recall.py`, following the plan in "
      "`docs/predictions/retrieval_recall.md`. No model was called: every figure comes from the "
      "saved manifests or from the retrieval code run locally. Needed tables are the "
      "`reference_tables` of the manifests; figures are over the 49 answerable questions.")
    w("")
    w("## 1a. The saved manifests")
    w("")
    w("| Setup | Questions with every needed table | Needed tables retrieved |")
    w("|---|---|---|")
    for cfg, row in res["1a"].items():
        w(f"| {cfg} | {row['complete']} of 49 | {row['tables_retrieved']} of {row['tables_needed']} "
          f"({pct(row['tables_retrieved'], row['tables_needed'])}) |")
    w("")
    for title, key in (("1b. Rerank (C4) at other budgets", "1b"),
                       ("1d. Rerank with the windowed dense variant", "1d")):
        if key not in res:
            continue
        if key == "1d":
            d = res["1d_limit"]
            w("## 1d. The dense model's input limit")
            w("")
            w(f"`{d['model']}` has `max_seq_length` {d['max_seq_length']}. "
              f"{d['chunks_over']} of the {d['chunks']} chunks are longer than that in its own "
              f"tokens (special tokens included); the longest is {d['longest']:,} tokens "
              f"(`{d['longest_id']}`). The published dense search embeds only the start of each "
              f"of those chunks.")
            w("")
            w(f"The variant splits each of them into windows (header lines first) and scores a "
              f"chunk by its best window: {d['windows']} windows in all, "
              f"{d['windows_overlong']} of them still over the limit (a single long line).")
            w("")
        w(f"## {title}")
        w("")
        if key == "1b":
            w(f"Gate: at 6,500 the rebuilt selection equals `retrieval/manifests/C4.json` for "
              f"{res['gate']['equal']} of {res['gate']['questions']} questions, every field.")
            w("")
        w("| Budget | Questions with every needed table | Needed tables retrieved | Median tokens |")
        w("|---|---|---|---|")
        for row in res[key]:
            w(f"| {fmt_budget(row['budget'])} | {row['complete']} of 49 | "
              f"{row['tables_retrieved']} of {row['tables_needed']} "
              f"({pct(row['tables_retrieved'], row['tables_needed'])}) | {row['median_tokens']:,} |")
        w("")
        if key == "1b":
            w("## 1c. Why C4 misses at 6,500")
            w("")
            w("One line per missed table. Rank is the table's place in C4's ordered list, where "
              "any non-table chunk of the fused top 5 comes first; cost is its tokens.")
            w("")
            at_stop = sum(m["stopped_by"] == m["table"] for m in res["1c"])
            w(f"The plan's three causes don't cover a missed table that is itself the table where "
              f"the fill stopped: {at_stop} {'line is' if at_stop == 1 else 'lines are'} that "
              f"case, marked below, and counted as ranked below the budget cut.")
            w("")
            for m in res["1c"]:
                extra = ""
                if m["stopped_by"]:
                    at = (" (the fill stopped at this table)" if m["stopped_by"] == m["table"]
                          else f", stop at `{m['stopped_by']}` ({m['stopped_by_cost']:,})")
                    extra = (f"; rank {m['rank']}, cost {m['cost']:,}, room at the stop "
                             f"{m['room_at_stop']:,}{at}")
                else:
                    extra = f"; cost {m['cost']:,}"
                w(f"- {m['question']} `{m['table']}`: {m['cause']}{extra}")
            w("")
        if key == "1d":
            ch = res["1d_changed_at_gate"]
            ng, nl = len(ch["gained"]), len(ch["lost"])
            w(f"At 6,500, against C4: {ng} {'question gains' if ng == 1 else 'questions gain'} "
              f"every needed table{' (' + ', '.join(ch['gained']) + ')' if ch['gained'] else ''}, and "
              f"{nl} {'loses' if nl == 1 else 'lose'} it"
              f"{' (' + ', '.join(ch['lost']) + ')' if ch['lost'] else ''}. "
              f"{ch['selection_changed']} of the 49 questions retrieve a different set of chunks: "
              f"{', '.join(ch['selection_changed_questions'])}.")
            w("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--dense-variant", choices=["windowed", "none"], default="windowed")
    args = ap.parse_args()

    manifests = {cfg: load_manifest(cfg) for cfg in SETUPS}
    refs, rows_1a, problems = part_1a(manifests)
    print("1a. saved manifests: questions with every needed table, needed tables retrieved")
    for cfg, row in rows_1a.items():
        print(f"  {cfg:4} {row['complete']:2} of 49   {row['tables_retrieved']} of {row['tables_needed']}")
    for p in problems:
        print(f"  PROBLEM: {p}")
    got = {c: rows_1a[c]["complete"] for c in SETUPS}
    c4 = (rows_1a["C4"]["tables_retrieved"], rows_1a["C4"]["tables_needed"])
    if got != EXPECTED_1A or c4 != EXPECTED_C4_TABLES or problems:
        print("STOP (plan, 1a): the counts differ from the expected ones, or the manifests "
              "disagree. Nothing written.")
        return 1

    from retrieval import retriever as retr_mod
    from retrieval import metrics as metrics_mod
    r = retr_mod.Retriever()
    valid = {c["id"] for c in r.chunks if not c["id"].startswith("_")}
    refs_all = metrics_mod.all_reference_sets(valid)
    print("1b. reranking every question (published dense search) ...", flush=True)
    per_q, _ = run_rerank(r, refs_all)
    rows_1b, at = budget_table(r, per_q, refs_all, refs)
    e6500, stops, cost = at[GATE_BUDGET]
    diffs = gate_diffs(e6500, manifests["C4"]["entries"])
    print(f"  gate: {len(QUESTION_ORDER) - len(diffs)} of {len(QUESTION_ORDER)} entries equal C4.json"
          + (f"; differ: {', '.join(diffs)}" if diffs else ""))
    if diffs:
        print("STOP (plan, gate): the 6,500 rebuild does not reproduce C4.json. Nothing written.")
        return 1
    for row in rows_1b:
        print(f"  {fmt_budget(row['budget']):>9}  {row['complete']:2} of 49  "
              f"{row['tables_retrieved']} of {row['tables_needed']}  median {row['median_tokens']}")
    rows_1c = misses(per_q, e6500, stops, cost, GATE_BUDGET)
    print(f"1c. {len(rows_1c)} missed tables in "
          f"{len({m['question'] for m in rows_1c})} questions")
    for m in rows_1c:
        print(f"  {m['question']} {m['table']}: {m['cause']}")

    res = {"1a": rows_1a, "gate": {"questions": len(QUESTION_ORDER), "equal": len(QUESTION_ORDER)},
           "1b": rows_1b, "1c": rows_1c}

    if args.dense_variant == "none":
        print("--dense-variant none: 1d skipped, nothing written")
        return 0

    limit, lens = dense_limit(r)
    over = sorted((n, cid) for cid, n in lens.items() if n > limit)
    print(f"1d. {retr_mod.EMBED_MODEL}: max_seq_length {limit}; "
          f"{len(over)} of {len(lens)} chunks are longer in its own tokens")
    w = WindowedRetriever.make()
    w._ensure_dense()
    print(f"  windows: {sum(w.window_counts.values())} for {len(w.chunks)} chunks; "
          f"{w.window_overlong} still over the limit", flush=True)
    per_w, _ = run_rerank(w, refs_all)
    rows_1d, at_w = budget_table(w, per_w, refs_all, refs)
    for row in rows_1d:
        print(f"  {fmt_budget(row['budget']):>9}  {row['complete']:2} of 49  "
              f"{row['tables_retrieved']} of {row['tables_needed']}  median {row['median_tokens']}")
    ew = at_w[GATE_BUDGET][0]
    gained = [q for q in ANSWERABLE if ew[q]["reference_complete"] and not e6500[q]["reference_complete"]]
    lost = [q for q in ANSWERABLE if e6500[q]["reference_complete"] and not ew[q]["reference_complete"]]
    changed_q = [q for q in ANSWERABLE if set(ew[q]["chunks"]) != set(e6500[q]["chunks"])]
    changed = len(changed_q)
    print(f"  at 6,500 against C4: gained {gained}, lost {lost}, {changed} selections differ")

    longest = max(lens, key=lens.get)
    res["1d_limit"] = {"model": retr_mod.EMBED_MODEL, "max_seq_length": limit,
                       "chunks": len(lens), "chunks_over": len(over),
                       "longest": lens[longest], "longest_id": longest,
                       "chunk_tokens": lens, "windows": sum(w.window_counts.values()),
                       "window_counts": w.window_counts, "windows_overlong": w.window_overlong}
    res["1d"] = rows_1d
    res["1d_changed_at_gate"] = {"gained": gained, "lost": lost, "selection_changed": changed,
                                 "selection_changed_questions": changed_q}
    res["1d_selection_at_6500"] = {q: ew[q]["chunks"] for q in ANSWERABLE}
    res["selection_at_budget"] = {fmt_budget(b): {q: at[b][0][q]["chunks"] for q in ANSWERABLE}
                                  for b in BUDGETS}

    json_res = json.loads(json.dumps(res, default=sorted))
    with open(OUT_JSON, "w") as fh:
        json.dump(json_res, fh, indent=1, sort_keys=True)
        fh.write("\n")
    with open(OUT_MD, "w") as fh:
        fh.write(render(res) + "\n")
    print(f"wrote {os.path.relpath(OUT_MD, ROOT)} and {os.path.relpath(OUT_JSON, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
