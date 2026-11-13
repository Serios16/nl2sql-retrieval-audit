"""
eval/stage6/values.py — C6's value sampling.

Appends the distinct values of low-cardinality columns to each retrieved table's block.

THE RULE (pre-registered in docs/build_map.md before this file existed):
    VARCHAR, not a primary or foreign key, not date-flagged, 1 <= distinct <= 12.

Question-independent and corpus-general. Computed from duckdb_columns() and
docs/column_inventory.csv only — never from gold_spec, eval/reference/ or known_traps.md, so
the rule cannot be fitted to the answer key.

Why 12 is not a tuned parameter: the distinct-count histogram over the 205 non-key VARCHAR
columns has ZERO columns at 13, 14, 15, 16 and 17. Any threshold from 12 through 17 selects
the identical 119 columns, so the cut sits in an empty region of the corpus's own
distribution. assert_rule_stability() below pins that, and it fails if the data ever moves.

distinct == 1 is kept deliberately: a single-valued column is informative, and
sales_region.country_code having exactly one value is the fact B06 turned on.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

import duckdb                                              # noqa: E402

DB = os.path.join(ROOT, "warehouse", "wine.duckdb")
INVENTORY = os.path.join(ROOT, "warehouse", "column_inventory.csv")

MAX_DISTINCT = 12
GAP = range(13, 18)          # the empty region the threshold sits in
EXPECTED_COLUMNS = 119


def _inventory():
    with open(INVENTORY) as fh:
        return list(csv.DictReader(fh))


def select_columns(max_distinct=MAX_DISTINCT):
    """The rule. Returns [(table, column, distinct_count)] sorted for determinism."""
    con = duckdb.connect(DB, read_only=True)
    real = {r[0] for r in con.execute("select table_name from duckdb_tables()").fetchall()}
    out = []
    for r in _inventory():
        t, c = r["table_name"], r["column_name"]
        if t not in real:
            continue
        if r["is_key"].strip().lower() in ("primary", "foreign"):
            continue
        if r["is_date"].strip().lower() == "yes":
            continue
        dt = con.execute("select data_type from duckdb_columns() "
                         "where table_name=? and column_name=?", [t, c]).fetchone()[0]
        if "VARCHAR" not in dt:
            continue
        n = con.execute(f'select count(distinct "{c}") from "{t}"').fetchone()[0]
        if 1 <= n <= max_distinct:
            out.append((t, c, n))
    con.close()
    return sorted(out)


def assert_rule_stability():
    """The threshold is insensitive across the gap, and that is the justification.

    What would make this fail: the data moving so that a column lands at 13-17, which would
    turn 12 from a free choice into a tuned one. Then the rule needs re-justifying, not
    re-running.
    """
    base = select_columns(MAX_DISTINCT)
    assert len(base) == EXPECTED_COLUMNS, f"rule selects {len(base)}, expected {EXPECTED_COLUMNS}"
    for thr in GAP:
        n = len(select_columns(thr))
        assert n == len(base), (f"threshold {thr} selects {n} != {len(base)} — the 13-17 gap "
                                f"has closed and 12 is no longer a free choice")
    return len(base)


def value_blocks(columns=None):
    """{table: text} appended to that table's chunk. Values sorted; NULLs excluded."""
    cols = select_columns() if columns is None else columns
    con = duckdb.connect(DB, read_only=True)
    by_table = {}
    for t, c, _ in cols:
        vals = [r[0] for r in con.execute(
            f'select distinct "{c}" from "{t}" where "{c}" is not null order by 1').fetchall()]
        by_table.setdefault(t, []).append(
            f"- {c} values: " + ", ".join(str(v) for v in vals))
    con.close()
    return {t: "\n**Values**:\n" + "\n".join(v) + "\n" for t, v in by_table.items()}


if __name__ == "__main__":
    n = assert_rule_stability()
    blocks = value_blocks()
    print(f"rule selects {n} columns across {len(blocks)} tables; "
          f"threshold stable across {list(GAP)}")
    for t in sorted(blocks)[:2]:
        print(f"\n--- {t} ---{blocks[t]}")
