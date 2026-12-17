#!/usr/bin/env python3
"""
warehouse/verify.py — run every assertion in warehouse/data_design.md against warehouse/wine.duckdb.

Prints a table (id | expected | actual | PASS/FAIL) and exits non-zero if any
assertion fails. Covers:
  * Part B         — the 40-trap contract (with #b second-part rows)
  * materiality    — the #m companions (Addition 2)
  * Part D         — skew and shape (Addition 1)
  * null guard     — FK / grain-date / status-type columns non-null except the
                     permitted exceptions (Addition 3)
"""
import os
import platform
import sys
import csv
import json
import hashlib
import datetime
import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB_PATH = os.path.join(HERE, "wine.duckdb")
INVENTORY = os.path.join(ROOT, "warehouse", "column_inventory.csv")
# The reference build: its seed, its anchor and one content fingerprint per (architecture,
# numpy dispatch). warehouse/build_notes.md explains the values; this file is what is read.
REFERENCE = os.path.join(HERE, "reference_build.json")
BUILD_META = os.path.join(HERE, "build_meta.json")


sys.path.insert(0, ROOT)
from grading.dates import build_anchor  # noqa: E402  (shared with the harness)


def table_cols_ordered():
    cols = {}
    with open(INVENTORY, newline="") as f:
        for row in csv.DictReader(f):
            cols.setdefault(row["table_name"], []).append(row["column_name"])
    return cols


def compute_fingerprint(con):
    """Recompute the content fingerprint directly from the database, using the same
    algorithm the generator uses. This is an independent check: verify.py does not
    trust any value the generator emitted about its own output."""
    parts = []
    for t, cols in table_cols_ordered().items():
        pk = cols[0]
        concat = "||chr(31)||".join([f"coalesce(cast({c} as varchar),'~')" for c in cols])
        h = con.execute(f"SELECT md5(string_agg({concat}, chr(30) ORDER BY {pk})) FROM {t}").fetchone()[0]
        parts.append(f"{t}:{h}")
    return hashlib.md5("\n".join(parts).encode()).hexdigest()


def numpy_dispatch():
    """Which SIMD kernel set numpy will dispatch to on this machine.

    Architecture alone is NOT a sufficient key for the fingerprint, and that is measured, not
    assumed: `x86_64` has produced two different builds — 08024e47… on 18 CI runs and
    65a8093c… on 5 — and the two correlate perfectly with this value across the five
    instrumented runs. The decisive pair (cbad4a4, f13194a) ran on the same CPU model, same
    kernel, same numpy, and dispatched differently. See warehouse/build_notes.md.

    Reported the same way numpy.show_runtime() reports it: a feature counts as dispatched
    when the build compiled a kernel for it AND the CPU exposes it."""
    try:
        from numpy._core._multiarray_umath import __cpu_features__ as feats
    except ImportError:                                       # numpy < 2.0 layout
        from numpy.core._multiarray_umath import __cpu_features__ as feats
    if feats.get("AVX512F"):
        return "AVX512F"
    if feats.get("AVX2"):
        return "AVX2"
    if feats.get("ASIMD") or feats.get("NEON"):
        return "ASIMD"
    return "BASELINE"


def reference_fingerprint():
    """Read the (anchor, fingerprint) recorded for THIS machine's (architecture, dispatch).

    The build is deterministic per (pinned versions, numpy dispatch path) — not per
    architecture, and not per machine: one CPU model produced both x86 values depending on
    which kernels numpy dispatched. warehouse/reference_build.json therefore records one entry
    per (architecture, dispatch) pair and each machine asserts the entry matching both.

    Keyed rather than permissive on purpose. Accepting either x86 value would be a widened
    assertion: it would pass on a machine that produced the WRONG value for its dispatch,
    which is exactly the regression the fingerprint exists to catch.

    Returns (anchor, fingerprint_or_None, arch, dispatch)."""
    arch = platform.machine()
    dispatch = numpy_dispatch()
    ref = reference_build()
    if ref is None:
        return None, None, arch, dispatch
    fp = next((e.get("content_fingerprint") for e in ref.get("fingerprints", [])
               if e.get("architecture") == arch and e.get("numpy_dispatch") == dispatch), None)
    return ref.get("reference_anchor"), fp, arch, dispatch


def reference_build():
    """The contents of warehouse/reference_build.json, or None if the file is missing."""
    if not os.path.exists(REFERENCE):
        return None
    with open(REFERENCE) as f:
        return json.load(f)


def reference_seed():
    """The seed the recorded fingerprints were built with, as warehouse/reference_build.json
    states it, or None if it states none."""
    ref = reference_build()
    return None if ref is None else ref.get("seed")


def generator_default_seed():
    """The value of SEED at the top of warehouse/build.py: the seed of a build that is given no
    --seed, which is the build the fingerprints are recorded for. Read from the source text;
    build.py is not imported, so nothing in it runs."""
    import ast
    with open(os.path.join(HERE, "build.py")) as f:
        tree = ast.parse(f.read())
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "SEED"
                and isinstance(node.value, ast.Constant) and type(node.value.value) is int):
            return node.value.value
    raise RuntimeError("warehouse/build.py has no top-level `SEED = <integer>`")


def reference_seed_problem():
    """None when warehouse/reference_build.json states the seed of the reference build;
    otherwise one sentence saying what is wrong.

    The seed decides which database the recorded fingerprints belong to. Before this check, a
    file with no seed, with a seed that is not an integer or with another integer made every
    build look like "a database at another seed", for which the comparison does not apply, and
    verify.py exited 0. The file is right only if its seed is an integer (true and 20260723.0
    are not) equal to the generator's default seed."""
    ref = reference_build()
    if ref is None:
        return "the file is missing"
    if "seed" not in ref:
        return "it states no seed"
    seed = ref["seed"]
    if type(seed) is not int:
        return f"its seed is {json.dumps(seed)}, which is not an integer"
    default = generator_default_seed()
    if seed != default:
        return (f"its seed is {seed}, and the generator's default seed, the one the "
                f"fingerprints are recorded for, is {default}")
    return None


def built_seed():
    """The seed this database was built with, from the build sidecar; None if the sidecar is
    missing or records none."""
    if not os.path.exists(BUILD_META):
        return None
    with open(BUILD_META) as f:
        return json.load(f).get("seed")


# (id, description, sql, op, threshold)
ASSERTIONS = [
    # ---- Part B: the 40 traps -------------------------------------------- #
    ("1", "reps with >=2 current assignments",
     "SELECT count(*) FROM (SELECT field_representative_id FROM territory_assignment_current WHERE is_current GROUP BY 1 HAVING count(*)>=2)", ">=", 8),
    ("1b", "visits by dual-assignment reps",
     "SELECT count(*) FROM visit_activity WHERE field_representative_id IN (SELECT field_representative_id FROM territory_assignment_current WHERE is_current GROUP BY 1 HAVING count(*)>=2)", ">=", 3000),
    ("2", "past visits: hist territory != current",
     "WITH cur AS (SELECT field_representative_id, territory_id FROM territory_assignment_current WHERE is_current AND assignment_rank=1) SELECT count(*) FROM visit_activity v JOIN territory_assignment_history h ON h.field_representative_id=v.field_representative_id AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date JOIN cur c ON c.field_representative_id=v.field_representative_id WHERE h.territory_id<>c.territory_id", ">=", 5000),
    ("3", "accounts daily != current history",
     "WITH d AS (SELECT trade_party_id, territory_id FROM account_territory_daily WHERE snapshot_date=(SELECT max(snapshot_date) FROM account_territory_daily)), h AS (SELECT trade_party_id, territory_id FROM account_territory_history WHERE is_current_version) SELECT count(*) FROM d JOIN h USING(trade_party_id) WHERE d.territory_id<>h.territory_id", ">=", 150),
    ("4", "lines per visit (fan-out)",
     "SELECT count(*)*1.0/count(DISTINCT visit_activity_id) FROM visit_product_line", ">=", 2.3),
    ("5", "gross / net (discount)",
     "SELECT SUM(gross_sales_amount)/SUM(net_sales_amount) FROM invoice_line WHERE NOT is_credit_note", ">=", 1.15),
    ("6", "APP rows with >=2 invoice lines",
     "SELECT count(*) FROM (SELECT app.account_product_performance_id FROM account_product_performance app JOIN invoice_line il ON il.sold_to_trade_party_id=app.trade_party_id AND il.product_sku_id=app.product_sku_id WHERE app.product_sku_id IS NOT NULL GROUP BY 1 HAVING count(*)>=2)", ">=", 500),
    ("7", "null-month coverage rows",
     "SELECT count(*) FROM ambassador_coverage_month WHERE month_date IS NULL", ">=", 150),
    ("8", "quota rep-quarters with no summary",
     "SELECT count(*) FROM (SELECT DISTINCT field_representative_id, plan_quarter_code FROM quarterly_target_plan WHERE status='ACTIVE') q WHERE NOT EXISTS (SELECT 1 FROM rep_quarter_summary s WHERE s.field_representative_id=q.field_representative_id AND s.plan_quarter_code=q.plan_quarter_code)", ">=", 10),
    ("9", "non-vintage labels",
     "SELECT count(DISTINCT l.label_id) FROM label l JOIN vintage v ON v.label_id=l.label_id WHERE v.is_non_vintage AND v.vintage_year IS NULL", ">=", 250),
    ("9b", "invoice lines for non-vintage labels",
     "SELECT count(*) FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage v ON v.vintage_id=s.vintage_id WHERE v.is_non_vintage", ">=", 3000),
    ("10", "trading-not-working days",
     "SELECT count(*) FROM calendar_date WHERE is_trading_day AND NOT is_working_day", ">=", 250),
    ("11", "min per-team visit count",
     "WITH team AS (SELECT tac.field_representative_id, substr(t.territory_code,1,3) tm FROM territory_assignment_current tac JOIN territory t ON t.territory_id=tac.territory_id WHERE tac.is_current AND tac.assignment_rank=1) SELECT min(c) FROM (SELECT tm, count(*) c FROM visit_activity v JOIN team USING(field_representative_id) GROUP BY tm)", ">=", 5000),
    ("12", "retail / supplier value",
     "SELECT SUM(retail_value_reporting)/SUM(supplier_value_reporting) FROM depletion_measurement WHERE period_type='YEAR_TO_DATE'", ">=", 2.0),
    ("13", "requested / shipped",
     "SELECT SUM(requested_bottles)*1.0/SUM(shipped_bottles) FROM allocation_line", ">=", 2.0),
    ("14", "all-version / latest-version forecast",
     "WITH latest AS (SELECT product_sku_id, sales_region_id, forecast_period_start_date, max(forecast_version) mv FROM supply_forecast GROUP BY 1,2,3) SELECT (SELECT SUM(forecast_bottles) FROM supply_forecast)*1.0 / (SELECT SUM(f.forecast_bottles) FROM supply_forecast f JOIN latest l ON l.product_sku_id=f.product_sku_id AND l.sales_region_id=f.sales_region_id AND l.forecast_period_start_date=f.forecast_period_start_date AND l.mv=f.forecast_version)", ">=", 1.8),
    ("15", "team / rep goal",
     "SELECT SUM(team_volume_bottles_goal)*1.0/SUM(rep_volume_bottles_goal) FROM quarterly_target_plan WHERE status='ACTIVE'", ">=", 4.0),
    ("16", "ordered / dispatched",
     "SELECT SUM(ordered_bottles)*1.0/SUM(dispatched_bottles) FROM order_line", ">=", 1.08),
    ("16b", "short-shipped lines",
     "SELECT count(*) FROM order_line WHERE dispatched_bottles < ordered_bottles", ">=", 2000),
    ("17", "venues/outlets not placing orders",
     "SELECT count(*) FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET') AND places_orders=false", ">=", 120),
    ("18", "contacts per live outlet",
     "SELECT count(*)*1.0/count(DISTINCT outlet_trade_party_id) FROM party_affiliation WHERE relationship_end_date IS NULL", ">=", 2.0),
    ("18b", "outlets with >1 live primary",
     "SELECT count(*) FROM (SELECT outlet_trade_party_id FROM party_affiliation WHERE relationship_end_date IS NULL AND is_primary_contact GROUP BY 1 HAVING count(*)>1)", "==", 0),
    ("19", "vacant _OPEN reps",
     "SELECT count(*) FROM field_representative WHERE representative_code LIKE '%\\_OPEN' ESCAPE '\\'", ">=", 5),
    ("20", "team prefixes at hierarchy_level 3",
     "SELECT count(DISTINCT substr(territory_code,1,3)) FROM territory WHERE hierarchy_level=3", "==", 2),
    ("21", "history rows: system window != valid",
     "SELECT count(*) FROM territory_assignment_history WHERE CAST(system_start_at AS DATE) <> valid_from_date", ">=", 100),
    ("22", "non-current history versions",
     "SELECT count(*) FROM territory_assignment_history WHERE NOT is_current_version", ">=", 100),
    ("23", "distinct org node levels",
     "SELECT count(DISTINCT node_level) FROM sales_organization", ">=", 5),
    ("24", "ACR tree depth - AMB tree depth",
     "SELECT (SELECT max(hierarchy_level) FROM territory WHERE territory_code LIKE 'ACR%') - (SELECT max(hierarchy_level) FROM territory WHERE territory_code LIKE 'AMB%')", ">=", 1),
    ("25", "labels prefixing another label",
     "SELECT count(*) FROM label a WHERE EXISTS (SELECT 1 FROM label b WHERE b.label_id<>a.label_id AND b.label_name LIKE a.label_name || ' %')", ">=", 10),
    ("26", "non-vintage placeholder flat rows",
     "SELECT count(*) FROM product_hierarchy_flat WHERE level_2_type='NON_VINTAGE_PLACEHOLDER'", ">=", 250),
    ("27", "visits submitted in a different month",
     "SELECT count(*) FROM visit_activity WHERE date_trunc('month', submitted_at) <> date_trunc('month', CAST(visit_date AS TIMESTAMP))", ">=", 3000),
    ("28", "events run in a different month",
     "SELECT count(*) FROM tasting_event WHERE date_trunc('month', planned_start_at) <> date_trunc('month', CAST(actual_start_date AS TIMESTAMP))", ">=", 150),
    ("29", "invited / actual attendees",
     "SELECT SUM(invited_attendee_count)*1.0/SUM(actual_attendee_count) FROM tasting_event WHERE status IN ('HELD','RECONCILED')", ">=", 1.3),
    ("30", "messages dispatched in a different week",
     "SELECT count(*) FROM outbound_message WHERE date_trunc('week', dispatched_at) <> date_trunc('week', scheduled_send_at)", ">=", 3000),
    ("31", "all / month-only depletion volume",
     "SELECT (SELECT SUM(volume_litres) FROM depletion_measurement)*1.0 / (SELECT SUM(volume_litres) FROM depletion_measurement WHERE period_type='MONTH')", ">=", 2.0),
    ("31b", "distinct period types",
     "SELECT count(DISTINCT period_type) FROM depletion_measurement", "==", 4),
    ("32", "providers populating metric_1",
     "SELECT count(DISTINCT data_source_name) FROM depletion_measurement WHERE metric_1 IS NOT NULL", ">=", 2),
    ("33", "all / single-type forecast",
     "SELECT (SELECT SUM(forecast_bottles) FROM supply_forecast)*1.0 / (SELECT SUM(forecast_bottles) FROM supply_forecast WHERE forecast_type='CONSTRAINED')", ">=", 2.5),
    ("33b", "distinct forecast types",
     "SELECT count(DISTINCT forecast_type) FROM supply_forecast", "==", 3),
    ("34", "SUPERSEDED plans",
     "SELECT count(*) FROM quarterly_target_plan WHERE status='SUPERSEDED'", ">=", 50),
    ("34b", "all / non-superseded quota",
     "SELECT (SELECT SUM(rep_volume_bottles_goal) FROM quarterly_target_plan)*1.0 / (SELECT SUM(rep_volume_bottles_goal) FROM quarterly_target_plan WHERE status<>'SUPERSEDED')", ">=", 1.15),
    ("35", "coverage rows per account",
     "SELECT count(*)*1.0/count(DISTINCT trade_party_id) FROM ambassador_coverage_month WHERE month_date IS NOT NULL", ">=", 6.0),
    ("36", "visit / completed count",
     "SELECT SUM(visit_count)*1.0/SUM(completed_visit_count) FROM rep_quarter_summary", ">=", 1.10),
    ("37", "sum distinct_account / true distinct",
     "SELECT (SELECT SUM(distinct_account_count) FROM rep_quarter_summary)*1.0 / (SELECT count(DISTINCT trade_party_id) FROM rep_quarter_summary)", ">=", 2.0),
    ("37b", "max distinct_account_count",
     "SELECT max(distinct_account_count) FROM rep_quarter_summary", "==", 1),
    ("38", "prior-structure org rows",
     "SELECT count(*) FROM sales_organization WHERE valid_to_date <> DATE '9999-12-31'", ">=", 20),
    ("39", "cost of goods / net sales",
     "SELECT SUM(cost_of_goods_amount)/SUM(net_sales_amount) FROM invoice_line WHERE NOT is_credit_note", "<=", 0.80),
    ("40", "superseded permission rows",
     "SELECT count(*) FROM party_contact_permission WHERE NOT is_latest_for_channel", ">=", 300),
    ("40b", "unreachable parties (withdrawn/denied + none)",
     "SELECT (SELECT count(*) FROM party_contact_permission WHERE is_latest_for_channel AND permission_state IN ('WITHDRAWN','DENIED')) + (SELECT count(*) FROM trade_party tp WHERE NOT EXISTS (SELECT 1 FROM party_contact_permission p WHERE p.trade_party_id=tp.trade_party_id))", ">=", 200),

    # warehouse/schema.md:524 states delisted_date is "Null while active". The generator drew the
    # two columns independently until 2026-08-02, so the built data contradicted the frozen
    # corpus: 337 SKUs were is_active with a delisted_date, 249 of them already past. A model
    # reading the corpus literally got 3075 active SKUs; one that also excluded past-dated
    # delistings got 2826, and both were defensible against the prose. This pins the corpus
    # reading so the claim cannot drift again. It fails (337) on any build before that fix.
    ("41", "active SKUs carrying a delisted_date (corpus says null while active)",
     "SELECT count(*) FROM product_sku WHERE is_active AND delisted_date IS NOT NULL", "==", 0),
    ("41b", "delisted SKUs that do carry a delisting date",
     "SELECT count(*) FROM product_sku WHERE NOT is_active AND delisted_date IS NOT NULL", ">=", 200),

    # ---- materiality companions (Addition 2) ----------------------------- #
    ("3m", "share of book misplaced by history",
     "WITH d AS (SELECT trade_party_id, territory_id FROM account_territory_daily WHERE snapshot_date=(SELECT max(snapshot_date) FROM account_territory_daily)), h AS (SELECT trade_party_id, territory_id FROM account_territory_history WHERE is_current_version) SELECT count(*) FILTER (WHERE d.territory_id<>h.territory_id)*1.0/count(*) FROM d JOIN h USING(trade_party_id)", ">=", 0.10),
    ("8m", "quota reps with no activity (share)",
     "SELECT count(*) FILTER (WHERE s.field_representative_id IS NULL)*1.0/count(*) FROM (SELECT DISTINCT field_representative_id FROM quarterly_target_plan) q LEFT JOIN (SELECT DISTINCT field_representative_id FROM rep_quarter_summary) s ON s.field_representative_id=q.field_representative_id", ">=", 0.20),
    ("17m", "non-buyers among venues/outlets (share)",
     "SELECT count(*) FILTER (WHERE places_orders=false)*1.0/count(*) FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET')", ">=", 0.10),
    ("19m", "vacancies among headcount (share)",
     "SELECT count(*) FILTER (WHERE representative_code LIKE '%\\_OPEN' ESCAPE '\\')*1.0/count(*) FROM field_representative", ">=", 0.08),
    ("21m", "disagreeing-window history rows (share)",
     "SELECT count(*) FILTER (WHERE CAST(system_start_at AS DATE)<>valid_from_date)*1.0/count(*) FROM territory_assignment_history", ">=", 0.25),
    ("22m", "superseded history rows (share)",
     "SELECT count(*) FILTER (WHERE NOT is_current_version)*1.0/count(*) FROM territory_assignment_history", ">=", 0.25),
    ("28m", "rescheduled events (share)",
     "SELECT count(*) FILTER (WHERE date_trunc('month',planned_start_at)<>date_trunc('month',CAST(actual_start_date AS TIMESTAMP)))*1.0/count(*) FROM tasting_event WHERE planned_start_at IS NOT NULL AND actual_start_date IS NOT NULL", ">=", 0.10),
    ("38m", "prior-structure org rows (share)",
     "SELECT count(*) FILTER (WHERE valid_to_date<>DATE '9999-12-31')*1.0/count(*) FROM sales_organization", ">=", 0.30),

    # ---- Part D: skew and shape (Addition 1) ----------------------------- #
    ("D1", "top 10% accounts share of bottles",
     "WITH a AS (SELECT sold_to_trade_party_id, SUM(invoiced_bottles) b FROM invoice_line WHERE NOT is_credit_note GROUP BY 1), r AS (SELECT b, ntile(10) OVER (ORDER BY b DESC) nt FROM a) SELECT SUM(b) FILTER (WHERE nt=1)*1.0/SUM(b) FROM r", ">=", 0.50),
    ("D2", "top 10% labels share of bottles",
     "WITH a AS (SELECT v.label_id, SUM(il.invoiced_bottles) b FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage v ON v.vintage_id=s.vintage_id WHERE NOT il.is_credit_note GROUP BY 1), r AS (SELECT b, ntile(10) OVER (ORDER BY b DESC) nt FROM a) SELECT SUM(b) FILTER (WHERE nt=1)*1.0/SUM(b) FROM r", ">=", 0.55),
    ("D3", "top 20% reps share of visits",
     "WITH a AS (SELECT field_representative_id, count(*) c FROM visit_activity GROUP BY 1), r AS (SELECT c, ntile(5) OVER (ORDER BY c DESC) nt FROM a) SELECT SUM(c) FILTER (WHERE nt=1)*1.0/SUM(c) FROM r", ">=", 0.35),
    ("D4", "buyers with no invoice in 12m (share)",
     "WITH b AS (SELECT trade_party_id FROM trade_party WHERE places_orders), recent AS (SELECT DISTINCT sold_to_trade_party_id t FROM invoice_line WHERE invoice_date >= CURRENT_DATE - INTERVAL 12 MONTH AND NOT is_credit_note) SELECT count(*) FILTER (WHERE r.t IS NULL)*1.0/count(*) FROM b LEFT JOIN recent r ON r.t=b.trade_party_id", ">=", 0.25),
    ("D5", "accounts with no visit in quarter (share)",
     "WITH acc AS (SELECT trade_party_id FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')), vis AS (SELECT DISTINCT trade_party_id t FROM visit_activity WHERE visit_date >= CURRENT_DATE - INTERVAL 3 MONTH) SELECT count(*) FILTER (WHERE v.t IS NULL)*1.0/count(*) FROM acc LEFT JOIN vis v ON v.t=acc.trade_party_id", ">=", 0.15),
    ("D6a", "min lines per visit",
     "SELECT min(n) FROM (SELECT visit_activity_id, count(*) n FROM visit_product_line GROUP BY 1)", "==", 1),
    ("D6b", "max lines per visit",
     "SELECT max(n) FROM (SELECT visit_activity_id, count(*) n FROM visit_product_line GROUP BY 1)", ">=", 8),
    ("D6c", "stddev lines per visit",
     "SELECT stddev_samp(n) FROM (SELECT visit_activity_id, count(*) n FROM visit_product_line GROUP BY 1)", ">=", 1.0),
    ("D7a", "max account listing share of catalogue",
     "SELECT max(c)*1.0/(SELECT count(*) FROM label) FROM (SELECT trade_party_id, count(DISTINCT label_id) c FROM account_product_performance GROUP BY 1)", "<=", 0.25),
    ("D7b", "density of (account,label) pairs",
     "SELECT count(*)*1.0/((SELECT count(DISTINCT trade_party_id) FROM account_product_performance)*(SELECT count(*) FROM label)) FROM account_product_performance", "<=", 0.30),
    ("D8", "order value p90 / median",
     "WITH o AS (SELECT sales_order_id, SUM(line_net_amount) v FROM order_line GROUP BY 1) SELECT quantile_cont(v,0.9)/quantile_cont(v,0.5) FROM o", ">=", 4.0),

    # ---- Part E: schema-fidelity guards (generator pass) ------------------ #
    # schema.md: "Non-vintage sparkling wines, most of the spirits and all of the
    # vermouths are released without a year." These lock the data to that statement.
    ("E1", "VERMOUTH non-vintage share",
     "SELECT count(*) FILTER (WHERE NOT l.is_vintage_dated)*1.0/count(*) FROM label l JOIN portfolio p ON p.portfolio_id=l.portfolio_id WHERE p.beverage_category='VERMOUTH'", "==", 1.0),
    ("E2", "SPIRIT non-vintage share",
     "SELECT count(*) FILTER (WHERE NOT l.is_vintage_dated)*1.0/count(*) FROM label l JOIN portfolio p ON p.portfolio_id=l.portfolio_id WHERE p.beverage_category='SPIRIT'", ">=", 0.75),
    ("E3", "SPARKLING_WINE non-vintage share",
     "SELECT count(*) FILTER (WHERE NOT l.is_vintage_dated)*1.0/count(*) FROM label l JOIN portfolio p ON p.portfolio_id=l.portfolio_id WHERE p.beverage_category='SPARKLING_WINE'", ">=", 0.50),
    ("E4", "FORTIFIED_WINE non-vintage share",
     "SELECT count(*) FILTER (WHERE NOT l.is_vintage_dated)*1.0/count(*) FROM label l JOIN portfolio p ON p.portfolio_id=l.portfolio_id WHERE p.beverage_category='FORTIFIED_WINE'", ">=", 0.40),
    ("E5", "STILL_WINE non-vintage share (must stay low)",
     "SELECT count(*) FILTER (WHERE NOT l.is_vintage_dated)*1.0/count(*) FROM label l JOIN portfolio p ON p.portfolio_id=l.portfolio_id WHERE p.beverage_category='STILL_WINE'", "<=", 0.15),
    # depletion density: a fully pinned query must rest on a defensible number of rows
    ("E6", "min rows per fully-pinned depletion cell (producer x provider x basis x MONTH x 12m)",
     "SELECT min(n) FROM (SELECT producer_id, count(*) n FROM depletion_measurement WHERE period_type='MONTH' AND data_source_name='PANEL_PROVIDER_A' AND measurement_basis='DEPLETION' AND period_start_date >= CURRENT_DATE - INTERVAL 12 MONTH GROUP BY 1)", ">=", 20),
    # trap 25 materiality: the absorbed longer-named label must carry real volume
    ("E7", "prefix-pair labels where the longer name holds 20-60% of the shorter",
     "WITH v AS (SELECT l.label_name nm, sum(il.invoiced_bottles) b FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage vi ON vi.vintage_id=s.vintage_id JOIN label l ON l.label_id=vi.label_id WHERE NOT il.is_credit_note AND il.invoice_date >= CURRENT_DATE - INTERVAL 24 MONTH GROUP BY 1) SELECT count(*) FROM v s JOIN v lg ON lg.nm = s.nm || ' Grand Cru' WHERE lg.b >= 0.20*s.b AND lg.b <= 0.60*s.b", ">=", 3),

    # ---- Part F: pinned-entity guards ------------------------------------ #
    # Every entity named in a gold question (core/gold_questions.py ENTITIES) depends on a
    # generator-produced property. A rebuild can silently change it and leave the
    # question ungradeable or its trap dead. One assertion per pin, asserting exactly
    # the property that question needs.
    ("F1", "T26 pin 'Cuvee 15' is non-vintage with a NON_VINTAGE_PLACEHOLDER row",
     "SELECT count(*) FROM label l WHERE l.label_id='LB000000000015' AND NOT l.is_vintage_dated AND EXISTS (SELECT 1 FROM product_hierarchy_flat phf WHERE phf.level_3_id=l.label_id AND phf.level_2_type='NON_VINTAGE_PLACEHOLDER')", "==", 1),
    ("F2", "T26 pin has material recent sales",
     "SELECT count(*) FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage v ON v.vintage_id=s.vintage_id WHERE v.label_id='LB000000000015' AND NOT il.is_credit_note AND il.invoice_date >= CURRENT_DATE - INTERVAL 24 MONTH", ">=", 100),
    ("F3", "T14/T33 pin SKU has >=2 forecast versions in the quarter the question asks about",
     "SELECT count(DISTINCT forecast_version) FROM supply_forecast WHERE product_sku_id='SKU000000003115' AND forecast_period_start_date >= date_trunc('quarter', CURRENT_DATE) + INTERVAL 3 MONTH AND forecast_period_start_date < date_trunc('quarter', CURRENT_DATE) + INTERVAL 6 MONTH", ">=", 2),
    ("F4", "T14/T33 pin SKU carries all three forecast types in that same quarter",
     "SELECT count(DISTINCT forecast_type) FROM supply_forecast WHERE product_sku_id='SKU000000003115' AND forecast_period_start_date >= date_trunc('quarter', CURRENT_DATE) + INTERVAL 3 MONTH AND forecast_period_start_date < date_trunc('quarter', CURRENT_DATE) + INTERVAL 6 MONTH", "==", 3),
    ("F5", "T13 pin release has shipped allocation lines",
     "SELECT count(*) FROM allocation_line WHERE allocation_release_id='AR000000000101' AND shipped_bottles > 0", ">=", 20),
    ("F6", "T31 pin producer has depletion rows at the pinned provider and basis",
     "SELECT count(*) FROM depletion_measurement dm JOIN producer p ON p.producer_id=dm.producer_id WHERE p.producer_name='Producer 12' AND dm.period_type='MONTH' AND dm.data_source_name='PANEL_PROVIDER_A' AND dm.measurement_basis='DEPLETION' AND dm.period_start_date >= CURRENT_DATE - INTERVAL 12 MONTH", ">=", 20),
    ("F7", "B07 pin producer has portfolios",
     "SELECT count(*) FROM portfolio p JOIN producer pr ON pr.producer_id=p.producer_id WHERE pr.producer_name='Producer 12'", ">=", 1),
    ("F8", "T21/T22 pin territory has assignment history",
     "SELECT count(*) FROM territory_assignment_history WHERE territory_id='TER000000000009'", ">=", 2),
    ("F9", "T25 pin label's 'Grand Cru' twin holds 20-60% of its volume",
     "WITH v AS (SELECT l.label_name nm, sum(il.invoiced_bottles) b FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id JOIN vintage vi ON vi.vintage_id=s.vintage_id JOIN label l ON l.label_id=vi.label_id WHERE NOT il.is_credit_note AND il.invoice_date >= CURRENT_DATE - INTERVAL 24 MONTH GROUP BY 1) SELECT count(*) FROM v s JOIN v lg ON lg.nm = s.nm || ' Grand Cru' WHERE s.nm='Chateau Reserve 3' AND lg.b >= 0.20*s.b AND lg.b <= 0.60*s.b", "==", 1),
]

# ---- Null guard (Addition 3) --------------------------------------------- #
# Guarded universe: FK columns, grain date columns, status/type columns.
# Permitted-null exceptions from warehouse/data_design.md Part C.
PERMITTED_NULL = {
    "trade_party": {"parent_trade_party_id", "party_group_id"},
    "field_representative": {"line_manager_representative_id"},
    "territory": {"parent_territory_id"},
    "sales_region": {"parent_sales_region_id"},
    "sales_organization": {"level_4_id", "level_5_id", "level_6_id", "manager_representative_id"},
    "territory_assignment_history": {"superseded_by_id"},
    "account_territory_history": {"superseded_by_id"},
    "visit_activity": {"parent_visit_activity_id", "tasting_event_id", "sales_order_id"},
    "tasting_event": {"parent_tasting_event_id", "venue_trade_party_id"},
    "event_attendee": {"trade_party_id", "field_representative_id"},
    "outbound_message": {"visit_activity_id", "tasting_event_id"},
    "order_line": {"allocation_line_id"},
    "invoice_line": {"sales_order_id", "order_line_id"},
    "account_product_performance": {"product_sku_id"},
    "depletion_measurement": {"product_sku_id"},
    "allocation_line": {"product_sku_id"},
    "party_contact_permission": {"captured_by_representative_id"},
    "semester_engagement_plan": {"focus_portfolio_id"},
    "quarterly_target_plan": {"plan_owner_manager_id"},
    "ambassador_coverage_month": {"territory_id", "field_representative_id", "sales_region_id", "month_date"},
}
# Grain date columns that must be non-null (month_date handled as a permitted exception above).
GRAIN_DATES = {
    "calendar_date": ["calendar_date"],
    "visit_activity": ["visit_date"],
    "sales_order": ["order_date"],
    "invoice_line": ["invoice_date"],
    "account_territory_daily": ["snapshot_date"],
    "account_quarter_snapshot": ["snapshot_date"],
    "depletion_measurement": ["period_start_date", "period_end_date"],
    "supply_forecast": ["forecast_period_start_date"],
    "quarterly_target_plan": ["quarter_start_date", "quarter_end_date"],
    "ambassador_coverage_month": ["month_date"],
}


def guarded_columns(con):
    """Return list of (table, column) under the null guard."""
    rows = con.execute("""
        SELECT c.table_name, c.column_name
        FROM information_schema.columns c
        WHERE c.table_schema='main'
    """).fetchall()
    fk = con.execute("""
        SELECT k.table_name, k.column_name
        FROM information_schema.table_constraints t
        JOIN information_schema.key_column_usage k USING(constraint_name)
        WHERE t.constraint_type='FOREIGN KEY' AND t.table_schema='main'
    """).fetchall()
    fkset = {(t, c) for t, c in fk}
    guarded = set()
    for t, c in rows:
        if (t, c) in fkset:
            guarded.add((t, c))
        elif c == "status" or c.endswith("_status") or c.endswith("_type"):
            guarded.add((t, c))
    for t, cols in GRAIN_DATES.items():
        for c in cols:
            guarded.add((t, c))
    return sorted(guarded)


def run():
    if not os.path.exists(DB_PATH):
        print("warehouse/wine.duckdb not found — run python warehouse/build.py first", file=sys.stderr)
        return 2
    con = duckdb.connect(DB_PATH, read_only=True)
    anchor = build_anchor()  # anchor-relative windows use this, not the wall clock

    results = []
    for key, desc, sql, op, thr in ASSERTIONS:
        sql = sql.replace("CURRENT_DATE", f"DATE '{anchor}'")
        try:
            val = con.execute(sql).fetchone()[0]
        except Exception as e:
            results.append((key, desc, f"ERR {op} {thr}", str(e).splitlines()[0][:40], False))
            continue
        actual = None if val is None else float(val)
        if actual is None:
            ok = False
        elif op == ">=":
            ok = actual >= thr
        elif op == "<=":
            ok = actual <= thr
        elif op == "==":
            ok = actual == thr
        else:
            ok = False
        exp = f"{op} {thr}"
        act = "NULL" if actual is None else (f"{actual:.4g}")
        results.append((key, desc, exp, act, ok))

    # null guard
    guard_fail = []
    for t, c in guarded_columns(con):
        if c in PERMITTED_NULL.get(t, set()):
            continue
        n = con.execute(f"SELECT count(*) FROM {t} WHERE {c} IS NULL").fetchone()[0]
        if n > 0:
            guard_fail.append((t, c, n))

    # ---- print ----
    print(f"{'id':<5} {'expected':<10} {'actual':<12} {'result':<6} description")
    print("-" * 88)
    npass = 0
    for key, desc, exp, act, ok in results:
        print(f"{key:<5} {exp:<10} {act:<12} {'PASS' if ok else 'FAIL':<6} {desc}")
        npass += ok
    print("-" * 88)
    print(f"assertions: {npass}/{len(results)} passed")

    print()
    if guard_fail:
        print("NULL GUARD: FAIL")
        for t, c, n in guard_fail:
            print(f"  {t}.{c}: {n} null(s) not permitted")
    else:
        print("NULL GUARD: PASS (no disallowed nulls in FK / grain-date / status-type columns)")

    # ---- fingerprint check (independent recomputation) ----
    print()
    got = compute_fingerprint(con)
    ref_anchor, ref_fp, arch, dispatch = reference_fingerprint()
    fp_fail = False
    key = f"{arch}/{dispatch}"
    seed, ref_seed = built_seed(), reference_seed()
    seed_problem = reference_seed_problem()
    if seed_problem is not None:
        # checked first: with a wrong reference seed every branch below would compare against
        # a seed that is not the reference, and the seed branch would call it not applicable
        fp_fail = True
        print(f"FINGERPRINT: FAIL — warehouse/reference_build.json cannot be used: {seed_problem}")
        print(f"  this build produced {got}")
    elif seed is not None and seed != ref_seed:
        # every recorded fingerprint belongs to the reference seed; a database built with
        # another seed has nothing to be compared with, which is not a failure
        print(f"FINGERPRINT: computed {got} for seed {seed} on {key}; no reference "
              f"fingerprint is recorded for that seed (the reference is for seed "
              f"{ref_seed}) — comparison N/A at this seed")
    elif ref_fp is None:
        fp_fail = True
        print(f"FINGERPRINT: FAIL — no value recorded for '{key}'")
        print(f"  this build produced {got}")
        print(f"  record it in warehouse/reference_build.json under fingerprints: "
              f'{{"architecture": "{arch}", "numpy_dispatch": "{dispatch}", '
              f'"content_fingerprint": "{got}"}}')
    elif anchor != ref_anchor:
        print(f"FINGERPRINT: computed {got} for anchor {anchor} on {key}; "
              f"reference recorded for {ref_anchor} — comparison N/A at this anchor")
    elif got == ref_fp:
        print(f"FINGERPRINT: PASS ({key}: recomputed {got} == recorded)")
    else:
        fp_fail = True
        print(f"FINGERPRINT: FAIL ({key}: recomputed {got} != recorded {ref_fp})")

    con.close()
    ok_all = (npass == len(results)) and not guard_fail and not fp_fail
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(run())
