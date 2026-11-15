#!/usr/bin/env python3
"""
warehouse/check_schema_docs.py — regression guard between the built database and the
frozen documentation. Fails (exit non-zero) if the generator or a later edit drifts.

Asserts:
  * every table in warehouse/schema.md exists in the database
  * every column in warehouse/schema.md exists on its table, with the declared type
  * warehouse/schema.md and warehouse/column_inventory.csv agree on tables and columns
  * the database contains no table or column absent from warehouse/schema.md
  * every join declared in warehouse/schema.md resolves on both sides (both columns exist;
    and, for the declared foreign keys, no orphan child values)

Column/type ground truth is read from warehouse/schema.md prose; warehouse/column_inventory.csv
is cross-checked against it so the two frozen docs cannot silently diverge.
"""
import os
import re
import csv
import sys
import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMA_MD = os.path.join(ROOT, "warehouse", "schema.md")
INVENTORY = os.path.join(ROOT, "warehouse", "column_inventory.csv")
DB_PATH = os.path.join(HERE, "wine.duckdb")

# joins declared parent->child (or dim->fact) rather than child->parent: not FKs,
# so no orphan check (only column existence). Verified in STEP 1.
NON_FK_JOINS = {
    ("party_group", "party_group_id", "trade_party", "party_group_id"),
    ("producer", "producer_id", "portfolio", "producer_id"),
    ("calendar_date", "calendar_date", "visit_activity", "visit_date"),
    ("calendar_date", "calendar_date", "sales_order", "order_date"),
}

COL_RE = re.compile(r"^- (\w+) — ([A-Z][A-Z0-9_]*(?:\(\d+(?:,\s*\d+)?\))?)")
JOIN_RE = re.compile(r"^- (\w+)\.(\w+) -> (\w+)\.(\w+)")
TABLE_RE = re.compile(r"^## (\w+)\s*$")


def norm_type(t):
    t = t.replace(" ", "").upper()
    return t


def parse_schema_md():
    tables = []
    cols = {}          # table -> {col: type}
    joins = []         # (t, c, rt, rc)
    cur = None
    pending = None
    in_cols = False
    with open(SCHEMA_MD) as f:
        for line in f:
            line = line.rstrip("\n")
            m = TABLE_RE.match(line)
            if m:
                pending = m.group(1)  # commit as a table only once **Type** is seen
                in_cols = False
                continue
            if line.startswith("**Type**") and pending:
                cur = pending
                pending = None
                tables.append(cur)
                cols.setdefault(cur, {})
                continue
            if line.startswith("**Columns**"):
                in_cols = True
                continue
            if line.startswith("**Joins**"):
                in_cols = False
                continue
            jm = JOIN_RE.match(line)
            if jm:
                joins.append(tuple(jm.groups()))
                continue
            if in_cols and cur:
                cm = COL_RE.match(line)
                if cm:
                    cols[cur][cm.group(1)] = norm_type(cm.group(2))
    return tables, cols, joins


def parse_inventory():
    cols = {}
    with open(INVENTORY, newline="") as f:
        for row in csv.DictReader(f):
            cols.setdefault(row["table_name"], {})[row["column_name"]] = norm_type(row["data_type"])
    return cols


def db_type_matches(declared, db_type):
    db = db_type.replace(" ", "").upper()
    dec = declared
    if dec.startswith("VARCHAR"):
        return db == "VARCHAR"
    return db == dec


def main():
    fails = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    md_tables, md_cols, md_joins = parse_schema_md()
    inv_cols = parse_inventory()

    # sanity on the parser itself
    check(len(md_tables) == 40, f"schema.md parsed {len(md_tables)} tables, expected 40")
    total_md_cols = sum(len(v) for v in md_cols.values())
    check(total_md_cols == 784, f"schema.md parsed {total_md_cols} columns, expected 784")
    check(len(md_joins) == 103, f"schema.md parsed {len(md_joins)} joins, expected 103")

    # docs agree: schema.md vs column_inventory.csv
    check(set(md_tables) == set(inv_cols), "schema.md and inventory disagree on table set: "
          f"{set(md_tables) ^ set(inv_cols)}")
    for t in set(md_tables) & set(inv_cols):
        if set(md_cols[t]) != set(inv_cols[t]):
            check(False, f"{t}: schema.md/inventory column mismatch {set(md_cols[t]) ^ set(inv_cols[t])}")
            continue
        for c in md_cols[t]:
            check(md_cols[t][c] == inv_cols[t][c],
                  f"{t}.{c}: schema.md type {md_cols[t][c]} != inventory {inv_cols[t][c]}")

    if not os.path.exists(DB_PATH):
        print("warehouse/wine.duckdb not found — run python warehouse/build.py first", file=sys.stderr)
        return 2
    con = duckdb.connect(DB_PATH, read_only=True)

    db_tables = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()}
    db_cols = {}
    for t, c, dt in con.execute(
            "SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema='main'").fetchall():
        db_cols.setdefault(t, {})[c] = dt

    # every schema.md table exists in db; db has no extra table
    check(set(md_tables) == db_tables, f"table set drift db vs docs: {set(md_tables) ^ db_tables}")

    # columns exist with declared type; db has no extra column
    for t in md_cols:
        if t not in db_cols:
            continue
        check(set(md_cols[t]) == set(db_cols[t]),
              f"{t}: column drift db vs docs: {set(md_cols[t]) ^ set(db_cols[t])}")
        for c, dec in md_cols[t].items():
            if c in db_cols[t]:
                check(db_type_matches(dec, db_cols[t][c]),
                      f"{t}.{c}: db type {db_cols[t][c]} does not match declared {dec}")

    # joins resolve on both sides
    for (t, c, rt, rc) in md_joins:
        cols_ok = (t in db_cols and c in db_cols[t] and rt in db_cols and rc in db_cols[rt])
        check(cols_ok, f"join {t}.{c} -> {rt}.{rc}: a column does not exist")
        if not cols_ok:
            continue
        if (t, c, rt, rc) in NON_FK_JOINS:
            continue
        orphans = con.execute(
            f"SELECT count(*) FROM {t} ch WHERE ch.{c} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM {rt} pa WHERE pa.{rc}=ch.{c})").fetchone()[0]
        check(orphans == 0, f"join {t}.{c} -> {rt}.{rc}: {orphans} orphan value(s)")

    con.close()

    if fails:
        print("SCHEMA MATCH: FAIL")
        for m in fails:
            print(f"  - {m}")
        print(f"\n{len(fails)} problem(s)")
        return 1
    print("SCHEMA MATCH: PASS")
    print(f"  40 tables, 784 columns, 103 joins — schema.md == inventory == database; all joins resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
