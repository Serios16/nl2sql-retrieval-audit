"""
tests/documentation_errors.py — checks for warehouse/documentation_errors.py and the file it
writes, and for the rule that retrieval never reads that file.

Each check says what input makes it fail, and most plant that input. The expected figures are
written here before the script under test is imported. Needs the database built at the
reference anchor; opens it read-only and writes nothing in the repository.

Run: python3 tests/documentation_errors.py
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "warehouse"))

# ---- expected values, written before anything under test is imported ---------------------

# (table, first column) -> the figures measured for that row on the reference build on
# 2026-12-16, by queries written separately from the script's. A row's measurement may hold
# more values than are listed here; the ones listed must be equal.
EXPECTED = {
    ("product_sku", "launched_date"): {"early": 12637, "lines": 109092, "skus": 1043, "days": 835},
    ("product_sku", "is_active"): {"lines": 869, "skus": 109, "b03": 3075, "b03_alt": 3184},
    ("product_hierarchy_flat", "level_2_id"): {"rows": 3481, "sku": 3481, "label": 0, "vintage": 0,
                                               "placeholder": 1092},
    ("product_hierarchy_flat", "product_hierarchy_flat_id"): {"two": 100, "closed": 0, "moved": 0,
                                                              "t26_dup": 0},
    ("visit_product_line", "was_poured"): {"rows": 98587, "not_poured_opened": 26145,
                                           "poured_none": 19798, "t04": 2860, "t04_opened": 3005,
                                           "t04_both": 2208},
    ("label", "colour"): {"na": 134, "na_not_spirit": 107, "spirit": 185, "spirit_coloured": 158,
                          "t04_na_wine": 3057, "t04_na": 3073, "b04": 354, "b04_na_wine": 461,
                          "b04_na": 488},
    ("outbound_message", "delivery_status"): {"opened": 5974, "queued": 1256},
    ("outbound_message", "open_count"): {"never": 13997, "zero": 3082},
    ("order_line", "ordered_cases"): {"lines": 109092, "twelve": 109092, "differ": 55309},
    ("depletion_measurement", "transaction_count_first_time_buyer"): {"over": 7944, "rows": 39432},
    ("depletion_measurement", "transaction_count_new_customer"): {"over": 1801},
    ("depletion_measurement", "consumption_span_months"): {"off": 37249},
    ("account_product_performance", "is_listed"): {"delisted": 3555, "delisted_true": 3555},
    ("account_product_performance", "bottles_last_two_months"): {"lower": 112},
    ("tasting_event", "cost_per_attendee_amount"): {"reconciled": 380, "off": 379},
    ("tasting_event", "actual_start_date"): {"cancelled": 105, "dated": 105, "t28": 44, "t28_any": 52},
    ("allocation_line", "accepted_date"): {"accepted": 6057, "null": 1196},
    ("allocation_line", "allocation_release_id"): {"releases": 118, "over": 109},
    ("quarterly_target_plan", "total_days_in_quarter"): {"plans": 379, "equal": 0},
    ("quarterly_target_plan", "total_target_account_count"): {"off": 365},
    ("account_target_plan", "covered_account_count"): {"rows": 6000, "either": 6000, "covered": 5800,
                                                       "uncovered": 5775, "total": 0},
    ("channel_target_plan", "covered_account_count"): {"rows": 24000, "either": 24000},
    ("channel_target_plan", "is_channel_active"): {"inactive": 2333, "goal": 2333},
    ("channel_target_plan", "rep_activity_attainment_percent"): {"rows": 24000, "lower": 11988},
    ("calendar_date", "is_public_holiday_home_market"): {"days": 17, "visits": 682, "other_days": 983,
                                                         "other_visits": 38060},
    ("invoice_line", "product_sku_id"): {"lines": 90000, "differ": 0},
    ("invoice_line", "gross_sales_amount"): {"smaller": 4639},
    ("party_contact_permission", "is_latest_for_channel"): {"flagged": 1322, "latest": 811,
                                                            "t40": 486, "t40_date": 457},
    ("sales_organization", "level_1_name"): {"match": 0, "t38": 4, "t38_territory": 22},
    ("supply_forecast", "sales_region_id"): {"skus": 373, "several": 0},
    ("territory", "territory_id"): {"on_facts": 0, "unmatched": 185},
    ("territory_assignment_current", "is_current"): {"rows": 62, "true": 62},
    ("territory_assignment_history", "valid_from_date"): {"visits": 38742, "several": 2696,
                                                          "none": 185, "t22": 2},
    ("territory_assignment_history", "effective_end_date"): {"rows": 312, "differ": 0},
}
# The questions whose reference answer depends on a false sentence.
CHANGED = ["B03", "B04", "T04", "T22", "T28", "T38", "T40"]
# What must not be in a public file: labels of private working notes, and entry numbers of a
# private register. D01 to D06 are question ids and are allowed; this file names no setup, so
# C and F followed by a number can only be a label of the notes.
PRIVATE = [r"\bD(?!0[1-6]\b)\d{1,3}\b", r"\b[CF]\d{1,2}[ab]?\b", r"\bVS1b\b", r"\bEL\d\d\b",
           r"\bW1B?\b", r"\bR[123]\b", "inventory"]

import documentation_errors as E                                           # noqa: E402
from generation import prompt as prompt_mod                                # noqa: E402
from retrieval import chunks as chunks_mod                                 # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{': ' + str(detail) if detail else ''}")


def refusal(fn, *a):
    """(exception class name, message) of what fn raises; (None, None) if it raises nothing."""
    try:
        fn(*a)
    except Exception as e:                                # noqa: BLE001  (the kind is what is checked)
        return type(e).__name__, str(e)
    return None, None


def main():
    print("documentation errors checks")
    with open(E.SCHEMA) as fh:
        schema = fh.read()

    # 1. Every quoted sentence is in the schema text, in its table's block. Then two planted
    #    rows: a sentence that is nowhere, and a real sentence quoted under the wrong table.
    check("every quoted sentence is in its table's block", E.missing_quotes(E.ROWS, schema) == [],
          E.missing_quotes(E.ROWS, schema))
    real = E.ROWS[0]["says"][0]
    planted = [dict(table="product_sku", says=["Orders always exist before this date."]),
               dict(table="label", says=[real])]
    check("a sentence the schema text doesn't hold is reported, and so is one under another table",
          E.missing_quotes(planted, schema)
          == [("product_sku", "Orders always exist before this date."), ("label", real)])
    check("a table that is not in the schema text is reported",
          E.missing_quotes([dict(table="no_such_table", says=[real])], schema)
          == [("no_such_table", real)])

    # 2. touched: a question counts only if its reference names the table AND a column of the
    #    row. Fails if either alone is enough.
    reads = {q: (set(), set()) for q in E.ANSWERABLE}
    reads["T01"] = ({"label"}, {"colour"})
    reads["T02"] = ({"label"}, {"label_name"})
    reads["T03"] = ({"vintage"}, {"colour"})
    check("touched needs the table and the column",
          E.touched(dict(table="label", columns=["colour"]), reads) == ["T01"])

    # 3. The measurement against the expected figures, then the committed file against what
    #    the script writes now. Fails if a query measures something else, if the database is
    #    another build, or if the file was edited by hand or is stale.
    entries, text = E.build()
    got = {(e["table"], e["columns"][0]): e["values"] for e in entries}
    check("the rows measured are the rows expected", sorted(got) == sorted(EXPECTED),
          sorted(set(got) ^ set(EXPECTED)))
    wrong = {k: {n: (got[k].get(n), v) for n, v in want.items() if got[k].get(n) != v}
             for k, want in EXPECTED.items() if k in got}
    wrong = {k: v for k, v in wrong.items() if v}
    check("every expected figure is measured again", not wrong, wrong)
    changed = sorted({q.strip() for e in entries if e["answer"] and e["answer"][1]
                      for q in e["answer"][0].split(",")})
    check("the questions whose reference answer depends on a false sentence", changed == CHANGED, changed)
    for e in entries:
        if e["answer"]:
            named = [q.strip() for q in e["answer"][0].split(",")]
            check(f"{e['table']}: the questions measured are among those that read it",
                  set(named) <= set(e["questions"]), (named, e["questions"]))
    with open(E.OUT) as fh:
        committed = fh.read()
    check("the committed file is what the script writes now", committed == text)
    p = subprocess.run([sys.executable, os.path.join(ROOT, "warehouse", "documentation_errors.py"),
                        "--check"], capture_output=True, text=True, cwd=ROOT)
    check("--check exits 0 on the committed file", p.returncode == 0, f"exit {p.returncode}")

    # 4. The file is public. Fails on a label of the private notes, on an entry number of the
    #    private register, or on a path that is not a file of this repository.
    hits = [(pat, m.group(0)) for pat in PRIVATE for m in re.finditer(pat, committed)]
    check("no private label or register number", not hits, hits[:5])
    check("the private-label patterns would see a planted one, and allow a question id",
          all(re.search(pat, "see D999, C19b, F12, VS1b, EL29, W1B, R3; the inventory")
              for pat in PRIVATE)
          and not any(re.search(pat, "D01 to D06, R03, T12 and B04") for pat in PRIVATE))
    paths = sorted(set(re.findall(r"`([\w./-]+/[\w./-]+\.\w+)`", committed)))
    check("every path named is a file of the repository",
          paths and all(os.path.isfile(os.path.join(ROOT, x)) for x in paths), paths)

    # 5. Retrieval never reads the file. The indexer's whitelist is one path; a whitelist that
    #    holds this file, alone or beside the schema text, is refused, and so is a read of it
    #    by the prompt builder. Fails if either starts accepting another file.
    check("the indexer's whitelist is the schema text alone",
          chunks_mod.CORPUS_WHITELIST == [E.SCHEMA])
    for label, whitelist in (("in place of the schema text", [E.OUT]),
                             ("beside the schema text", [E.SCHEMA, E.OUT])):
        kind, msg = refusal(chunks_mod.build_chunks, whitelist)
        check(f"the indexer refuses this file {label}, by its whitelist rule",
              kind == "AssertionError" and "whitelist must be exactly" in msg, kind)
    kind, _ = refusal(prompt_mod._read_corpus, E.OUT)
    check("the prompt builder refuses to read this file", kind == "PermissionError", kind)
    corpus = "".join(c["text"] for c in chunks_mod.build_chunks())
    check("the corpus is the schema text, byte for byte", corpus == schema)
    leaked = [e["shows"] for e in entries if e["shows"] in corpus]
    check("no measured sentence of this file is in the corpus", not leaked, leaked[:2])
    check("the file's title is not in the corpus", committed.split("\n")[0] not in corpus)

    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
