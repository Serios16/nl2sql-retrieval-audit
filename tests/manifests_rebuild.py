"""
eval/stage5/test_freeze_reproducible.py — every config has a builder, and one of them is
rebuilt from source and compared to the committed manifest.

Why this exists. Until 2026-08-23 `freeze.CONFIG_K` held three entries and
`freeze("C4R"|"C5a"|"C5b"|"C6")` raised `KeyError`: four of the seven committed manifests had
no builder in the repository at all, and `orchestrator.main()` passed neither
`corpus_provider` nor `exemplar_block`, so the CLI could reproduce only C0. Measured before
the fix: **3 of 7 configs invocable, 0 of 7 runnable from the CLI.** In a project whose
central claim is reproducibility. Recorded as `docs/eval_limitations.md` 16.

Check [3] does the real work: it rebuilds C1 from source and compares every entry to
`manifests/C1.json`. C1 is the rebuilt one because it needs no cross-encoder — the rerank
family costs ~46 minutes a pass on this one-core box, which is A7's open question and is not
made a precondition of running the suite. `--rerank-family` opts into it.

Run: python3 eval/stage5/test_freeze_reproducible.py [--rerank-family]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from generation import orchestrator as orch      # noqa: E402
from retrieval import freeze_manifest as fz              # noqa: E402

COMMITTED = ["C1", "C2", "C4", "C4R", "C5a", "C5b", "C6", "C5n"]
FAILS = []


def check(n, desc, ok):
    print(f"  [{n}] {'PASS' if ok else 'FAIL'}  {desc}")
    if not ok:
        FAILS.append(n)


# The committed manifests, read into memory BEFORE any rebuild runs.
#
# This is not a convenience. freeze() WRITES the manifest it builds, so a compare() that
# reloads from disk afterwards compares the rebuild against itself and passes unconditionally.
# The first version of this file did exactly that: it reported "0 differences" for all five
# rerank configs while C6 on disk had changed by 232 lines. That is the fifth tautological
# check found in this repository, and the first one written after the rule that exists to
# prevent them.
COMMITTED_SNAPSHOT = {c: fz.load(c) for c in COMMITTED}
# Captured with the snapshot. If the snapshot were ever moved after a rebuild this would be
# non-zero, which is what makes check [1b] falsifiable. The first version of [1b] asserted
# that the snapshot contained "config_id" and "value_tokens_added" -- both of which freeze()
# writes unconditionally, so a late snapshot satisfied it identically. That was a SIXTH
# self-comparison, written in the same session that fixed the fifth, inside the guard meant
# to prevent it.
SNAPSHOT_TAKEN_AFTER_N_FREEZES = fz.FREEZE_CALLS

# Keys the builder gained AFTER C1 and C2 were frozen. The rebuilt manifests carry them and
# the committed C1/C2 do not. This is a recording difference, not a retrieval one -- every
# entry field reproduces exactly. Exempted ONLY where the committed manifest lacks the key
# altogether: a late key whose VALUE disagrees is still a difference, so a real divergence
# cannot hide behind the exemption.
LATE_HEADER_KEYS = {"column_narrowing", "cross_encoder", "reranked", "union_top_k_each"}


def compare(config_id, built):
    """Entry-for-entry diff against the committed manifest as it was BEFORE the rebuild."""
    want = COMMITTED_SNAPSHOT[config_id]
    diffs = []
    for key in ("budget", "prompt_overhead", "k", "rrf_k", "chunk_count",
                "chunk_checksum", "question_order_hash", "reranked", "column_narrowing",
                "register_pinned", "exemplars_n", "exemplar_block_gemini",
                "value_sampling", "value_columns", "value_tables"):
        if key not in want and key in LATE_HEADER_KEYS:
            continue                      # key did not exist when this manifest was frozen
        if want.get(key) != built.get(key):
            diffs.append(f"header {key}: committed {want.get(key)!r} != rebuilt {built.get(key)!r}")
    if set(want["entries"]) != set(built["entries"]):
        diffs.append("entry id sets differ")
        return diffs
    # EVERY field, not a chosen subset. Checking only the fields the rebuild was expected
    # to get right is how a recording drift hides: the first version of this compared five
    # fields, passed, and the manifest on disk had still changed -- fused_top had silently
    # become the k-capped list instead of the full fused ranking.
    for qid in want["entries"]:
        a, b = want["entries"][qid], built["entries"][qid]
        for field in sorted(set(a) | set(b)):
            if a.get(field) != b.get(field):
                diffs.append(f"{qid}.{field}: committed {a.get(field)!r} != rebuilt {b.get(field)!r}")
    return diffs


def header_delta(config_id, built):
    want = COMMITTED_SNAPSHOT[config_id]
    extra = {k for k in built if k != "entries"} - {k for k in want if k != "entries"}
    missing = {k for k in want if k != "entries"} - {k for k in built if k != "entries"}
    return extra, missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerank-family", action="store_true",
                    help="also rebuild C4/C4R/C5a/C5b/C6 (~46 min: one shared rerank pass)")
    args = ap.parse_args()
    print("freeze reproducibility\n")

    # [1] Fails if a committed manifest has no entry in CONFIGS -- the exact defect this
    #     file exists for. Removing "C6" from CONFIGS makes it fail.
    missing = [c for c in COMMITTED if c not in fz.CONFIGS]
    check(1, f"every committed manifest has a builder (missing: {missing or 'none'})",
          not missing)

    # [1b] Fails if the snapshot is ever taken after a rebuild. Guards the tautology
    #      directly: if freeze() had already run, the snapshot would equal the rebuild and
    #      every later check would pass for free.
    # [1b] Fails if the snapshot is ever taken after a rebuild. Failing input: move the
    #      COMMITTED_SNAPSHOT assignment below any fz.freeze() call and this reads non-zero.
    check("1b", f"snapshot taken before any rebuild "
                f"(freeze calls at snapshot time: {SNAPSHOT_TAKEN_AFTER_N_FREEZES})",
          SNAPSHOT_TAKEN_AFTER_N_FREEZES == 0)

    # [2] Fails if the CLI stops wiring retrieval -- deleting the corpus_provider block in
    #     orchestrator.main() makes it fail.
    import inspect
    src = inspect.getsource(orch.main)
    check(2, "the CLI passes corpus_provider and exemplar_block",
          "corpus_provider" in src and "exemplar_block" in src)

    # [3] THE REAL CHECK. Fails if any freeze parameter drifts, if the chunker changes, if
    #     the embedding model moves, or if the budget-fill order changes. Perturbing
    #     CONFIGS["C1"]["k"] to 6 makes it fail on chunks for most questions.
    # Both cross-encoder-free configs, so the default run covers everything it can afford
    # to. C2 was omitted from the first version of this file and nothing rebuilt it.
    for cfg in ("C1", "C2"):
        print(f"      rebuilding {cfg} from source (no cross-encoder)...", flush=True)
        _, built = fz.freeze(cfg, write=False)   # never mutate the artifact under test
        diffs = compare(cfg, built)
        check(f"3:{cfg}", f"rebuilt {cfg} matches the committed manifest on EVERY entry "
                          f"field ({len(diffs)} differences)", not diffs)
        for d in diffs[:10]:
            print(f"        {d}")

        # Fails if the rebuild drops a header key the committed manifest has, or adds one
        # outside the known late set. `missing` is checked separately, so widening
        # LATE_HEADER_KEYS cannot rescue a rebuild that stopped emitting a key.
        extra, missing = header_delta(cfg, built)
        check(f"3b:{cfg}", f"{cfg} header delta is only the known late keys "
                           f"(extra {sorted(extra)}, missing {sorted(missing)})",
              not missing and extra <= LATE_HEADER_KEYS)

    # [4] Opt-in. One cross-encoder pass shared across the five rerank configs.
    if args.rerank_family:
        from configs import rerank_cross_encoder as rerank_mod
        from retrieval import retriever as retr_mod
        from core import gold_questions as gold_spec
        r = retr_mod.Retriever()
        RR = rerank_mod.Reranker(r)
        revision = RR.revision()
        print("      one shared rerank pass over 55 questions...", flush=True)
        order = {}
        for qid in orch.QUESTION_ORDER:
            q = gold_spec.PROSE[qid]["q"]
            o, _, _ = RR.rerank(q, r.rrf(r.bm25_ranking(q), r.dense_ranking(q)))
            order[qid] = o
        for cfg in ("C4", "C4R", "C5a", "C5b", "C6", "C5n"):
            _, b = fz.freeze(cfg, rerank_order=order, rerank_revision=revision,
                             write=False)   # never mutate the artifact under test
            d = compare(cfg, b)
            ex, mi = header_delta(cfg, b)
            check(f"4:{cfg}", f"rebuilt {cfg} matches committed ({len(d)} entry differences, "
                              f"header extra {sorted(ex)}, missing {sorted(mi)})",
                  not d and not mi and ex <= LATE_HEADER_KEYS)
            for x in d[:5]:
                print(f"        {x}")
    else:
        print("  [4] SKIPPED  rerank family (pass --rerank-family; ~46 min)")

    print(f"\n{'ALL CHECKS PASS' if not FAILS else f'FAILED: {FAILS}'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
