"""
declined/linked_tables_join_graph.py — the FK graph, built from the corpus's declared joins.

Built from warehouse/schema.md's `**Joins**:` lines and NEVER from the database's
information_schema. The reason is measured, not stylistic: the DDL carries 99 FOREIGN KEY
constraints against the schema's 103 declared edges, and the four missing ones include both
edges touching `calendar_date` — the DB-side graph isolates exactly the kind of table
expansion exists to reach. The negative-control assertion below pins that fact so a future
"simplification" to duckdb_constraints() fails loudly instead of silently severing edges.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from retrieval import chunks as chunks_mod                    # noqa: E402

_EDGE = re.compile(r"^- (\w+)\.(\w+) -> (\w+)\.(\w+)\s*$", re.M)

EXPECTED_EDGES = 103
EXPECTED_SELF_LOOPS = 8
EXPECTED_DDL_FKS = 99      # the negative control's pin


def build_graph():
    """Parse the declared joins. Returns (edges, adjacency).

    edges: list of (table_a, col_a, table_b, col_b), directed as written.
    adjacency: undirected dict table -> set(tables), SELF-LOOPS EXCLUDED — a self-loop
    (e.g. sales_region.parent_sales_region_id -> sales_region.sales_region_id) never
    connects two components and never reaches a new table, so it plays no part in either
    connectivity or expansion. All 103 edges are kept in `edges` for inspection.
    """
    [path] = chunks_mod.CORPUS_WHITELIST
    txt = open(path).read()
    edges = _EDGE.findall(txt)
    adjacency = {}
    for a, _, b, _ in edges:
        if a == b:
            continue
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)
    assert_graph(edges, adjacency)
    return edges, adjacency


def assert_graph(edges, adjacency):
    # [1] the declared count, exactly
    assert len(edges) == EXPECTED_EDGES, f"expected {EXPECTED_EDGES} edges, got {len(edges)}"

    # [5] self-loops counted and excluded from adjacency
    loops = [e for e in edges if e[0] == e[2]]
    assert len(loops) == EXPECTED_SELF_LOOPS, f"self-loops {len(loops)} != {EXPECTED_SELF_LOOPS}"
    for t, ns in adjacency.items():
        assert t not in ns, f"self-loop leaked into adjacency: {t}"

    # [2] calendar_date is connected on the schema-side graph
    assert len(adjacency.get("calendar_date", ())) > 0, "calendar_date isolated — wrong source?"

    # [3] every endpoint is a real table chunk
    import duckdb
    con = duckdb.connect(os.path.join(chunks_mod.ROOT, "warehouse", "wine.duckdb"), read_only=True)
    tables = {r[0] for r in con.execute("select table_name from duckdb_tables()").fetchall()}
    con.close()
    bad = {t for a, _, b, _ in edges for t in (a, b)} - tables
    assert not bad, f"edges reference unknown tables: {sorted(bad)}"

    # [4] negative control: the DDL-side graph has 99 FKs and isolates calendar_date.
    # This asserts the REASON the graph is built from the corpus. If the DDL ever grows the
    # missing constraints, this fires and the choice gets re-examined rather than persisting
    # on a stale justification.
    con = duckdb.connect(os.path.join(chunks_mod.ROOT, "warehouse", "wine.duckdb"), read_only=True)
    n = con.execute("select count(*) from duckdb_constraints() "
                    "where constraint_type='FOREIGN KEY'").fetchone()[0]
    cal = con.execute("select count(*) from duckdb_constraints() "
                      "where constraint_type='FOREIGN KEY' and "
                      "(table_name='calendar_date' or constraint_text like '%calendar_date%')"
                      ).fetchone()[0]
    con.close()
    assert n == EXPECTED_DDL_FKS, f"DDL FK count moved: {n} != {EXPECTED_DDL_FKS}"
    assert cal == 0, f"DDL now covers calendar_date ({cal} constraints) — re-examine the source choice"


def components(tables, adjacency):
    """Connected components of a table set, using only edges internal to the set."""
    tables = set(tables)
    seen, comps = set(), []
    for start in sorted(tables):
        if start in seen:
            continue
        comp, stack = set(), [start]
        while stack:
            t = stack.pop()
            if t in comp:
                continue
            comp.add(t)
            stack.extend((adjacency.get(t, set()) & tables) - comp)
        seen |= comp
        comps.append(sorted(comp))
    return comps


def degree(adjacency, table):
    return len(adjacency.get(table, ()))


if __name__ == "__main__":
    edges, adj = build_graph()
    print(f"edges {len(edges)}  (self-loops {sum(1 for e in edges if e[0]==e[2])})  "
          f"tables in graph {len(adj)}")
    print("degrees of the four tables the approval names as likely misses:")
    for t in ("calendar_date", "sales_organization", "supply_forecast",
              "party_contact_permission"):
        print(f"  {t:26} degree {degree(adj, t)}  neighbours {sorted(adj.get(t, []))}")
