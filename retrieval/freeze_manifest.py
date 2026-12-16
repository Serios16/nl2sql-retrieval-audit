"""
retrieval/freeze_manifest.py — freeze a config's retrieval to a committed manifest.

Generation reads the manifest, never the live index. That is the tune/freeze/run boundary:
once frozen, the retrieved set for a question cannot move between runs, and the manifest is
the evidence for the retrieval numbers after the embedding model has retired.

reference_complete is computed HERE, at freeze time, from the reference table sets — so
every run record carries it and pass-rate analysis can condition on it. A fail with
incomplete references is a retrieval miss; a fail with complete references is a generation
failure. Pooling them would blur the distinction stage 5 exists to measure.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                    # noqa: E402
from retrieval import chunks as chunks_mod                    # noqa: E402
from retrieval import metrics as metrics_mod                  # noqa: E402
from configs import top10_narrow_columns_lexical as narrow_mod                    # noqa: E402
from retrieval import retriever as retr_mod                   # noqa: E402

MANIFEST_DIR = os.path.join(HERE, "manifests")
# C1 caps the fused ranking at 5 and fills to budget on WHOLE table blocks.
# C2 narrows columns first, then fills to the SAME budget from a deeper ranking — that is
# the point of the config: the saved tokens have to buy more tables, or narrowing is only a
# cost saving with recall identical to C1 by construction.
#
# This moves two things at once against C1 (narrowing AND depth), and that confound is
# stated rather than hidden. The isolating comparison costs nothing and is reported beside
# it: C2 restricted to k=5 retrieves exactly C1's tables, so its recall is C1's and only its
# token count differs.
# Every config's frozen parameters, in one table. Before 2026-08-23 this was
# CONFIG_K = {"C1": 5, "C2": 10, "C4": None} and freeze("C4R"/"C5a"/"C5b"/"C6") raised
# KeyError -- four of the seven committed manifests had no builder at all, and the CLI had
# no builder for any of them.
#
#   k                the fused-ranking cap; None means no cap (the union IS the candidate set)
#   narrowing        C2 only: narrow columns first, so saved tokens buy a deeper rank
#   rerank           cross-encoder over the union
#   pin              chunk ids forced to the front of the ranking, so budget-fill cannot evict
#   extra_overhead   a fixed prompt block that consumes budget (C5's exemplars)
#   budget           override of retriever.BUDGET, when the config extends rather than evicts
#   value_sampling   C6 only: each retrieved table's chunk carries its value block, and the
#                    block's tokens are charged to that chunk
CONFIGS = {
    "C1":  {"k": 5},
    "C2":  {"k": 10, "narrowing": True},
    "C4":  {"k": None, "rerank": True},
    "C4R": {"k": None, "rerank": True, "pin": ["_register"]},
    "C5a": {"k": None, "rerank": True, "extra_overhead": 1079, "exemplars_n": 6},
    "C5b": {"k": None, "rerank": True, "extra_overhead": 1079, "exemplars_n": 6,
            "budget": 7579},
    # C6 "extends, does not evict": selection is C4's -- filled at the standard budget with
    # plain block costs -- and the value blocks are appended AFTER, then counted. The 7229
    # header is 6500 + max(value_tokens_added) = 6500 + 729, i.e. the budget the resulting
    # context needs, not a budget anything was filled against.
    "C6":  {"k": None, "rerank": True, "value_sampling": True, "record_budget": 7229},
    # C5n -- the neutral-text control for C5b. Same construction: extend the budget by exactly
    # the block cost so selection is C4's and retrieval is held identical. extra_overhead is
    # the block's REAL provider token count (1129, measured), not the cl100k proxy, which
    # over-estimates this prose by 151; selection is unaffected either way because
    # budget - extra_overhead == the standard 6500.
    "C5n": {"k": None, "rerank": True, "extra_overhead": 1129, "budget": 7629,
            "block": "neutral", "block_real_tokens": 1129, "block_proxy_gemini_est": 1280},
}
# Kept so nothing that imported it breaks; CONFIGS is the authority.
CONFIG_K = {c: spec["k"] for c, spec in CONFIGS.items()}


# Incremented on every freeze() call. tests/manifests_rebuild.py reads it to
# prove its committed-manifest snapshot was taken BEFORE any rebuild ran -- the guard that
# catches the self-comparison, and the only form of it that has a failing input.
FREEZE_CALLS = 0


def freeze(config_id, k=None, rerank_order=None, rerank_revision=None, write=True):
    """Rebuild one config's manifest from source and write it.

    write=False builds and returns the manifest WITHOUT touching disk. Tests must use it:
    a reproducibility check that writes the file it is checking mutates the committed
    artifact as a side effect of being run, which is how C1.json and C2.json were altered
    and briefly committed on 2026-08-24.

    rerank_order: {qid: [chunk_id, ...]} to reuse a completed cross-encoder pass; pass
    rerank_revision alongside it, because the header records the cross-encoder's revision
    and a cached order means no Reranker is constructed to ask. The
    reranked order depends on the question and the corpus, NOT on the config, so one pass
    serves C4, C4R, C5a, C5b and C6 -- which is the difference between rebuilding the
    rerank family in ~46 minutes and in ~4 hours on this one-core box.
    """
    global FREEZE_CALLS
    FREEZE_CALLS += 1
    spec = CONFIGS[config_id]
    k = spec["k"] if k is None else k
    r = retr_mod.Retriever()
    valid = {c["id"] for c in r.chunks if not c["id"].startswith("_")}
    refs = metrics_mod.all_reference_sets(valid)

    narrowing = spec.get("narrowing", False)
    reranking = spec.get("rerank", False)
    pin = spec.get("pin", [])
    budget = spec.get("budget", retr_mod.BUDGET)
    record_budget = spec.get("record_budget", budget)
    extra_overhead = spec.get("extra_overhead", 0)
    vblocks = {}
    if spec.get("value_sampling"):
        from configs import values_block as values_mod
        vblocks = values_mod.value_blocks()
    RR = None
    if reranking and rerank_order is None:
        from configs import rerank_cross_encoder as rerank_mod
        RR = rerank_mod.Reranker(r)
    order = {c["id"]: n for n, c in enumerate(r.chunks)}
    by_id = {c["id"]: c for c in r.chunks}
    keys, dates = narrow_mod.load_inventory() if narrowing else (None, None)

    def vcost_of(cid):
        if not vblocks or cid not in vblocks:
            return 0
        return round(chunks_mod._cl100k_len(vblocks[cid]) * chunks_mod.GEMINI_SCALE)

    def cost_of(cid, question):
        """Narrowed cost for C2, whole-block cost for C1. Budget-fill uses this, so the
        tokens narrowing saves are what let a deeper rank enter."""
        if not narrowing or cid.startswith("_"):
            return by_id[cid]["gemini_est"]
        text, _, _ = narrow_mod.narrow_block(cid, by_id[cid]["text"], question, keys, dates)
        return round(len(text) / len(by_id[cid]["text"]) * by_id[cid]["gemini_est"])

    entries = {}
    for qid in orch.QUESTION_ORDER:          # frozen in QUESTION_ORDER, not dict order
        question = gold_questions.PROSE[qid]["q"]
        full_fused = _ranking(r, question, spec)       # the fused ranking, unless spec says
        if reranking:
            # C1's base placement of _preamble/_register is preserved exactly: they are not
            # candidates, so they keep their fused position and are never evicted.
            if rerank_order is not None:
                order = list(rerank_order[qid])
            else:
                order, ce_scores, cands = RR.rerank(question, full_fused)
            nontable = [c for c in full_fused[:5] if c.startswith("_")]
            fused = nontable + order
        else:
            fused = full_fused[:k]
        # The RECORDED ranking is the full fused list on the non-rerank path, and the
        # reranked list on the rerank path -- which is what the committed C1/C2 and C4
        # manifests each hold. A later edit had this record the k-capped list, which loses
        # the five entries below the cap that make a recall miss diagnosable. Restored
        # 2026-08-23; caught by rebuilding C1 and diffing, not by any assertion.
        fused_record = fused if reranking else full_fused
        # A pinned chunk goes to the front and therefore cannot be evicted by budget-fill.
        for pid in reversed(pin):
            fused = [pid] + [c for c in fused if c != pid]
        picked, total = [], retr_mod.PROMPT_OVERHEAD + extra_overhead
        for cid in fused:
            c = cost_of(cid, question)
            if picked and total + c > budget:
                break
            picked.append(cid)
            total += c
        # Value blocks ride on the picked tables and are counted after selection, never
        # charged during the fill -- charging them would evict tables and destroy the
        # "retrieval identical to C4" property the config exists to have.
        value_added = sum(vcost_of(c) for c in picked) if vblocks else None
        if value_added is not None:
            total += value_added
        res = {"chunks": picked, "gemini_est_total": total,
               "register_retrieved": chunks_mod.REGISTER_ID in picked,
               "bm25_ranking": r.bm25_ranking(question),
               "dense_ranking": r.dense_ranking(question),
               "fused_ranking": fused_record}
        tables = {c for c in res["chunks"] if not c.startswith("_")}
        ref = refs.get(qid)                  # DECLINE questions have no reference
        entries[qid] = {
            "chunks": res["chunks"],
            "gemini_est_total": res["gemini_est_total"],
            "register_retrieved": res["register_retrieved"],
            "reference_tables": sorted(ref) if ref is not None else None,
            "reference_complete": (ref <= tables) if ref is not None else None,
            "missed_reference_tables": sorted(ref - tables) if ref is not None else None,
            "bm25_top": res["bm25_ranking"][:10],
            "dense_top": res["dense_ranking"][:10],
            "fused_top": res["fused_ranking"][:10],
        }
        if value_added is not None:
            entries[qid]["value_tokens_added"] = value_added

    manifest = {
        "config_id": config_id,
        "column_narrowing": narrowing,
        "reranked": reranking,
        "cross_encoder": ((RR.revision() if RR is not None else rerank_revision)
                          if reranking else None),
        "union_top_k_each": (__import__("importlib").import_module("configs.rerank_cross_encoder").TOP_K_EACH
                             if reranking else None),
        "k": k, **_ranker_header(spec),
        "budget": record_budget,
        "prompt_overhead": retr_mod.PROMPT_OVERHEAD,
        "rrf_k": retr_mod.RRF_K,
        "embed_model": retr_mod.EMBED_MODEL,
        "chunk_count": len(r.chunks),
        "chunk_checksum": hashlib.sha256(
            "".join(c["id"] + str(c["cl100k"]) for c in r.chunks).encode()).hexdigest()[:16],
        "question_order_hash": orch.question_order_hash(),
        "entries": entries,
    }
    # Config-specific header keys, emitted only for the configs that carry them, so a
    # rebuilt manifest matches the committed one key-for-key.
    if pin:
        manifest["register_pinned"] = chunks_mod.REGISTER_ID in pin
    if spec.get("exemplars_n"):
        manifest["exemplars_n"] = spec["exemplars_n"]
        manifest["exemplar_block_gemini"] = spec["extra_overhead"]
    if spec.get("block"):
        manifest["block"] = spec["block"]
        # Both recorded, because they disagree and the disagreement is the point: the proxy
        # every other manifest quotes is 151 high on prose and 50 low on the exemplar SQL.
        manifest["block_real_tokens"] = spec["block_real_tokens"]
        manifest["block_proxy_gemini_est"] = spec["block_proxy_gemini_est"]
    if spec.get("value_sampling"):
        from configs import values_block as values_mod
        manifest["value_sampling"] = True
        manifest["value_columns"] = len(values_mod.select_columns())
        manifest["value_tables"] = len(vblocks)
    path = os.path.join(MANIFEST_DIR, f"{config_id}.json")
    if write:
        os.makedirs(MANIFEST_DIR, exist_ok=True)
        with open(path, "w") as fh:
            json.dump(manifest, fh, indent=1, sort_keys=True)
    return path, manifest


def load(config_id):
    with open(os.path.join(MANIFEST_DIR, f"{config_id}.json")) as fh:
        return json.load(fh)


def manifest_sha(config_id):
    with open(os.path.join(MANIFEST_DIR, f"{config_id}.json"), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:12]


def corpus_provider(config_id):
    """qid -> (context_text, meta). Reads the frozen manifest and rebuilds the text from
    the chunker — the manifest stores chunk IDS, so the text always matches the corpus on
    disk and a corpus edit cannot silently diverge from what was measured."""
    man = load(config_id)
    cs = chunks_mod.build_chunks()
    by_id = {c["id"]: c for c in cs}
    order = {c["id"]: n for n, c in enumerate(cs)}
    sha = manifest_sha(config_id)

    narrowing = man.get("column_narrowing", False)
    sampling = man.get("value_sampling", False)
    vblocks = {}
    if sampling:
        from configs import values_block as values_mod
        vblocks = values_mod.value_blocks()

    def provide(qid):
        e = man["entries"][qid]
        if narrowing:
            text, detail = narrow_mod.narrow_context(
                e["chunks"], by_id, gold_questions.PROSE[qid]["q"], order)
            dropped = sum(len(d["dropped"]) for d in detail.values())
        else:
            parts = []
            for c in sorted(e["chunks"], key=order.get):
                parts.append(by_id[c]["text"])
                if sampling and c in vblocks:
                    # appended to the table's own block, so a value list is never orphaned
                    # from the table it describes
                    parts.append(vblocks[c])
            text = "".join(parts)
            dropped = 0
        return text, {
            "columns_dropped": dropped,
            "retrieved_chunks": e["chunks"],
            "register_retrieved": e["register_retrieved"],
            "reference_complete": e["reference_complete"],
            "missed_reference_tables": e["missed_reference_tables"],
            "context_gemini_est": e["gemini_est_total"],
            "retrieval_manifest_sha": sha,
            "retrieval_k": man["k"],
        }
    return provide


# ---- the second run's setups ----------------------------------------------------------------
#
# Added 2026-12-16, and placed BELOW load() on purpose. The saved results of the full check
# hold the error output of one command that stops inside load(), and that output names the
# line number of load()'s open(). Code added above it moves that line and the full check then
# reports a difference. So freeze() above changes on two lines only, without moving any, and
# everything else is here.
#
# The setups are fixed in docs/predictions/second_run.md, which was committed before any of
# them was built. C7 is C4's rule at a budget of 13,000. C8 and C9 fill the standard budget
# from one ranking alone, over all 42 chunks, with no cap and no reranking.
#
#   ranker   which ranking the fill reads when nothing is reranked: "fused" (the default, and
#            every first-edition config), "bm25" or "dense" alone
RANKERS = ("fused", "bm25", "dense")
CONFIGS.update({
    "C7": {"k": None, "rerank": True, "budget": 13000},
    "C8": {"k": None, "ranker": "bm25"},
    "C9": {"k": None, "ranker": "dense"},
})
CONFIG_K.update({c: CONFIGS[c]["k"] for c in ("C7", "C8", "C9")})


def _ranking(r, question, spec):
    """The ranking freeze() starts from for one question: the fused one, or one ranker alone
    when the config names it. Refuses a ranker it doesn't know, and one combined with rerank
    (the reranker's candidates are a union of both searches by definition)."""
    ranker = spec.get("ranker", "fused")
    if ranker not in RANKERS or (ranker != "fused" and spec.get("rerank")):
        raise ValueError(f"ranker {ranker!r} is unknown, or combined with rerank")
    if ranker == "bm25":
        return r.bm25_ranking(question)
    if ranker == "dense":
        return r.dense_ranking(question)
    return r.rrf(r.bm25_ranking(question), r.dense_ranking(question))


def _ranker_header(spec):
    """The manifest's `ranker` key, present only when the config names one, so that a rebuilt
    first-edition manifest matches the committed one key for key."""
    return {"ranker": spec["ranker"]} if spec.get("ranker", "fused") != "fused" else {}


if __name__ == "__main__":
    cfg = sys.argv[1] if len(sys.argv) > 1 else "C1"
    path, man = freeze(cfg)
    ans = [q for q in man["entries"] if man["entries"][q]["reference_complete"] is not None]
    complete = sum(man["entries"][q]["reference_complete"] for q in ans)
    reg = sum(man["entries"][q]["register_retrieved"] for q in ans)
    toks = [man["entries"][q]["gemini_est_total"] for q in man["entries"]]
    print(f"froze {cfg} -> {os.path.relpath(path)}  sha={manifest_sha(cfg)}")
    print(f"  k={man['k']}  budget={man['budget']}  order_hash={man['question_order_hash']}")
    print(f"  reference_complete: {complete}/{len(ans)} answerable")
    print(f"  register retrieved: {reg}/{len(ans)}")
    print(f"  context tokens: min {min(toks)}  max {max(toks)}")
