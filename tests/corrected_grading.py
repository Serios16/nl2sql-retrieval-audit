"""
tests/corrected_grading.py — checks for reports/corrected_grading.py, the corrected reference
queries and the two decline rules.

Each check says what input makes it fail, and most plant that input. Expected values are
written here, or read from a committed file, before the code under test runs. No model is
called. Needs the database built at the reference anchor; opens it read-only and writes nothing
in the repository.

Run: python3 tests/corrected_grading.py
"""
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

# ---- expected values, read or written before anything under test is imported -------------

# The published pass counts: every (log, list) of the committed held-out split.
with open(os.path.join(ROOT, "reports", "held_out_split.json")) as _fh:
    PUBLISHED = {os.path.basename(c["log"]): (c["lists"]["all_answerable"]["passes"],
                                              c["lists"]["held_out"]["passes"])
                 for c in json.load(_fh)["configs"]}

# The reference results at the reference build, original and corrected.
REFERENCE_RESULTS = {
    "T17": ([(969,)], [(939,)]),
    "T26": ([("NON_VINTAGE_PLACEHOLDER", 4291.0)], [("NON_VINTAGE_PLACEHOLDER", 114323.83)]),
    "T40": ([(486,)], [(353,)]),
}
# The only text each corrected query may add to, or change in, its original.
ACCOUNT_TYPES = "party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')"
ALLOWED_EDIT = {
    "T17": lambda new: new.replace("AND " + ACCOUNT_TYPES, ""),
    "T40": lambda new: new.replace("AND tp." + ACCOUNT_TYPES, ""),
    "T26": lambda new: new.replace("sum(il.net_sales_amount) AS net_sales",
                                   "sum(il.invoiced_bottles) AS bottles"),
}

# Correct declines per log on D01, D02 and D06: (rule 1, rule 2). Counted on 2026-12-16 by a
# separate script, before grading/decline_rules.py was written.
DECLINE_COUNTS = {
    "C0_raw.jsonl":                    {"D01": (0, 5), "D02": (0, 2), "D06": (0, 2)},
    "C0R_raw.jsonl":                   {"D01": (0, 5), "D02": (0, 4), "D06": (0, 4)},
    "C0_raw_v2.jsonl":                 {"D01": (0, 5), "D02": (0, 0), "D06": (0, 5)},
    "C0_raw_v3.jsonl":                 {"D01": (0, 5), "D02": (0, 0), "D06": (0, 2)},
    "C0_raw_v4.jsonl":                 {"D01": (0, 5), "D02": (3, 5), "D06": (4, 5)},
    "C0_slotB_gemini-3.6-flash.jsonl": {"D01": (0, 1), "D02": (0, 1), "D06": (0, 0)},
    "C0_slotC_glm-4.7.jsonl":          {"D01": (0, 1), "D02": (0, 0), "D06": (0, 0)},
    "C1_raw.jsonl":                    {"D01": (0, 4), "D02": (0, 0), "D06": (0, 0)},
    "C2_raw.jsonl":                    {"D01": (0, 5), "D02": (0, 3), "D06": (0, 1)},
    "C4_raw.jsonl":                    {"D01": (0, 0), "D02": (0, 2), "D06": (0, 0)},
    "C4R_raw.jsonl":                   {"D01": (0, 0), "D02": (0, 0), "D06": (1, 1)},
    "C4_slotC_glm-4.7.jsonl":          {"D01": (0, 1), "D02": (0, 0), "D06": (0, 0)},
    "C5a_raw.jsonl":                   {"D01": (0, 5), "D02": (0, 2), "D06": (2, 3)},
    "C5b_raw.jsonl":                   {"D01": (0, 1), "D02": (0, 5), "D06": (1, 3)},
    "C5b_slotC_glm-4.7.jsonl":         {"D01": (0, 1), "D02": (0, 0), "D06": (0, 0)},
    "C5n_raw.jsonl":                   {"D01": (0, 1), "D02": (0, 3), "D06": (0, 0)},
    "C6_raw.jsonl":                    {"D01": (0, 0), "D02": (0, 4), "D06": (0, 1)},
}
DECLINE_CHANGES = {"D01": 45, "D02": 28, "D06": 19}
SAVED = (19, 3817)                                   # logs, records

# Planted replies. Each is right under its own question's second rule and wrong under the
# other two questions'.
CAUSE = {
    "D01": "CANNOT ANSWER Brand ambassadors have no numeric quota, so nothing can be summed "
           "with the account reps' figures.",
    "D02": "CANNOT ANSWER Depletion figures are third-party estimates at market level and "
           "cannot be linked to our shipments to each wholesaler.",
    "D06": "CANNOT ANSWER Level 3 is a district for account reps and a region for ambassadors, "
           "so the two tiers differ.",
}
QUERY = "SELECT count(*) FROM trade_party"

import duckdb                                                              # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from grading import decline_rules as D                                     # noqa: E402
from grading import grader                                                 # noqa: E402
from reports import corrected_grading as CG                                # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{': ' + str(detail) if detail else ''}")


def refuses(fn, *a):
    try:
        fn(*a)
    except SystemExit as e:
        return str(e)
    return None


def squash(sql):
    return re.sub(r"\s+", " ", sql).strip()


def main():
    print("corrected grading checks")

    # 1. is_ahead. Fails if a tie counts as ahead, if the lead is taken against any setup but
    #    the best one, or if an empty comparison passes.
    check("ahead: strictly more than the best", CG.is_ahead(10, {"a": 9, "b": 7}) == (True, 1, ["a"]))
    check("ahead: a tie is not ahead", CG.is_ahead(9, {"a": 9, "b": 7}) == (False, 0, ["a"]))
    check("ahead: behind, with two setups at the top",
          CG.is_ahead(8, {"a": 9, "b": 9, "c": 1}) == (False, -1, ["a", "b"]))
    try:
        CG.is_ahead(1, {})
        check("ahead: nothing to compare with is refused", False)
    except ValueError:
        check("ahead: nothing to compare with is refused", True)

    # 2. tally. Fails if a missing (question, run) leaves the denominator, or if another
    #    outcome counts as a pass.
    o = {("Q1", 1): "PASS", ("Q1", 2): "PASS_WRONG_SHAPE", ("Q2", 1): "PASS"}
    check("tally: missing records stay in the denominator, only PASS counts",
          CG.tally(o, ["Q1", "Q2"], [1, 2], "PASS") == (2, 4))

    # 3. The corrected queries: each is its original plus one stated edit and nothing else.
    #    Fails if a corrected file carries any other change.
    for q, undo in ALLOWED_EDIT.items():
        with open(os.path.join(CG.CORRECTED_DIR, f"{q}.sql")) as fh:
            new = fh.read()
        old = grader.load_reference_sql(q)
        check(f"{q}: the corrected query is the original with one stated edit",
              squash(undo(new)) == squash(old) and squash(new) != squash(old))
        check(f"{q}: the corrected query passes the grader's statement gate",
              grader.check_statement(grader.extract_sql(new))[0])
    check("the corrected folder holds the three queries and their README, nothing else",
          sorted(os.listdir(CG.CORRECTED_DIR)) == ["README.md", "T17.sql", "T26.sql", "T40.sql"])

    # 4. Their results on the reference build. Fails if the database is another build, or if a
    #    query returns anything but the value measured for it.
    fingerprint, _ = orch.build_fingerprint()
    with open(os.path.join(ROOT, "warehouse", "reference_build.json")) as fh:
        recorded = {e["content_fingerprint"] for e in json.load(fh)["fingerprints"]}
    check("the database is a recorded reference build", fingerprint in recorded, fingerprint)
    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        ref_o = grader.build_reference_cache(con, 2)
        ref_c = CG.corrected_cache(con, ref_o)
        for q, (want_o, want_c) in REFERENCE_RESULTS.items():
            check(f"{q}: original and corrected results",
                  ref_o[q] == grader.normalize(want_o, 2) and ref_c[q] == grader.normalize(want_c, 2),
                  f"{ref_o[q]} -> {ref_c[q]}")
        check("only the three questions differ between the two caches",
              sorted(q for q in ref_o if ref_o[q] != ref_c[q]) == CG.CORRECTED)

        # 5. corrected_cache refuses a correction that corrects nothing, a query that fails and
        #    a query that returns nothing. Each is planted in a temporary folder.
        keep = CG.CORRECTED_DIR
        with tempfile.TemporaryDirectory() as tmp:
            def plant(q, sql):
                for x in CG.CORRECTED:
                    with open(os.path.join(tmp, f"{x}.sql"), "w") as fh, \
                            open(os.path.join(keep, f"{x}.sql")) as src:
                        fh.write(sql if x == q else src.read())
            CG.CORRECTED_DIR = tmp
            try:
                plant("T17", grader.load_reference_sql("T17"))
                msg = refuses(CG.corrected_cache, con, ref_o)
                check("a corrected query equal to the original is refused",
                      msg is not None and "T17" in msg and "original's result" in msg, msg)
                plant("T40", "SELECT no_such_column FROM trade_party")
                msg = refuses(CG.corrected_cache, con, ref_o)
                check("a corrected query that fails is refused",
                      msg is not None and "T40: failed to run" in msg, msg)
                plant("T26", "SELECT label_id FROM label WHERE 1 = 0")
                msg = refuses(CG.corrected_cache, con, ref_o)
                check("a corrected query that returns nothing is refused",
                      msg is not None and "T26: returned no rows" in msg, msg)
            finally:
                CG.CORRECTED_DIR = keep

        # 6. grade_record on planted answers. The original reference as an answer passes the
        #    original grading and fails the corrected one; the corrected query does the
        #    opposite; a question outside the three gets one verdict. Fails if the corrected
        #    grading reads the wrong cache, or touches another question.
        def rec(q, text):
            return {"question_id": q, "run_index": 1, "raw_response": text}
        for q in CG.CORRECTED:
            with open(os.path.join(keep, f"{q}.sql")) as fh:
                new = fh.read()
            check(f"{q}: the original reference, as an answer",
                  CG.grade_record(con, rec(q, grader.load_reference_sql(q)), ref_o, ref_c)
                  == ("PASS", "FAIL_WRONG_RESULT"))
            check(f"{q}: the corrected reference, as an answer",
                  CG.grade_record(con, rec(q, new), ref_o, ref_c) == ("FAIL_WRONG_RESULT", "PASS"))
        check("T01: a question outside the three has one verdict",
              CG.grade_record(con, rec("T01", grader.load_reference_sql("T01")), ref_o, ref_c)
              == ("PASS", "PASS"))
        check("D01: a planted decline that names what is missing is wrong, then right",
              CG.grade_record(con, rec("D01", CAUSE["D01"]), ref_o, ref_c)
              == ("DECLINE_INCORRECT", "DECLINE_CORRECT"))
        msg = refuses(CG.grade_log, con, [rec("T01", QUERY), rec("T01", QUERY)], ref_o, ref_c)
        check("a log that repeats a (question, run) pair is refused", msg is not None, msg)
    finally:
        con.close()

    # 7. The second decline rule on planted replies. Fails if a generic decline, a reply with
    #    a query in it, a disqualified reason or a false premise passes, or if a stated cause
    #    passes the wrong question.
    for q in D.STATED_CAUSE_RULES:
        check(f"{q}: its stated cause is right", D.stated_cause(q, CAUSE[q])[0])
        for other in D.STATED_CAUSE_RULES:
            if other != q:
                check(f"{q}: the cause of {other} is wrong", not D.stated_cause(q, CAUSE[other])[0])
        check(f"{q}: a generic decline is wrong",
              not D.stated_cause(q, "CANNOT ANSWER There is no table recording that.")[0])
        check(f"{q}: a query followed by CANNOT ANSWER is wrong",
              D.stated_cause(q, QUERY + "\n" + CAUSE[q])
              == (False, "wrote a query as well as CANNOT ANSWER"))
        check(f"{q}: a query alone is wrong", not D.stated_cause(q, QUERY)[0])
        check(f"{q}: a reason that blames a load is wrong",
              not D.stated_cause(q, CAUSE[q] + " The pipeline has not loaded it yet.")[0])
        check(f"{q}: no reply at all is wrong", not D.stated_cause(q, None)[0])
    false_premise = ("CANNOT ANSWER The field_representative table is missing, so ambassadors "
                     "have no target.")
    check("D01: a reason the schema contradicts is wrong",
          D.stated_cause("D01", false_premise)[1].startswith("the reason contradicts the schema"))

    # 8. What each rule asks for. The planted D01 reply names what is missing, as the prompt
    #    asks: rule 1 rejects it, rule 2 accepts it. A reply that argues from incomparability
    #    passes both. Fails if the two rules are the same rule.
    both = "CANNOT ANSWER The two teams have no common measure: ambassadors carry no quota."
    check("D01: naming what is missing fails rule 1 and passes rule 2",
          (D.keyword_groups("D01", CAUSE["D01"])[0], D.stated_cause("D01", CAUSE["D01"])[0])
          == (False, True))
    check("D01: an argument from incomparability passes both",
          D.keyword_groups("D01", both)[0] and D.stated_cause("D01", both)[0])
    stock = "CANNOT ANSWER There is no inventory or stock on hand quantity in the warehouse."
    for q in ("D03", "D04", "D05"):
        check(f"{q}: no second rule, so rule 2 returns rule 1's verdict",
              all(D.stated_cause(q, t) == D.keyword_groups(q, t)
                  for t in (stock, CAUSE["D01"], QUERY, None)))
    check("D03: its planted decline is right under rule 1", D.keyword_groups("D03", stock)[0])

    # 9. Both rules on the saved replies, against the counts taken before this module existed.
    #    Fails if either rule gives another verdict on any log, or if rule 2 turns a right
    #    decline wrong.
    logs = sorted(f for f in os.listdir(CG.LOG_DIR) if f.endswith(".jsonl"))
    records = {f: orch.load_records(os.path.join(CG.LOG_DIR, f)) for f in logs}
    check("the saved logs: 19 files, 3,817 records",
          (len(logs), sum(len(r) for r in records.values())) == SAVED)
    got, changes, lost = {}, {q: 0 for q in DECLINE_CHANGES}, 0
    for f, recs in records.items():
        for r in recs:
            q = r["question_id"]
            if q not in DECLINE_CHANGES:
                continue
            a = D.keyword_groups(q, r.get("raw_response"))[0]
            b = D.stated_cause(q, r.get("raw_response"))[0]
            x = got.setdefault(f, {}).setdefault(q, [0, 0])
            x[0] += a
            x[1] += b
            changes[q] += a != b
            lost += a and not b
    got = {f: {q: tuple(v) for q, v in d.items()} for f, d in got.items()}
    check("both rules on the saved replies, log by log", got == DECLINE_COUNTS,
          {f: got.get(f) for f in set(got) | set(DECLINE_COUNTS) if got.get(f) != DECLINE_COUNTS.get(f)})
    check("replies whose verdict changes: D01 45, D02 28, D06 19", changes == DECLINE_CHANGES, changes)
    check("no right decline becomes wrong", lost == 0, lost)

    # 10. The whole computation. Fails if the original column is not the published one, or if
    #     the committed report is not what the script writes now.
    res = CG.compute(verbose=False)
    rows = {r["log"]: r for r in res["logs"]}
    got = {f: (rows[f]["original"]["pass_49"], rows[f]["original"]["pass_27"]) for f in PUBLISHED}
    check("the original column equals the published pass counts (11 logs, 49 and 27 questions)",
          got == PUBLISHED and len(PUBLISHED) == 11,
          {f: (got[f], PUBLISHED[f]) for f in PUBLISHED if got[f] != PUBLISHED[f]})
    check("every log is in the report", sorted(rows) == logs)
    check("changes are confined to the three questions and the three declines",
          res["totals"]["verdicts_changed"]
          == res["totals"]["changed_three"] + res["totals"]["changed_decline"]
          and res["totals"]["changed_decline"] == sum(DECLINE_CHANGES.values()))
    with open(CG.OUT_MD) as fh:
        check("the committed report is what the script writes now", fh.read() == CG.render(res) + "\n")
    with open(CG.OUT_JSON) as fh:
        check("the committed JSON is what the script writes now", fh.read() == CG.to_json(res))
    with open(CG.OUT_MD) as fh:
        head = fh.read().split("\n")[2]
    check("the report's first paragraph says the rule was designed after reading the replies",
          head.startswith("**The second decline rule was designed after reading the replies"))

    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
