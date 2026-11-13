"""
eval/stage5/metrics.py — reference table sets, and recall/precision against them.

reference_tables() is the D18-hardened extractor: sqlglot exp.Table nodes, minus CTE names.
D18's failing input is asserted here at import time — T02 must yield exactly two tables,
because its reference aliases a COLUMN (`AS territory`) with a real table's name, and the
defect this guards against credited that alias as a retrieved table.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

import sqlglot                                             # noqa: E402
from sqlglot import exp                                    # noqa: E402
from core import gold_questions as gold_spec                                           # noqa: E402
from grading import grader as harness                                             # noqa: E402

ANSWERABLE = [q for q, s in gold_spec.SPEC.items() if s["category"] != "DECLINE"]

# The seven deliberately under-documented tables (warehouse/schema.md:25) — A2's subject.
UNDERDOCUMENTED = {"producer", "portfolio", "party_group", "party_contact_permission",
                   "event_attendee", "allocation_release", "visit_topic_line"}


def reference_tables(qid, _valid_tables=None, _cache={}):
    """Tables the reference query actually reads. CTE names excluded; only names that are
    real tables count (guards the alias-as-table false positive, D18)."""
    key = qid
    if key in _cache:
        return _cache[key]
    tree = sqlglot.parse_one(harness.load_reference_sql(qid), read="duckdb")
    ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    names = {t.name for t in tree.find_all(exp.Table) if t.name not in ctes}
    if _valid_tables is not None:
        names &= _valid_tables
    _cache[key] = sorted(names)
    return _cache[key]


def all_reference_sets(valid_tables):
    refs = {q: set(reference_tables(q, frozenset(valid_tables))) for q in ANSWERABLE}
    # D18's failing inputs, asserted before any measurement is reported.
    assert refs["T02"] == {"visit_activity", "territory_assignment_history"}, refs["T02"]
    assert len(refs["T01"]) == 2, refs["T01"]
    return refs


def recall_precision(retrieved_ids, ref_set):
    """Both metrics over TABLE chunks only: _preamble/_register are corpus context, not
    tables a reference can use, so they belong in neither numerator nor denominator."""
    got = {r for r in retrieved_ids if not r.startswith("_")}
    inter = got & ref_set
    return {
        "strict": ref_set <= got,
        "table_recall": len(inter) / len(ref_set) if ref_set else 1.0,
        "precision": len(inter) / len(got) if got else 0.0,
        "missed": sorted(ref_set - got),
    }
