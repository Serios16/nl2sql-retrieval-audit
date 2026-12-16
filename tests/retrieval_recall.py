"""
tests/retrieval_recall.py — checks for reports/retrieval_recall.py.

Each check names the input that makes it fail, and most plant that input. No model is loaded
and no database is read: the checks drive the script's pure helpers, and the saved manifests.

Run: python3 tests/retrieval_recall.py
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "reports"))

import retrieval_recall as R                                          # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{': ' + detail if detail else ''}")


def main():
    print("retrieval_recall checks")

    # 1. recall_counts. Fails if a non-table chunk counts as a table, if a partial question
    #    counts as complete, or if the share is not summed over questions. Q3 is the non-table
    #    case: its needed name is the chunk it retrieved, and that chunk is not a table, so it
    #    must count for nothing. (Until 2026-12-16 Q3 needed "a" and retrieved "_a", which
    #    gives the same answer whether or not non-table chunks count: that case could not fail.)
    chunks = {"Q1": ["a", "b", "_register"], "Q2": ["a"], "Q3": ["_a"]}
    refs = {"Q1": ["a", "b"], "Q2": ["a", "c"], "Q3": ["_a"]}
    got = R.recall_counts(chunks, refs, ["Q1", "Q2", "Q3"])
    check("recall_counts on a planted set", got == (1, 3, 5), f"{got}, want (1, 3, 5)")

    # 2. fill. Fails on first-fit (a small chunk entering after a refused one), on a budget
    #    that refuses the first chunk, or on a "no budget" that stops.
    cost = {"a": 100, "b": 500, "c": 10, "d": 2000}
    check("fill: hard stop, not first-fit",
          R.fill(["a", "b", "c"], cost, 700, 297) == (["a"], 397, "b"))
    check("fill: the first chunk always enters",
          R.fill(["d", "a"], cost, 1000, 297) == (["d"], 2297, "a"))
    check("fill: no budget takes everything",
          R.fill(["d", "a", "b"], cost, None, 297) == (["d", "a", "b"], 2897, None))
    #    The boundary: a chunk that brings the total to the budget exactly enters, and one
    #    token less of budget refuses it. Fails on >= in place of > in the fill.
    check("fill: a chunk that reaches the budget exactly enters",
          R.fill(["a", "b"], cost, 897, 297) == (["a", "b"], 897, None))
    check("fill: one token over the budget is refused",
          R.fill(["a", "b"], cost, 896, 297) == (["a"], 397, "b"))

    # 3. classify_miss: one planted case per cause, and each must come out as planted.
    order = ["a", "b", "c", "x"]
    picked, total, stop = R.fill(order, cost, 700, 297)      # a in; stop at b; room 303
    check("cause: not a candidate",
          R.classify_miss("z", {"a", "b", "c"}, order, picked, total, stop, cost, 700)[0]
          == "not a candidate")
    check("cause: would have fitted but for a larger table above it",
          R.classify_miss("c", {"a", "b", "c"}, order, picked, total, stop, cost, 700)
          == ("would have fitted but for a larger table above it", "b"))
    cost2 = dict(cost, x=400)
    check("cause: ranked below the budget cut",
          R.classify_miss("x", {"a", "b", "c", "x"}, order, picked, total, stop, cost2, 700)
          == ("ranked below the budget cut", "b"))

    check("cause: the table the fill stopped at is below the budget cut",
          R.classify_miss("b", {"a", "b", "c"}, order, picked, total, stop, cost, 700)
          == ("ranked below the budget cut", "b"))
    #    The boundary of "would have fitted": the room left at the stop is 303. A table that
    #    costs exactly 303 would have fitted; at 304 it would not. Fails on > in place of >=.
    check("cause: a table that costs exactly the room left would have fitted",
          R.classify_miss("x", {"a", "b", "c", "x"}, order, picked, total, stop,
                          dict(cost, x=303), 700)
          == ("would have fitted but for a larger table above it", "b"))
    check("cause: one token more than the room left is below the budget cut",
          R.classify_miss("x", {"a", "b", "c", "x"}, order, picked, total, stop,
                          dict(cost, x=304), 700)
          == ("ranked below the budget cut", "b"))

    # 4. gate_diffs. Fails if a changed field, a missing entry or an extra entry passes.
    saved = R.load_manifest("C4")["entries"]
    same = copy.deepcopy(saved)
    check("gate: identical entries pass", R.gate_diffs(same, saved) == [])
    planted = copy.deepcopy(saved)
    planted["T01"]["dense_top"] = list(reversed(planted["T01"]["dense_top"]))
    check("gate: a reordered dense_top is caught", R.gate_diffs(planted, saved) == ["T01"])
    planted = copy.deepcopy(saved)
    del planted["D01"]
    check("gate: a missing entry is caught", R.gate_diffs(planted, saved) == ["D01"])
    planted = copy.deepcopy(saved)
    planted["X99"] = copy.deepcopy(saved["T01"])
    check("gate: an extra entry is caught", R.gate_diffs(planted, saved) == ["X99"])

    # 5. windows, with a word count as the tokenizer. Fails if a window exceeds the limit
    #    (when no single line forces it), if a window doesn't start with the header, if a body
    #    line is lost, split, repeated or reordered, or if a fitting chunk is altered.
    n = lambda s: len(s.split()) + 2                          # noqa: E731  (two special tokens)
    text = ("# Subject area 9 — x\n## t\n**Type**: fact\n**Grain**: one row\n**Description**: d\n"
            + "".join(f"- c{i} — w w w\n" for i in range(12)))
    ws = R.windows(text, n, 30)
    head = "## t\n**Grain**: one row\n**Description**: d\n"
    body = [ln for ln in text.splitlines(keepends=True) if not ln.startswith(R.HEADER_PREFIXES)]
    check("windows: each fits the limit", all(n(w) <= 30 for w in ws), str([n(w) for w in ws]))
    check("windows: each starts with the header lines", all(w.startswith(head) for w in ws))
    check("windows: body lines covered once, in order",
          "".join(w[len(head):] for w in ws) == "".join(body))
    check("windows: more than one window", len(ws) > 1, str(len(ws)))
    check("windows: a fitting chunk is returned unchanged", R.windows(text, n, 10**6) == [text])
    pre = "# Title\n## Domain\nsome words here\n" * 3
    wp = R.windows(pre, n, 12, is_table=False)
    check("windows: a non-table chunk's header is its first line",
          all(w.startswith("# Title\n") for w in wp)
          and "".join(w[len("# Title\n"):] for w in wp) == pre[len("# Title\n"):])

    # 6. 1a on the saved manifests: the plan's expected counts. Fails if a manifest, the
    #    counting or the expected table changes.
    manifests = {c: R.load_manifest(c) for c in R.SETUPS}
    _, rows, problems = R.part_1a(manifests)
    got = {c: rows[c]["complete"] for c in R.SETUPS}
    check("1a equals the plan's expected counts", got == R.EXPECTED_1A and not problems,
          f"{got} {problems}")
    check("1a: C4 retrieves 57 of 79 needed tables",
          (rows["C4"]["tables_retrieved"], rows["C4"]["tables_needed"]) == (57, 79))
    planted = copy.deepcopy(manifests)
    planted["C2"]["entries"]["T01"]["reference_tables"] = ["nothing"]
    _, _, problems = R.part_1a(planted)
    check("1a: a manifest whose reference tables differ is reported",
          any("C2 T01" in p for p in problems), str(problems))
    #    One reference_complete field flipped: the count moves by one. Then two flipped in
    #    opposite directions in one manifest: the count stays, and only a question-by-question
    #    comparison sees it.
    entries = manifests["C4"]["entries"]
    yes = next(q for q in R.ANSWERABLE if entries[q]["reference_complete"])
    no = next(q for q in R.ANSWERABLE if not entries[q]["reference_complete"])
    planted = copy.deepcopy(manifests)
    planted["C4"]["entries"][yes]["reference_complete"] = False
    _, _, problems = R.part_1a(planted)
    check("1a: one reference_complete field that disagrees with the chunks is reported",
          problems == [f"C4 {yes}: reference_complete field is False, chunks give True"],
          str(problems))
    planted["C4"]["entries"][no]["reference_complete"] = True
    _, rows_p, problems = R.part_1a(planted)
    check("1a: two that cancel in the count are both reported",
          sorted(problems) == sorted([
              f"C4 {yes}: reference_complete field is False, chunks give True",
              f"C4 {no}: reference_complete field is True, chunks give False"])
          and rows_p["C4"]["complete"] == rows["C4"]["complete"], str(problems))
    planted = copy.deepcopy(manifests)
    planted["C5n"]["question_order_hash"] = "0" * 12
    _, _, problems = R.part_1a(planted)
    check("1a: a manifest with another question order hash is reported",
          problems == ["C5n: question order hash differs"], str(problems))

    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
