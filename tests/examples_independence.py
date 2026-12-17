"""
tests/examples_independence.py — the independence contract, asserted.

Every check drives the SAME predicate with a real corpus and with a planted violation, so
each has an input that genuinely fires. A check whose failing input passes by construction is
not a test — this repository has four of those in its history and does not want a fifth.

The planted violations are built HERE from eval/reference/ deliberately: this file is the
checker, not the authoring session. The authoring session never sees these.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import duckdb                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from grading import grader                                             # noqa: E402
import sqlglot                                             # noqa: E402
from configs import examples_block as ex                         # noqa: E402

DB = os.path.join(ROOT, "warehouse", "wine.duckdb")
problems = []


def check(label, ok, detail=""):
    print(f"    {label:62} {'OK' if ok else 'PROBLEM'}  {detail}")
    if not ok:
        problems.append(f"{label}: {detail}")


# ---------------- the three predicates ---------------- #

def result_collisions(exemplars, con, ref_results):
    """EXECUTED comparison. An exemplar that reproduces a reference's result set is the
    answer key regardless of how its SQL is spelled, so text comparison would miss it."""
    out = []
    for e in exemplars:
        try:
            rows = grader.normalize(grader.run_sql(con, e["sql"])[0], 2)
        except Exception:
            continue                      # a broken exemplar is caught by its own check
        for qid, ref in ref_results.items():
            if rows == ref:
                out.append((e.get("id", "?"), qid))
    return out


def question_overlaps(exemplars):
    """Content-token overlap against every gold question, ceiling fixed before the corpus."""
    out = []
    for e in exemplars:
        et = ex.content_tokens(e["question"])
        for qid, spec in gold_questions.PROSE.items():
            shared = et & ex.content_tokens(spec["q"])
            if len(shared) > ex.MAX_QUESTION_OVERLAP:
                out.append((e.get("id", "?"), qid, sorted(shared)))
    return out


def _fingerprint(sql):
    """Normalised SQL text via sqlglot. Catches verbatim and whitespace/case-reformatted
    copies of a reference.

    CORRECTED 2026-08-21. This docstring previously claimed the fingerprint was "insensitive
    to aliases, literals and whitespace" so that "a near-paraphrase has the same fingerprint
    even when every identifier alias differs". **That is false, and the check below now
    demonstrates it**: renaming a reference's alias changes the fingerprint and [4] does not
    fire. The claim went unverified because the check that named it planted the reference
    verbatim.

    The contract still holds, because [2] is the guard that matters: an alias-renamed
    reference is caught by EXECUTING it and comparing results. [4] is a cheap first filter,
    not the disjointness guarantee. Asserted both ways below, so the limitation cannot drift
    back into a claim."""
    try:
        tree = sqlglot.parse_one(sql, read="duckdb")
    except Exception:
        return None
    return sqlglot.exp.Expression.sql(tree, dialect="duckdb", normalize=True,
                                      comments=False, pretty=False).lower()


def ast_collisions(exemplars, ref_sql):
    out = []
    for e in exemplars:
        f = _fingerprint(e["sql"])
        if f is None:
            continue
        for qid, r in ref_sql.items():
            if f == _fingerprint(r):
                out.append((e.get("id", "?"), qid))
    return out


def main():
    print("=" * 60)
    print("STAGE 6 VALIDATION — exemplar independence contract")
    print("=" * 60)

    corpus = ex.load()
    con = duckdb.connect(DB, read_only=True)
    answerable = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
    ref_sql = {q: grader.load_reference_sql(q) for q in answerable}
    ref_results = {}
    for q, s in ref_sql.items():
        try:
            ref_results[q] = grader.normalize(grader.run_sql(con, s)[0], 2)
        except Exception:
            pass

    print(f"[1] corpus: {len(corpus)} exemplars, {len(ref_results)} reference results loaded")
    if not corpus:
        print("    (no corpus yet — the cleared session has not authored it)")

    print("[2] no exemplar reproduces a reference RESULT (executed):")
    check("the real corpus is clean", not result_collisions(corpus, con, ref_results),
          str(result_collisions(corpus, con, ref_results)[:2]))
    # FAILING INPUT: an exemplar that IS a reference, spelled differently
    victim = "B02"
    planted = [{"id": "PLANT-result", "question": "Which growers are Italian?",
                "sql": "SELECT producer_id, producer_name FROM producer "
                       "WHERE country_of_origin = 'ITA' ORDER BY 1",
                "teaches": "planted"}]
    check("a re-spelled reference query is caught",
          bool(result_collisions(planted, con, ref_results)),
          f"planted against {victim}")

    print("[3] no exemplar question overlaps a gold question beyond common vocabulary:")
    check("the real corpus is clean", not question_overlaps(corpus),
          str(question_overlaps(corpus)[:1]))
    # CORRECTED 2026-08-24. This check was labelled "a paraphrased gold question is caught"
    # and planted gold_questions.PROSE["T02"]["q"] VERBATIM, so it could only fail if T02 had <= 4
    # content tokens. Same defect [4] was corrected for; sixth self-comparison in the
    # repository (docs/limitations.md, "Checks that can't fail"). Corrected by asserting BOTH directions, so
    # what the gate can and cannot do is on the record instead of implied.
    gq = gold_questions.PROSE["T02"]["q"]

    # (a) A LEXICAL near-copy IS caught: reworded, reordered, same nouns. Failing input:
    #     swap the nouns out, which is exactly case (b).
    near_copy = ("How many completed visits did each territory get in the third quarter of "
                 "last year, going by the patch the rep held then?")
    assert near_copy != gq, "the planted question must not be the gold string"
    check("a lexical near-copy of a gold question IS caught",
          bool(question_overlaps([{"id": "PLANT-near", "question": near_copy,
                                   "sql": "SELECT 1", "teaches": "planted"}])))

    # (b) A SEMANTIC paraphrase is NOT caught, and that is asserted as a limitation rather
    #     than left to be discovered. Overlap is lexical: change the vocabulary and the gate
    #     goes quiet even though the question means the same thing. The disjointness
    #     guarantee does not rest here -- [2] executes the SQL and compares results.
    semantic = ("In the closing three months of the prior twelve, what number of finished "
                "calls did each area receive, based on who was assigned to it then?")
    check("LIMITATION asserted: a semantic paraphrase is NOT caught (overlap is lexical)",
          not question_overlaps([{"id": "PLANT-sem", "question": semantic,
                                  "sql": "SELECT 1", "teaches": "planted"}]))

    print("[4] no exemplar SQL matches a reference AST fingerprint:")
    check("the real corpus is clean", not ast_collisions(corpus, ref_sql),
          str(ast_collisions(corpus, ref_sql)[:1]))
    # NOT A FAILING-INPUT TEST, and no longer labelled as one. This is
    # _fingerprint(x) == _fingerprint(x): the same function over the same string, which can
    # only fail if sqlglot cannot parse T39. It pins that the comparison is wired up at all.
    # The real evidence for [4] is the alias-rename pair below (negative) plus [2] (positive),
    # and saying so is the correction -- the check used to claim more than it did.
    check("wiring pin (not a failing-input test): identical SQL collides with itself",
          bool(ast_collisions([{"id": "PLANT-ast", "question": "unrelated",
                                "sql": ref_sql["T39"], "teaches": "planted"}], ref_sql)))
    # FAILING INPUT 2: the SAME reference with every alias renamed. This is what _fingerprint
    # claims to be insensitive to, and the earlier draft of this check planted the verbatim
    # query while labelling itself alias-renamed — so the claim was never tested.
    aliased = ("SELECT sum(zz.net_sales_amount) AS total FROM invoice_line AS zz "
               "WHERE zz.invoice_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR "
               "AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY")
    plant = [{"id": "PLANT-alias", "question": "unrelated", "sql": aliased,
              "teaches": "planted"}]
    check("[4] does NOT catch an alias rename — the measured limitation, asserted so it "
          "cannot drift back into a claim", not ast_collisions(plant, ref_sql))
    check("[2] DOES catch it by executing — this is the actual disjointness guard",
          bool(result_collisions(plant, con, ref_results)),
          str(result_collisions(plant, con, ref_results)))

    print("[5] every exemplar executes and is read-only:")
    bad = []
    for e in corpus:
        ok, why = grader.check_statement(e["sql"])
        if not ok:
            bad.append((e.get("id"), why))
    check("all exemplars pass the read-only gate", not bad, str(bad[:2]))
    check("a non-SELECT exemplar would be caught",
          not grader.check_statement("DROP TABLE producer")[0])

    print("[6] class coverage:")
    covered = {e.get("teaches_class") for e in corpus}
    check("every exemplar declares one of the six classes",
          all(c in ex.CLASSES for c in covered) if corpus else True, str(sorted(covered)))

    con.close()
    print("=" * 60)
    if problems:
        print(f"STAGE 6 VALIDATION: PROBLEM — {len(problems)} check(s) failed")
        for p in problems:
            print(f"  {p}")
        sys.exit(1)
    print("STAGE 6 VALIDATION: PASS")


if __name__ == "__main__":
    main()
