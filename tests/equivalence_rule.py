"""
eval/audit/test_equivalence.py — checks for rule E1.

Every check below names the input that would make it fail. A check with no such input is not
a check, and four in this repository once passed by construction.

Run: python3 eval/audit/test_equivalence.py
"""
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions as gold_spec                      # noqa: E402
from grading import grader as harness                        # noqa: E402
from grading import equivalence as eq   # noqa: E402

DB = os.path.join(ROOT, "warehouse", "wine.duckdb")
FAILS = []


def check(n, desc, ok):
    print(f"  [{n}] {'PASS' if ok else 'FAIL'}  {desc}")
    if not ok:
        FAILS.append(n)


def rows(pairs):
    """Normalized single-column result from a list of values."""
    return harness.normalize([(v,) for v in pairs])


def main():
    con = duckdb.connect(DB, read_only=True)
    print("rule E1 — entity identifier substitution\n")

    # [1] Fails if the trigger stops selecting the one question it was derived to reach.
    check(1, "trigger fires on T21 (asks 'who', names no output attribute)",
          eq.triggers(gold_spec.PROSE["T21"]["q"]))

    # [2] Fails if FORM_NAMED is dropped or weakened: every one of these names its attribute,
    #     so the reference's rendering is the question's rendering and E1 must not adjudicate.
    named = ["T03", "T08", "T22", "T38", "B02", "B04", "R03"]
    check(2, f"trigger excludes the {len(named)} questions that name their output attribute",
          not any(eq.triggers(gold_spec.PROSE[q]["q"]) for q in named))

    # [3] Fails if the trigger widens to questions that ask for values rather than entities.
    selected = [q for q, v in gold_spec.PROSE.items() if eq.triggers(v["q"])]
    check(3, f"applied blind to all 49 the trigger selects exactly ['T21'] (got {selected})",
          selected == ["T21"])

    # [4] The live case. Fails if the witness search cannot rename FR000000000009 -> Rep 9
    #     via field_representative's primary key and a non-key attribute.
    w = eq.witness(con, rows(["FR000000000009"]), rows(["Rep 9"]))
    check(4, f"witness found for the T21 renaming: {w}",
          w is not None and w[0] == "field_representative" and w[1] == "field_representative_id")

    # [5] THE GUARD. line_manager_representative_id sits on the same row as the rep and would
    #     witness a candidate that returned a DIFFERENT PERSON. It is a foreign key, so it is
    #     not an attribute of this entity. Fails if the is_key=='no' restriction is removed.
    mgr = con.execute("SELECT line_manager_representative_id FROM field_representative "
                      "WHERE field_representative_id = 'FR000000000009'").fetchone()[0]
    if mgr is None:
        check(5, "SKIPPED - rep 9 has no line manager; guard untested", False)
    else:
        check(5, f"foreign-key column rejected as a witness (candidate returned {mgr!r})",
              eq.witness(con, rows(["FR000000000009"]), rows([mgr])) is None)

    # [6] THE INJECTIVITY GUARD, with an input that really reaches it. Twelve reps share
    #     full_name = 'OPEN POSITION' (the unfilled-position convention), so the image
    #     multiset EQUALS the candidate multiset and the only thing rejecting it is the
    #     injectivity test. Verified by mutation: drop that test and witness() returns
    #     ('field_representative', 'field_representative_id', 'full_name').
    #     The first version used two arbitrary reps against ["Rep 9", "Rep 9"], which the
    #     multiset comparison rejected first -- so the guard was never exercised and the
    #     check passed with the guard removed.
    dup = con.execute(
        "SELECT field_representative_id FROM field_representative "
        "WHERE full_name = 'OPEN POSITION' ORDER BY 1 LIMIT 2").fetchall()
    dup_ids = [r[0] for r in dup]
    check(6, f"many-to-one collapse rejected ({dup_ids} both named 'OPEN POSITION')",
          len(dup_ids) == 2 and
          eq.witness(con, rows(dup_ids), rows(["OPEN POSITION", "OPEN POSITION"])) is None)

    # [7] NOT a guard test, and no longer labelled as one. With the row-count test removed
    #     the multiset comparison rejects this anyway, so there is no input that isolates
    #     the guard. It pins the BEHAVIOUR -- differing cardinality is never equivalent --
    #     and the description says so rather than claiming to test the early return.
    check(7, "behaviour pin (not a guard test): differing cardinality is never equivalent",
          eq.witness(con, rows(["FR000000000009"]), rows(["Rep 9", "Rep 8"])) is None)

    # [8] Fails if a value with no witness anywhere in the schema is admitted.
    check(8, "unrelated candidate value rejected (no witnessing column exists)",
          eq.witness(con, rows(["FR000000000009"]), rows(["NOT_A_VALUE_IN_THIS_SCHEMA"])) is None)

    # [9] NOT a guard test either, and relabelled. No non-key column anywhere in the schema
    #     carries the value 'FR000000000009', so with the identity short-circuit removed the
    #     witness search finds nothing and returns None regardless. It pins the direction
    #     property -- E1 admits only, never withdraws -- which is what the re-grade's
    #     [SUPERSET] assertion enforces for real, over all 3,135 records.
    check(9, "behaviour pin (not a guard test): identical results are not re-adjudicated; "
             "the real enforcement is equivalence_regrade.py's [SUPERSET] assertion",
          eq.witness(con, rows(["FR000000000009"]), rows(["FR000000000009"])) is None)

    # [10] Fails if E1 is applied without its trigger — the whole point is that the question
    #      text gates it. T22 asks for the same entity and names 'the rep id'.
    check(10, "equivalent() refuses the same renaming on T22, which names its attribute",
          not eq.equivalent(con, gold_spec.PROSE["T22"]["q"],
                            rows(["FR000000000009"]), rows(["Rep 9"])))

    print(f"\n{'ALL CHECKS PASS' if not FAILS else f'FAILED: {FAILS}'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
