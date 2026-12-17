"""
tests/filler_block_checks.py — checks for C5n's neutral block.

Every check names the input that would make it fail. Two traps specific to THIS test were
named in the plan before it was written, because six self-comparing checks have been found in
this repository and three of them were written inside the sessions fixing the previous one
(`docs/limitations.md`, "Checks that can't fail"):

  THE TOKEN TRAP. Sizing the block with a tokenizer and then asserting its size with the same
  tokenizer is X == X: it would pass on a block of any length if the tokenizer were wrong. The
  expected value here comes from the PROVIDER — the measured prompt_tokens delta against C4 —
  and check [1] is a stored constant that the run-1 gate re-checks against live records. The
  cl100k proxy says 1,280 for this block and 1,079 for the exemplar block it replaces; it is
  151 high on prose and 50 low on SQL, so sizing against it would have missed by ~200.

  THE MANIFEST TRAP. If C5n's manifest were produced by copying C4's, "chunks are identical"
  would be trivially true. It is frozen from source and compared to a C4 snapshot taken before
  any freeze ran, with freeze_manifest.FREEZE_CALLS asserted to be 0 at snapshot time.

Run: python3 tests/filler_block_checks.py
"""
import os
import re
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                  # noqa: E402
from generation import prompt as prompt_mod           # noqa: E402
from retrieval import freeze_manifest as fz                   # noqa: E402
from configs import examples_block as ex_mod            # noqa: E402
from configs import filler_block as neutral_mod         # noqa: E402

# Snapshot BEFORE anything can rebuild. See THE MANIFEST TRAP above.
C4_SNAPSHOT = fz.load("C4")
SNAPSHOT_TAKEN_AFTER_N_FREEZES = fz.FREEZE_CALLS

DB = os.path.join(ROOT, "warehouse", "wine.duckdb")
REAL_TOKENS = 1129          # provider-measured, == the exemplar block's cost
FAILS = []


def check(n, desc, ok):
    print(f"  [{n}] {'PASS' if ok else 'FAIL'}  {desc}")
    if not ok:
        FAILS.append(n)


def main():
    blk = neutral_mod.render_block()
    low = blk.lower()
    print("C5n neutral block\n")

    # [0] The manifest-trap guard itself. Failing input: move the snapshot below a freeze().
    check(0, f"C4 snapshot taken before any rebuild (freeze calls: "
             f"{SNAPSHOT_TAKEN_AFTER_N_FREEZES})", SNAPSHOT_TAKEN_AFTER_N_FREEZES == 0)

    # [1] Provider-measured size, stored as a constant and re-checked live by the run-1 gate
    #     (a script not in this repository). Fails if the block text is edited without re-measuring:
    #     the recorded spec and the block would disagree.
    spec = fz.CONFIGS["C5n"]
    check(1, f"spec records the provider-measured size ({spec['block_real_tokens']} real, "
             f"proxy {spec['block_proxy_gemini_est']}) and the budget extends by exactly it "
             f"({spec['budget']} - {spec['extra_overhead']} = "
             f"{spec['budget'] - spec['extra_overhead']})",
          spec["block_real_tokens"] == REAL_TOKENS
          and spec["budget"] - spec["extra_overhead"] == 6500)

    # [2] NO SQL SHAPE. Not "no SQL words": `from` and `where` are ordinary English and appear
    #     in the prose. Banning them would force stilted text, which is out of distribution --
    #     the exact confound lorem ipsum was rejected for. What is forbidden is SQL STRUCTURE.
    #     Fails on a planted "SELECT 1 FROM t".
    sql_shape = re.search(r"\bselect\b[\s\S]*?\bfrom\b", low)
    sql_tokens = [t for t in ("select", "join", "group by", "order by", "sum(", "count(",
                              ";", "--") if t in low]
    check(2, f"no SQL shape (SELECT..FROM: {bool(sql_shape)}; sql tokens: {sql_tokens or 'none'})",
          not sql_shape and not sql_tokens)

    # [3] No schema surface. Fails on a planted `invoice_line` or a bare table name.
    con = duckdb.connect(DB, read_only=True)
    rows = con.execute("SELECT DISTINCT table_name, column_name FROM duckdb_columns() "
                       "WHERE schema_name='main'").fetchall()
    tabs = {t for t, _ in rows}
    cols = {c for _, c in rows}
    underscored = sorted(n for n in (tabs | cols) if "_" in n and n in low)
    bare_tables = sorted(t for t in tabs
                         if "_" not in t and re.search(rf"\b{re.escape(t)}\b", low))
    # Generic English words that happen to be column names (name, type, status, city, ...) are
    # NOT forbidden: they carry no information about this schema, and banning them would
    # distort the prose. Identifiers do carry it, so identifiers are what is checked.
    check(3, f"no schema identifier (underscored: {underscored or 'none'}; "
             f"bare table names: {bare_tables or 'none'})",
          not underscored and not bare_tables)

    # [4] Gold-question overlap, using stage 6's COMMITTED measure
    #     (exemplars.content_tokens, which strips a stopword list) rather than a new one.
    #
    #     THE CEILING CANNOT BE THE COMMITTED ONE, and the reason is measured, not asserted.
    #     exemplars.MAX_QUESTION_OVERLAP is 4 shared tokens, fixed for a ~10-word exemplar
    #     QUESTION. Applied to a ~900-word block it is a category error: the EXEMPLAR BLOCK
    #     ITSELF scores 5 under it, so the committed ceiling would reject the very artifact
    #     that passed stage 6's gate. Widening a threshold to pass is forbidden, so the bar
    #     is not widened -- it is replaced by a comparison against a committed artifact:
    #
    #         the neutral block must be NO MORE question-like than the exemplar block
    #         it replaces, under the identical measure.
    #
    #     That is the property the experiment actually needs: the control must not echo a
    #     gold question more than the treatment does. Fails if the prose drifts toward the
    #     question set. Reaching it required removing `against`, `quarter`, `last`,
    #     `events`, `anyone` and `actually` from the prose.
    tt = ex_mod.content_tokens(blk)
    eb = ex_mod.content_tokens(ex_mod.render_block(ex_mod.load()))
    def worst(tokens):
        return max((len(tokens & ex_mod.content_tokens(v["q"])), q)
                   for q, v in gold_questions.PROSE.items())
    wn, qn = worst(tt)
    we, qe = worst(eb)
    check(4, f"neutral block is no more question-like than the exemplar block "
             f"(neutral {wn} on {qn}, exemplar {we} on {qe})", wn <= we)

    # [4b] The live control: the same measure must FLAG a planted gold question. Without
    #      this, [4] could pass by measuring nothing. Unlike examples_independence.py's "paraphrased"
    #      check, this one is labelled for what it actually plants -- a verbatim question.
    planted = ex_mod.content_tokens(blk + "\n" + gold_questions.PROSE["T02"]["q"])
    wp, _ = worst(planted)
    check("4b", f"the same measure flags a planted verbatim gold question ({wp} > {we})",
          wp > we)

    # [5] Retrieval identity, against the pre-freeze snapshot. Fails if the fill evicts.
    try:
        c5n = fz.load("C5n")
        diff = [q for q in C4_SNAPSHOT["entries"]
                if C4_SNAPSHOT["entries"][q]["chunks"] != c5n["entries"][q]["chunks"]]
        deltas = sorted({c5n["entries"][q]["gemini_est_total"]
                         - C4_SNAPSHOT["entries"][q]["gemini_est_total"]
                         for q in C4_SNAPSHOT["entries"]})
        check(5, f"C5n retrieval identical to C4 ({len(diff)} differing, total deltas {deltas})",
              not diff and deltas == [REAL_TOKENS])
    except FileNotFoundError:
        check(5, "C5n manifest not frozen yet — run retrieval/freeze_manifest.py C5n", False)

    # [6] Rules identity. Fails if a rule body is edited on either side.
    check(6, f"rules_hash(C5n) == rules_hash(C5b) ({prompt_mod.rules_hash('C5n')[:16]})",
          prompt_mod.rules_hash("C5n") == prompt_mod.rules_hash("C5b"))

    # [7] The block is question-invariant, which is what makes its cost a constant.
    a = prompt_mod.render("B01", "C5n", corpus_override="X", exemplar_override=blk)
    b = prompt_mod.render("T21", "C5n", corpus_override="X", exemplar_override=blk)
    check(7, "the block is byte-identical in two different questions' prompts",
          blk in a and blk in b)

    print(f"\n{'ALL CHECKS PASS' if not FAILS else f'FAILED: {FAILS}'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
