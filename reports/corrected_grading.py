"""
reports/corrected_grading.py — every saved log graded twice: as published, and with the
corrected answer key.

No model is called and no answer is regenerated. The saved answers in runs/generation/ are
graded against the database that is built, once with the original answer key and once with the
corrected one, and the two are reported side by side.

ORIGINAL   grading/grader.py as it is: the 49 reference queries of grading/reference/, and the
           decline rule "keyword groups".
CORRECTED  the same, with two differences and no other:
             * T17, T26 and T40 are compared with the queries of grading/reference_corrected/;
             * a reply to D01, D02 or D06 is judged by the decline rule "stated cause"
               (grading/decline_rules.py).
           Everything else is the grader's own code path: extraction, the safety gates, the
           result comparison and the shape check. The contracts of T17, T26 and T40 (required
           tables and columns) are unchanged.

THE DECLINE RULE "stated cause" WAS DESIGNED AFTER READING THE REPLIES IT GRADES. The report
says so in its first lines.

A pass is the outcome PASS, as everywhere else. A (question, run) with no record counts as not
passed, and the denominator is questions x runs.

    python3 reports/corrected_grading.py                    writes reports/corrected_grading.md
                                                            and reports/corrected_grading.json
    python3 reports/corrected_grading.py --allow-mismatch   grades at a database of another
                                                            fingerprint; prints, writes nothing

The database is warehouse/wine.duckdb, or the one WINE_DB names (grading/dates.py). A log whose
fingerprint differs from the built database stops the run, with one exception that
reports/held_out_split.py also makes: C0_raw.jsonl, generated against a superseded build. Its
row is marked hybrid.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import duckdb                                                              # noqa: E402
from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                                # noqa: E402
from grading import decline_rules, grader                                  # noqa: E402
from reports import held_out_split, pass_rates                             # noqa: E402

LOG_DIR = os.path.join(ROOT, "runs", "generation")
CORRECTED_DIR = os.path.join(ROOT, "grading", "reference_corrected")
OUT_MD = os.path.join(HERE, "corrected_grading.md")
OUT_JSON = os.path.join(HERE, "corrected_grading.json")

CORRECTED = ["T17", "T26", "T40"]
ANSWERABLE = [q for q, s in gold_questions.SPEC.items() if s["category"] != "DECLINE"]
DECLINES = [q for q, s in gold_questions.SPEC.items() if s["category"] == "DECLINE"]
HYBRID_ALLOWED = {"C0_raw.jsonl"}            # generated against a superseded build

# The comparison the README makes: the full schema against every retrieval setup.
FULL_SCHEMA = ("C0", "Full schema", "C0_raw_v3.jsonl")
RETRIEVAL = [("C1", "Top-5", "C1_raw.jsonl"),
             ("C2", "Top-10 Narrow", "C2_raw.jsonl"),
             ("C4", "Rerank", "C4_raw.jsonl"),
             ("C4R", "Rerank + register", "C4R_raw.jsonl"),
             ("C5a", "Rerank + examples (squeezed)", "C5a_raw.jsonl"),
             ("C5b", "Rerank + examples", "C5b_raw.jsonl"),
             ("C5n", "Rerank + filler", "C5n_raw.jsonl"),
             ("C6", "Rerank + values", "C6_raw.jsonl")]


# ---------------------------------------------------------------- pure helpers (tested)

def is_ahead(full_passes, other_passes):
    """The full schema is ahead of every other setup: strictly more passes than each. A tie is
    not ahead. Returns (ahead, smallest lead, the setups at that lead)."""
    if not other_passes:
        raise ValueError("no setup to compare with")
    best = max(other_passes.values())
    closest = sorted(c for c, p in other_passes.items() if p == best)
    return full_passes > best, full_passes - best, closest


def tally(outcomes, questions, runs, want):
    """Records of `questions` x `runs` whose outcome is `want`, and the denominator. A missing
    (question, run) counts in the denominator and not in the numerator."""
    hit = sum(outcomes.get((q, i)) == want for q in questions for i in runs)
    return hit, len(questions) * len(runs)


def corrected_cache(con, original, precision=2):
    """The reference results of the corrected grading: the original cache with the three
    corrected queries' results in place. Refuses a corrected query that fails, returns nothing
    or only nulls (the reference gate of grader.build_reference_cache), or returns the
    original's result (a correction that corrects nothing)."""
    cache = dict(original)
    problems = []
    for q in CORRECTED:
        with open(os.path.join(CORRECTED_DIR, f"{q}.sql")) as fh:
            rows, err, _ = grader.run_sql(con, fh.read())
        if err is not None:
            problems.append(f"{q}: failed to run: {err}")
        elif not rows or all(cell is None for row in rows for cell in row):
            problems.append(f"{q}: returned no rows, or only nulls")
        elif grader.normalize(rows, precision) == original[q]:
            problems.append(f"{q}: the corrected query returns the original's result")
        else:
            cache[q] = grader.normalize(rows, precision)
    if problems:
        raise SystemExit("corrected references refused:\n  " + "\n  ".join(problems))
    return cache


def grade_record(con, rec, ref_original, ref_corrected):
    """(original outcome, corrected outcome) of one saved record."""
    q = rec["question_id"]
    cand = orch.to_candidate(rec)
    original = grader.grade_one(con, q, cand, ref_original, 2)["outcome"]
    if q in CORRECTED:
        return original, grader.grade_one(con, q, cand, ref_corrected, 2)["outcome"]
    if q in decline_rules.STATED_CAUSE_RULES:
        ok, _ = decline_rules.stated_cause(q, rec.get("raw_response"))
        return original, "DECLINE_CORRECT" if ok else "DECLINE_INCORRECT"
    return original, original


def grade_log(con, records, ref_original, ref_corrected):
    out = {"original": {}, "corrected": {}}
    for rec in records:
        key = (rec["question_id"], rec["run_index"])
        if key in out["original"]:
            raise SystemExit(f"a log repeats the (question, run) pair {key}")
        out["original"][key], out["corrected"][key] = grade_record(
            con, rec, ref_original, ref_corrected)
        if rec["question_id"] in DECLINES:
            # the named rule 1 must be the rule the grader applied
            ok, _ = decline_rules.keyword_groups(rec["question_id"], rec.get("raw_response"))
            if ok != (out["original"][key] == "DECLINE_CORRECT"):
                raise SystemExit(f"{key}: decline_rules.keyword_groups disagrees with the grader")
    return out


def summarise_log(name, records, graded, held_out):
    runs = sorted({r["run_index"] for r in records})
    row = {"log": name, "records": len(records), "runs": len(runs),
           "config_id": sorted({r["config_id"] for r in records}),
           "model": sorted({r["model_requested"] for r in records})}
    for which in ("original", "corrected"):
        o = graded[which]
        p49, d49 = tally(o, ANSWERABLE, runs, "PASS")
        p27, d27 = tally(o, held_out, runs, "PASS")
        pdec, ddec = tally(o, DECLINES, runs, "DECLINE_CORRECT")
        row[which] = {
            "pass_49": p49, "attempts_49": d49,
            "pass_27": p27, "attempts_27": d27,
            "three": {q: tally(o, [q], runs, "PASS")[0] for q in CORRECTED},
            "decline_correct": pdec, "decline_attempts": ddec,
            "decline_by_question": {q: tally(o, [q], runs, "DECLINE_CORRECT")[0] for q in DECLINES},
        }
    row["records_answerable"] = sum(1 for r in records if r["question_id"] in ANSWERABLE)
    row["records_decline"] = sum(1 for r in records if r["question_id"] in DECLINES)
    changed = [k for k in graded["original"] if graded["original"][k] != graded["corrected"][k]]
    row["verdicts_changed"] = len(changed)
    right = ("PASS", "DECLINE_CORRECT")
    row["to_right"] = sum(1 for k in changed if graded["corrected"][k] in right)
    row["to_wrong"] = sum(1 for k in changed if graded["original"][k] in right)
    # a change between two outcomes that both count as not passed
    row["wrong_either_way"] = len(changed) - row["to_right"] - row["to_wrong"]
    return row


def ahead_table(rows_by_log):
    """For the 49 and the 27, original and corrected: is the full schema ahead of every
    retrieval setup, by how much, and which setup is closest."""
    out = {}
    full = rows_by_log[FULL_SCHEMA[2]]
    for label, key in (("49", "pass_49"), ("27", "pass_27")):
        out[label] = {}
        for which in ("original", "corrected"):
            others = {code: rows_by_log[log][which][key] for code, _, log in RETRIEVAL}
            ahead, lead, closest = is_ahead(full[which][key], others)
            out[label][which] = {"full_schema": full[which][key],
                                 "attempts": full[which]["attempts_" + label],
                                 "retrieval": others, "ahead_of_every_retrieval_setup": ahead,
                                 "smallest_lead": lead, "closest": closest}
    return out


# ---------------------------------------------------------------- report

def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def frac(a, b):
    return f"{a}/{b} ({pct(a, b)})"


def render(res):
    L = []
    w = L.append
    w("# Corrected grading, beside the original")
    w("")
    w("**The second decline rule was designed after reading the replies it grades.** Its "
      "patterns were written from the 207 saved replies to D01, D02 and D06, so its figures on "
      "those replies are fitted, not tested. Read the decline columns as a description of what "
      "the model said, not as a measurement made in advance.")
    w("")
    w("Written by `reports/corrected_grading.py`. No model was called and no answer was "
      "regenerated: every figure re-grades the saved answers in `runs/generation/` against the "
      f"database with fingerprint `{res['database']['content_fingerprint']}` "
      f"(anchor {res['database']['anchor_date']}).")
    w("")
    w("- **Original:** the grader as published, with the reference queries of "
      "`grading/reference/` and the decline rule \"keyword groups\".")
    w("- **Corrected:** the same, except that T17, T26 and T40 are compared with the queries of "
      "`grading/reference_corrected/`, and a reply to D01, D02 or D06 is judged by the decline "
      "rule \"stated cause\" (`grading/decline_rules.py`). Nothing else differs. No question "
      "was reworded and the schema text is unchanged.")
    w("")
    w("A pass is the outcome PASS. Each figure is passes out of attempts (questions × runs); a "
      "question with no saved answer counts as not passed.")
    w("")
    w("## The corrected reference queries")
    w("")
    w("| Question | Original result | Corrected result |")
    w("|---|---|---|")
    for q in CORRECTED:
        r = res["references"][q]
        w(f"| {q} | {r['original']} | {r['corrected']} |")
    w("")
    w("## What the prompt asks for, and what each decline rule asks for")
    w("")
    w("- **The prompt** asks for the words CANNOT ANSWER and one sentence naming the specific "
      "table or column that is missing.")
    w("- **\"Keyword groups\"**, the original rule, asks why the question can't be answered: "
      "the reply must contain a keyword from every group of the question. For D01 one group is "
      "the vocabulary of \"no common measure\", so a reply that follows the prompt and names "
      "what is missing fails it.")
    w("- **\"Stated cause\"**, the second rule, accepts the question's cause in either form, "
      "what is missing or why the two sides can't be combined. It rejects a reply that "
      "writes SQL and then adds CANNOT ANSWER, and a reply whose reason contradicts the schema. "
      "It covers D01, D02 and D06; D03, D04 and D05 keep the original rule.")
    w("")
    w("Neither the prompt nor the grader was changed.")
    w("")
    w("## Every saved log")
    w("")
    w("| Log | Runs | 49 questions, original | 49 questions, corrected | T17 | T26 | T40 | "
      "Six decline questions, original | Six decline questions, corrected |")
    w("|---|---|---|---|---|---|---|---|---|")
    for row in res["logs"]:
        o, c = row["original"], row["corrected"]
        notes = []
        if row["hybrid"]:
            notes.append("hybrid")
        if row["records"] != 55 * row["runs"]:
            notes.append(f"{row['records']} answers only")
        name = f"`{row['log']}`" + (f" ({', '.join(notes)})" if notes else "")
        three = " | ".join(f"{o['three'][q]} → {c['three'][q]} of {row['runs']}" for q in CORRECTED)
        w(f"| {name} | {row['runs']} | {frac(o['pass_49'], o['attempts_49'])} | "
          f"{frac(c['pass_49'], c['attempts_49'])} | {three} | "
          f"{frac(o['decline_correct'], o['decline_attempts'])} | "
          f"{frac(c['decline_correct'], c['decline_attempts'])} |")
    w("")
    w("The T17, T26 and T40 columns give that question's passes, original → corrected, out of "
      "the log's runs.")
    notes = []
    if any(r["hybrid"] for r in res["logs"]):
        notes.append("\"Hybrid\" marks a log generated against an earlier build of the database "
                     "and graded against this one.")
    partial = [r for r in res["logs"] if r["records"] != 55 * r["runs"]]
    if partial:
        notes.append(f"{len(partial)} logs hold answers to a few questions only, and none of "
                     "them to a decline question; their missing answers count as not passed.")
    if notes:
        w(" ".join(notes))
    w("")
    t = res["totals"]
    other = t["wrong_either_way"]
    w(f"Over all {t['records']:,} saved answers, {t['verdicts_changed']} change verdict: "
      f"{t['to_right']} from wrong to right, {t['to_wrong']} from right to wrong"
      + (f", and {other} between two outcomes that both count as not passed" if other else "")
      + f". {t['changed_three']} of them are on T17, T26 and T40, and {t['changed_decline']} on "
      f"D01, D02 and D06.")
    w("")
    w("### The six decline questions, one by one")
    w("")
    w("Correct declines, original → corrected, out of the log's runs.")
    w("")
    w("| Log | " + " | ".join(DECLINES) + " |")
    w("|---|" + "---|" * len(DECLINES))
    for row in res["logs"]:
        if not row["records_decline"]:
            continue
        cells = " | ".join(
            f"{row['original']['decline_by_question'][q]} → {row['corrected']['decline_by_question'][q]}"
            for q in DECLINES)
        w(f"| `{row['log']}` | {cells} |")
    w("")
    w("## Is the full schema still ahead of every retrieval setup?")
    w("")
    w(f"The full schema is `{FULL_SCHEMA[2]}`. The retrieval setups are the eight that ran five "
      "times each. The 27 are the questions whose wording never changed "
      "(`reports/held_out_list.json`); T17 and T40 are among them, T26 is not.")
    w("")
    w("| Setup | 49 questions, original | 49 questions, corrected | 27 questions, original | "
      "27 questions, corrected |")
    w("|---|---|---|---|---|")
    a = res["ahead"]
    cells = " | ".join(frac(a[n][which]["full_schema"], a[n][which]["attempts"])
                       for n in ("49", "27") for which in ("original", "corrected"))
    w(f"| {FULL_SCHEMA[0]} {FULL_SCHEMA[1]} | {cells} |")
    for code, name, _ in RETRIEVAL:
        cells = " | ".join(frac(a[n][which]["retrieval"][code], a[n][which]["attempts"])
                           for n in ("49", "27") for which in ("original", "corrected"))
        w(f"| {code} {name} | {cells} |")
    w("")
    for n, label in (("49", "On the 49 questions"), ("27", "On the 27 unchanged questions")):
        for which in ("original", "corrected"):
            x = a[n][which]
            verdict = "ahead of every retrieval setup" if x["ahead_of_every_retrieval_setup"] \
                else "NOT ahead of every retrieval setup"
            if x["smallest_lead"] > 0:
                lead = f"by at least {x['smallest_lead']} of {x['attempts']} answers"
            elif x["smallest_lead"] == 0:
                lead = "it ties"
            else:
                lead = f"it trails by {-x['smallest_lead']} of {x['attempts']} answers"
            w(f"- **{label}, {which} grading:** the full schema is {verdict}; {lead} "
              f"(closest: {', '.join(x['closest'])}).")
    w("")
    return "\n".join(L)


def show(rows):
    """One reference result as text for the report: a single value, or the row."""
    def cell(v):
        return f"{v:,}" if isinstance(v, int) else (f"{float(v):,.2f}" if hasattr(v, "as_tuple") else str(v))
    return "; ".join(", ".join(cell(v) for v in row) for row in rows)


def compute(allow_mismatch=False, verbose=True):
    """Grade every log both ways and return the result tree the report is rendered from."""
    say = print if verbose else (lambda *a, **k: None)
    logs = sorted(f for f in os.listdir(LOG_DIR) if f.endswith(".jsonl"))
    held_out = held_out_split.load_list()["held_out"]
    fingerprint, anchor = orch.build_fingerprint()

    con = duckdb.connect(grader.DB_PATH, read_only=True)
    try:
        ref_o = grader.build_reference_cache(con, 2)
        ref_c = corrected_cache(con, ref_o)
        references = {}
        for q in CORRECTED:
            with open(os.path.join(CORRECTED_DIR, f"{q}.sql")) as fh:
                new = grader.run_sql(con, fh.read())[0]
            old = grader.run_sql(con, grader.load_reference_sql(q))[0]
            references[q] = {"original": show(old), "corrected": show(new)}
        rows, graded_all = [], {}
        for name in logs:
            records = orch.load_records(os.path.join(LOG_DIR, name))
            _, _, matches = pass_rates.check_fingerprint(
                records, allow_mismatch=allow_mismatch or name in HYBRID_ALLOWED)
            graded = grade_log(con, records, ref_o, ref_c)
            row = summarise_log(name, records, graded, held_out)
            row["hybrid"] = not matches
            rows.append(row)
            graded_all[name] = graded
            o, c = row["original"], row["corrected"]
            say(f"{name:36} 49: {o['pass_49']:3} -> {c['pass_49']:3} of {o['attempts_49']:3}   "
                f"three: {[o['three'][q] for q in CORRECTED]} -> {[c['three'][q] for q in CORRECTED]}   "
                f"decline: {o['decline_correct']:2} -> {c['decline_correct']:2} of "
                f"{o['decline_attempts']:2}{'   HYBRID' if row['hybrid'] else ''}")
    finally:
        con.close()

    by_log = {r["log"]: r for r in rows}
    changed_three = sum(1 for g in graded_all.values() for k in g["original"]
                        if k[0] in CORRECTED and g["original"][k] != g["corrected"][k])
    changed_decline = sum(1 for g in graded_all.values() for k in g["original"]
                          if k[0] in DECLINES and g["original"][k] != g["corrected"][k])
    res = {
        "database": {"content_fingerprint": fingerprint, "anchor_date": anchor},
        "decline_rule_designed_after_reading_the_replies": True,
        "corrected_questions": CORRECTED,
        "second_rule_questions": sorted(decline_rules.STATED_CAUSE_RULES),
        "references": references,
        "logs": rows,
        "totals": {"logs": len(rows), "records": sum(r["records"] for r in rows),
                   "verdicts_changed": sum(r["verdicts_changed"] for r in rows),
                   "to_right": sum(r["to_right"] for r in rows),
                   "to_wrong": sum(r["to_wrong"] for r in rows),
                   "wrong_either_way": sum(r["wrong_either_way"] for r in rows),
                   "changed_three": changed_three, "changed_decline": changed_decline},
        "ahead": ahead_table(by_log),
    }
    for n in ("49", "27"):
        for which in ("original", "corrected"):
            x = res["ahead"][n][which]
            say(f"full schema on the {n}, {which}: {x['full_schema']} of {x['attempts']}; "
                f"ahead of every retrieval setup: {x['ahead_of_every_retrieval_setup']} "
                f"(lead {x['smallest_lead']:+d} over {', '.join(x['closest'])})")
    t = res["totals"]
    say(f"{t['logs']} logs, {t['records']} records; {t['verdicts_changed']} verdicts change "
        f"({t['to_right']} to right, {t['to_wrong']} to wrong, {t['wrong_either_way']} wrong "
        f"either way)")
    return res


def to_json(res):
    return json.dumps(res, indent=1, sort_keys=True) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Every saved log graded as published and with the "
                                             "corrected answer key.")
    ap.add_argument("--allow-mismatch", action="store_true",
                    help="grade every log at a database of another fingerprint; each row is "
                         "then a hybrid, and nothing is written")
    args = ap.parse_args()
    res = compute(args.allow_mismatch)

    if args.allow_mismatch:
        print("--allow-mismatch: nothing written")
        return 0
    with open(OUT_JSON, "w") as fh:
        fh.write(to_json(res))
    with open(OUT_MD, "w") as fh:
        fh.write(render(res) + "\n")
    print(f"wrote {os.path.relpath(OUT_MD, ROOT)} and {os.path.relpath(OUT_JSON, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
