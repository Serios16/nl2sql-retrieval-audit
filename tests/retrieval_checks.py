"""
tests/retrieval_checks.py — probes for the retrieval build. Every check names the input
that would make it fail; a check with no failing input is not a test.

Stub-only for the prompt probes; the dense probes build the real index (CPU, local model).
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402
from retrieval import bm25 as bm25_mod                        # noqa: E402
from retrieval import chunks as chunks_mod                    # noqa: E402
from retrieval import metrics as metrics_mod                  # noqa: E402
from retrieval import retriever as retr_mod                   # noqa: E402

problems = []


def show_set(members):
    """A set printed as a set literal with its members sorted: str() of a set follows the
    iteration order, which differs from one process to the next."""
    return "{" + ", ".join(repr(m) for m in sorted(members)) + "}"


def check(label, ok, detail=""):
    print(f"    {label:63} {'OK' if ok else 'PROBLEM'}  {detail}")
    if not ok:
        problems.append(f"{label}: {detail}")


def main():
    print("=" * 60)
    print("STAGE 5 VALIDATION — retrieval build")
    print("=" * 60)

    print("[1] chunker:")
    corpus = open(chunks_mod.CORPUS_WHITELIST[0]).read()
    cs = chunks_mod.build_chunks()          # runs all six build assertions itself
    check("42 chunks, assertions green on the real corpus", len(cs) == 42)
    # failing input: mutate one byte -> reconstruction assertion must fire
    broken = copy.deepcopy(cs)
    broken[5]["text"] = broken[5]["text"].replace("—", "-", 1)
    try:
        chunks_mod.assert_chunks(broken, corpus)
        check("one-byte mutation is caught", False, "assertion did not fire")
    except AssertionError:
        check("one-byte mutation is caught", True)
    # failing input: a trap phrase injected into a chunk copy -> probe must fire
    phrase = chunks_mod._trap_probe_phrases(
        os.path.join(chunks_mod.ROOT, "grading", "known_traps.md"), corpus)[0]
    poisoned = copy.deepcopy(cs)
    poisoned[3]["text"] += phrase
    try:
        chunks_mod.assert_chunks(poisoned, "".join(c["text"] for c in poisoned))
        check("injected trap phrase is caught", False, "assertion did not fire")
    except AssertionError:
        check("injected trap phrase is caught", True)
    # whitelist: any other file list is refused. The planted input is the answer key
    # itself, and only the whitelist's own refusal counts: a later failure of any kind
    # would mean the indexer had already opened the file.
    try:
        chunks_mod.build_chunks(
            whitelist=[os.path.join(chunks_mod.ROOT, "grading", "known_traps.md")])
        check("non-whitelist input refused", False, "accepted grading/known_traps.md")
    except Exception as e:
        refused = isinstance(e, AssertionError) and "indexer whitelist must be exactly" in str(e)
        check("non-whitelist input refused", refused,
              "" if refused else f"not refused by the whitelist: {type(e).__name__}: {str(e)[:80]}")
    # cl100k figures reconcile with the build_map table (owner) within 2%
    by_id = {c["id"]: c["cl100k"] for c in cs}
    for name, want in (("quarterly_target_plan", 1470), ("_register", 951),
                       ("party_group", 154)):
        got = by_id[name]
        check(f"cl100k reconciles: {name} {got} vs {want}", abs(got - want) / want < 0.02)

    print("[2] BM25 vs rank_bm25 (the reference, used only here):")
    from rank_bm25 import BM25Okapi
    toks = [bm25_mod.tokenize(c["text"]) for c in cs]
    ours = bm25_mod.BM25(toks)
    ref = BM25Okapi(toks)
    worst = 0.0
    for qid in gold_questions.PROSE:
        q = bm25_mod.tokenize(gold_questions.PROSE[qid]["q"])
        a = ours.scores(q)
        b = ref.get_scores(q)
        worst = max(worst, max(abs(x - y) for x, y in zip(a, b)))
    check("scores equal on all 55 questions (<=1e-9)", worst <= 1e-9, f"worst {worst:.2e}")

    print("[3] RRF:")
    r = retr_mod.Retriever(chunk_list=cs)
    fused = r.rrf(["a", "b", "c"], ["c", "a", "b"])
    # hand-computed: a: 1/61+1/62, b: 1/62+1/63, c: 1/63+1/61 -> a > c > b
    check("hand-computed 3-doc example", fused == ["a", "c", "b"], str(fused))
    tie = r.rrf(["x", "y"], ["y", "x"])   # equal scores -> id order
    check("tie broken by id", tie == ["x", "y"], str(tie))

    print("[4] budget-fill (hard stop):")
    ranking = [c["id"] for c in cs]
    picked, total = r.budget_fill(ranking)
    check("never exceeds 6,500", total <= 6500, f"total {total}")
    check("at least one chunk", len(picked) >= 1)
    # hard stop, not first-fit: once a chunk is refused nothing after it enters
    small_after_big = ["quarterly_target_plan", "depletion_measurement", "invoice_line",
                       "trade_party", "party_group"]
    p2, t2 = r.budget_fill(small_after_big, budget=5500)
    check("hard stop: no later small chunk after a refusal",
          "party_group" not in p2 or len(p2) == len(small_after_big), str(p2))
    p3, _ = r.budget_fill(["quarterly_target_plan"], budget=100)
    check("first chunk enters even oversized", p3 == ["quarterly_target_plan"], str(p3))

    print("[5] reference tables (D18):")
    refs = metrics_mod.all_reference_sets({c["id"] for c in cs if not c["id"].startswith("_")})
    check("T02 == exactly its two real tables",
          refs["T02"] == {"visit_activity", "territory_assignment_history"}, show_set(refs["T02"]))
    check("T01 has 2 tables (alias not counted)", len(refs["T01"]) == 2, show_set(refs["T01"]))
    check("49 reference sets, none empty", len(refs) == 49 and all(refs.values()))

    print("[6] C0 render unchanged by the corpus_override change:")
    from generation import prompt as prompt_mod
    import json
    baseline_hashes = {}
    for qid in gold_questions.SPEC:
        baseline_hashes[qid] = prompt_mod.prompt_hash(prompt_mod.render(qid, "C0"))
    # compare against the frozen v3 records
    v3 = [json.loads(l) for l in open(os.path.join(ROOT, "runs", "generation", "C0_raw_v3.jsonl"))
          if l.strip()]
    mismatch = sum(1 for rec in v3 if baseline_hashes[rec["question_id"]] != rec["prompt_hash"])
    check("0 of 275 v3 prompt hashes moved", mismatch == 0, f"{mismatch} mismatches")

    # ---------------- C4 ---------------- #
    import re
    from retrieval import freeze_manifest as freeze_mod
    from configs import rerank_cross_encoder as rerank_mod
    r = retr_mod.Retriever(chunk_list=cs)
    RR = rerank_mod.Reranker(r)

    print("[10] C4 union candidates — the 46/49 ceiling asserted, not quoted:")
    # What would make this fail: a union that is empty or the whole corpus (no selection),
    # a union that drops a table C1 already retrieved, or one of the three pairs the
    # pre-registered ceiling depends on turning out to be reachable after all.
    c1 = freeze_mod.load("C1")
    unions, bad_size, not_superset = {}, [], []
    for qid in metrics_mod.ANSWERABLE:
        u = set(RR.union_candidates(gold_questions.PROSE[qid]["q"]))
        unions[qid] = u
        if not 15 <= len(u) <= 30:
            bad_size.append((qid, len(u)))
        base = {c for c in c1["entries"][qid]["chunks"] if not c.startswith("_")}
        if not base <= u:
            not_superset.append((qid, sorted(base - u)))
    check("every union is 15-30 tables", not bad_size, str(bad_size[:3]))
    check("every union is a superset of C1's base tables", not not_superset,
          str(not_superset[:3]))
    UNREACHABLE = [("T04", "product_sku"), ("T11", "territory_assignment_current"),
                   ("T40", "party_contact_permission")]
    still_out = [(q, t) for q, t in UNREACHABLE if t not in unions[q]]
    check("the 3 ceiling-defining pairs are absent from their unions",
          len(still_out) == 3, f"{len(still_out)} of 3 still absent")
    # the ceiling itself, recomputed from the unions rather than restated
    c1_inc = [q for q in metrics_mod.ANSWERABLE
              if not c1["entries"][q]["reference_complete"]]
    blocked = [q for q in c1_inc
               if any(t not in unions[q] for t in c1["entries"][q]["missed_reference_tables"])]
    ceiling = len(metrics_mod.ANSWERABLE) - len(c1_inc) + (len(c1_inc) - len(blocked))
    check("completeness ceiling recomputes to 46/49", ceiling == 46, f"got {ceiling}")
    # failing input: pretend one blocked pair were reachable -> ceiling must move
    fake = dict(unions); fake["T04"] = unions["T04"] | {"product_sku"}
    blocked2 = [q for q in c1_inc
                if any(t not in fake[q] for t in c1["entries"][q]["missed_reference_tables"])]
    check("ceiling is computed, not hardcoded (adding a pair moves it)",
          len(metrics_mod.ANSWERABLE) - len(blocked2) != ceiling or len(blocked2) != len(blocked),
          f"blocked {len(blocked)} -> {len(blocked2)}")

    print("[11] C4 window integrity:")
    # What would make this fail: a window budget that cuts mid-line (a column line split in
    # two scores as two half-columns), or a later window arriving without its table heading,
    # which would be scored as an anonymous list of column names.
    tk = RR._ensure().tokenizer

    def window_faults(block_text, windows):
        """The integrity predicate, so the real windows and a broken set go through the
        SAME code. Returns a list of faults; empty means clean."""
        want = set(re.findall(r"^- (\w+) — ", block_text, re.M))
        seen, faults = set(), []
        for w in windows:
            if not w.startswith("## "):
                faults.append("window without a table heading")
            if len(tk.encode(w, add_special_tokens=False)) > rerank_mod.MAX_LEN - 2:
                faults.append("window over the model limit")
            seen |= set(re.findall(r"^- (\w+) — ", w, re.M))
        if seen != want:
            faults.append(f"columns lost: {sorted(want - seen)}")
        return faults

    real_faults = []
    for c in cs:
        if c["id"].startswith("_"):
            continue
        real_faults += [(c["id"], f) for f in window_faults(c["text"], RR.windows(c["id"]))]
    check("the real windows of all 40 blocks are clean", not real_faults,
          str(real_faults[:2]))

    # FAILING INPUTS — the same predicate must reject each of these.
    big = max((c for c in cs if not c["id"].startswith("_")), key=lambda c: c["cl100k"])
    body = [l for l in big["text"].splitlines(keepends=True) if re.match(r"^- \w+ — ", l)]
    head = "## " + big["id"] + "\n"
    check("a dropped-column window set is rejected",
          bool(window_faults(big["text"], [head + "".join(body[:5])])))
    check("a heading-less window set is rejected",
          any("heading" in f for f in window_faults(big["text"], ["".join(body)])))
    check("an over-limit window is rejected",
          any("limit" in f for f in window_faults(big["text"], [head + "".join(body)])))

    print("[12] C4 rerank determinism (fixed subset, not a re-freeze):")
    # What would make this fail: a model left in training mode, dropout active, or any
    # nondeterministic pooling — the same pair would then score differently across calls and
    # a frozen manifest would not be reproducible.
    qid = "T31"
    subset = sorted(unions[qid])[:3]
    q_text = gold_questions.PROSE[qid]["q"]
    def identical(a, b, keys):
        """The comparison predicate, so the real pair and the perturbed pair go through the
        SAME code — exact equality, not approximate."""
        return all(a[k] == b[k] for k in keys)

    s1 = RR.score(q_text, subset)
    s2 = RR.score(q_text, subset)
    check("identical scores on a repeat call", identical(s1, s2, subset),
          f"{[round(s1[k], 6) for k in subset]} vs {[round(s2[k], 6) for k in subset]}")
    # FAILING INPUT: the same predicate must reject a 1e-6 drift, which is what makes this a
    # determinism check rather than a rounding check.
    perturbed = dict(s1)
    perturbed[subset[0]] += 1e-6
    check("the same predicate rejects a 1e-6 drift",
          not identical(s1, perturbed, subset))

    print("=" * 60)
    if problems:
        print(f"STAGE 5 VALIDATION: PROBLEM — {len(problems)} check(s) failed")
        for p in problems:
            print(f"  {p}")
        sys.exit(1)
    print("STAGE 5 VALIDATION: PASS")


if __name__ == "__main__":
    main()
