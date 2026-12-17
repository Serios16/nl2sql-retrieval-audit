#!/usr/bin/env python3
"""
warehouse/build.py — build warehouse/wine.duckdb from nothing.

    python warehouse/build.py

Re-running rebuilds the database from scratch. No manual steps.

Determinism
-----------
One seed: SEED below, unless --seed gives another. All randomness comes from a single numpy
Generator derived from it. Two runs on the same calendar day produce byte-identical output.

Dates are load-relative
-----------------------
Every date is anchored to GEN_DATE = date.today() at run time, never to a hardcoded
literal. The calendar extends ~11 months past GEN_DATE so current-period questions have
data; "this quarter" / "last month" stay correct whenever this is run.

The data conditions this generator must satisfy are the contract in warehouse/data_design.md
(Parts B, C, D and the materiality companions). warehouse/verify.py checks them.
"""

import csv
import math
import os
import time
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import duckdb

# --------------------------------------------------------------------------- #
# One seed, set once, in one place. This is the default, and the seed every recorded
# fingerprint was built with; --seed replaces it for one build.
SEED = 20260723
# --------------------------------------------------------------------------- #

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMA_SQL = os.path.join(HERE, "schema.sql")
INVENTORY = os.path.join(ROOT, "warehouse", "column_inventory.csv")
DB_PATH = os.path.join(HERE, "wine.duckdb")

SENTINEL = np.datetime64(date(9999, 12, 31))

# GEN_DATE / LOAD_TS are the single generation anchor. They are set once in main()
# from --as-of (default date.today()). Nothing else in this module reads the clock;
# every date derives from GEN_DATE.
GEN_DATE = None
LOAD_TS = None

rng = np.random.default_rng(SEED)


# ----------------------------- helpers ------------------------------------- #
def load_table_cols():
    cols = {}
    with open(INVENTORY, newline="") as f:
        for row in csv.DictReader(f):
            cols.setdefault(row["table_name"], []).append(row["column_name"])
    return cols


TABLE_COLS = load_table_cols()


def ids(prefix, n, start=1):
    return np.array([f"{prefix}{i:012d}" for i in range(start, start + n)], dtype=object)


# --------------------------------------------------------------------------- #
# CROSS-DISPATCH EXACTNESS
#
# The goal was a content fingerprint identical on ARM and x86. IEEE754 guarantees only
# + - * / and sqrt are correctly rounded; pow/exp/log are libm, and numpy dispatches
# different SIMD loops per instruction set, so their last bit can differ. A last-bit
# difference in a probability array does not just move a value — it flips which row is
# selected, so the whole dataset diverges.
#
# Everything below therefore uses INTEGER arithmetic for anything that decides a
# selection, and only + - * / on floats.
#
# THE GOAL IS NOT MET, and stating it as an invariant here was misleading. Three distinct
# builds are recorded in warehouse/reference_build.json, keyed by (architecture, numpy dispatch) — including
# two on x86_64 alone, from the same CPU model, differing only in whether numpy dispatched
# AVX-512. The remaining divergence is inside numpy's own kernels, not in this file, and
# chasing it further was stopped deliberately. What this section did achieve is removing
# every explicit libm call from the selection path; what it did not achieve is bit-identity.
# Behaviour: docs/limitations.md, "Platform", and warehouse/build_notes.md. Recorded values:
# warehouse/reference_build.json.
# --------------------------------------------------------------------------- #
WEIGHT_SCALE = 1 << 30          # fixed-point denominator for integer weights


def _int_pow_ratio(k, s_num, s_den):
    """k ** (s_num/s_den) as an integer-scaled reciprocal weight, computed without libm.

    The Zipf exponents used here are all of the form n/20 (1.0, 1.05, 1.1, 1.15, 1.2), so
    k**s = (k**s_num)**(1/s_den) is an integer root of an integer power. integer_nthroot by
    Newton's method is exact and identical on every platform.
    """
    powed = k ** s_num                      # exact big-integer power
    if s_den == 1:
        root = powed
    else:                                   # exact integer n-th root, Newton
        if powed < 2:
            root = powed
        else:
            x = 1 << ((powed.bit_length() + s_den - 1) // s_den + 1)
            while True:
                y = ((s_den - 1) * x + powed // (x ** (s_den - 1))) // s_den
                if y >= x:
                    break
                x = y
            root = x
    return max(1, (WEIGHT_SCALE * 1000) // max(1, root))


def zipf_weights(n, s=1.15):
    """Integer Zipf-like weights, exact on any platform.

    Returns the cumulative integer weights and their total, which is what
    weighted_choice() consumes. No float pow, no float normalisation — both were
    architecture-dependent.
    """
    s_num, s_den = int(round(s * 20)), 20
    g = math.gcd(s_num, s_den)
    s_num, s_den = s_num // g, s_den // g
    w = [_int_pow_ratio(k, s_num, s_den) for k in range(1, n + 1)]
    cum = np.cumsum(np.array(w, dtype=np.int64))
    return cum, int(cum[-1])


def weighted_choice(pool, size, cum, total):
    """Draw from `pool` with integer weights. rng.integers and integer searchsorted are
    both exact, so the selection is identical on every platform."""
    draws = rng.integers(0, total, size)
    idx = np.searchsorted(cum, draws, side="right")
    return np.asarray(pool, dtype=object)[np.minimum(idx, len(cum) - 1)]


def int_weights(probs):
    """Literal probabilities -> exact integer cumulative weights."""
    w = [max(1, int(round(x * WEIGHT_SCALE))) for x in probs]
    cum = np.cumsum(np.array(w, dtype=np.int64))
    return cum, int(cum[-1])


def pick(choices, n, p=None):
    if p is None:
        return rng.choice(np.asarray(choices, dtype=object), size=n, p=None)
    cum, total = int_weights(p)          # exact path; never rng.choice(p=float array)
    return weighted_choice(choices, n, cum, total)


def days(base, offsets):
    """base: date; offsets: int array of day deltas -> datetime64[D] array."""
    b = np.datetime64(base, "D")
    return b + offsets.astype("timedelta64[D]")


def rand_days(base, lo, hi, n):
    return days(base, rng.integers(lo, hi, n))


def as_ts(date_arr, hour=10):
    """datetime64[D] -> datetime64[s] with a fixed-ish hour; preserves NaT."""
    out = date_arr.astype("datetime64[s]") + np.timedelta64(hour * 3600, "s")
    return out


def new_con():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = duckdb.connect(DB_PATH)
    # single-threaded + preserve insertion order so the physical file is stable
    con.execute("SET threads TO 1")
    con.execute("SET preserve_insertion_order TO true")
    with open(SCHEMA_SQL) as f:
        con.execute(f.read())
    return con


def insert(con, table, coldict):
    cols = TABLE_COLS[table]
    have = set(coldict)
    need = set(cols)
    missing = need - have
    extra = have - need
    if missing:
        raise SystemExit(f"{table}: missing columns {sorted(missing)}")
    if extra:
        raise SystemExit(f"{table}: unexpected columns {sorted(extra)}")
    n = len(coldict[cols[0]])
    df = pd.DataFrame({c: coldict[c] for c in cols})
    if len(df) != n:
        raise SystemExit(f"{table}: ragged columns")
    con.register("tmp_df", df)
    con.execute(f"INSERT INTO {table} SELECT * FROM tmp_df")
    con.unregister("tmp_df")
    return n


def col_const(val, n):
    return np.array([val] * n, dtype=object)


# ============================================================================ #
def main():
    global GEN_DATE, LOAD_TS, SEED, rng
    import argparse
    ap = argparse.ArgumentParser(description="Build warehouse/wine.duckdb from nothing.")
    ap.add_argument("--as-of", default=None, metavar="YYYY-MM-DD",
                    help="generation anchor date (default: today). Every date derives from this.")
    ap.add_argument("--seed", type=int, default=SEED, metavar="N",
                    help=f"seed of the one random generator (default: {SEED}, the seed the "
                         "recorded fingerprints were built with)")
    args = ap.parse_args()
    if args.seed != SEED:
        SEED = args.seed
        rng = np.random.default_rng(SEED)
    GEN_DATE = date.fromisoformat(args.as_of) if args.as_of else date.today()
    LOAD_TS = np.datetime64(datetime(GEN_DATE.year, GEN_DATE.month, GEN_DATE.day, 3, 0, 0))

    t0 = time.time()
    con = new_con()
    counts = {}

    def emit(table, d):
        counts[table] = insert(con, table, d)

    def emit_ordered(table, d, order_key):
        # For self-referential tables: DuckDB checks FKs against committed rows, so a
        # parent referenced inside the same batch fails. Insert in ascending order_key
        # (parents get a lower key than their children) in separate batches, so every
        # referenced row is already committed when its child is inserted.
        cols = TABLE_COLS[table]
        order_key = np.asarray(order_key)
        n = len(order_key)
        for c in cols:
            d[c] = np.asarray(d[c], dtype=object) if not isinstance(d[c], np.ndarray) else d[c]
        for k in sorted(np.unique(order_key).tolist()):
            idx = np.where(order_key == k)[0]
            sub = {c: d[c][idx] for c in cols}
            insert(con, table, sub)
        counts[table] = n

    # ---------------------------------------------------------------- #
    # calendar_date
    # ---------------------------------------------------------------- #
    end_anchor = GEN_DATE + timedelta(days=330)  # ~11 months ahead
    end = date(end_anchor.year, end_anchor.month, 1)
    # last day of that month
    nxt = date(end.year + (end.month // 12), (end.month % 12) + 1, 1)
    end = nxt - timedelta(days=1)
    start = date(end.year - 4, end.month, 1) + timedelta(days=1)
    start = date(start.year, start.month, 1)
    ndays = (end - start).days + 1
    cal_dates = [start + timedelta(days=i) for i in range(ndays)]

    # home-market public holidays (month, day), fixed each year
    ph = {(1, 1), (5, 1), (8, 15), (11, 1), (12, 25), (12, 26)}
    ex_ph = {(1, 6), (4, 25), (6, 2), (12, 8)}  # export market, different days
    # company non-working weekdays that are still trading days: summer + winter shutdown
    def is_company_closure(d):
        # summer shutdown: second full week of August (weekdays); winter: Dec 27-31 weekdays
        if d.month == 8 and 1 <= d.day <= 24:
            return True
        if d.month == 12 and 21 <= d.day <= 31:
            return True
        return False

    dow = np.array([d.weekday() for d in cal_dates])  # Mon=0..Sun=6
    is_ph = np.array([(d.month, d.day) in ph for d in cal_dates])
    is_exph = np.array([(d.month, d.day) in ex_ph for d in cal_dates])
    is_closure = np.array([is_company_closure(d) for d in cal_dates])
    is_trading = (dow <= 5) & (~is_ph)  # Mon-Sat, not a public holiday
    is_working = (dow <= 4) & (~is_ph) & (~is_closure)  # Mon-Fri, not ph, not shutdown

    def q_of(m):
        return (m - 1) // 3 + 1

    emit("calendar_date", {
        "calendar_date_id": np.array([d.year * 10000 + d.month * 100 + d.day for d in cal_dates], dtype="int32"),
        "calendar_date": np.array(cal_dates, dtype="datetime64[D]"),
        "is_working_day": is_working,
        "is_trading_day": is_trading,
        "day_of_week_name": np.array([d.strftime("%A") for d in cal_dates], dtype=object),
        "week_number": np.array([d.isocalendar()[1] for d in cal_dates], dtype="int32"),
        "week_start_date": np.array([d - timedelta(days=d.weekday()) for d in cal_dates], dtype="datetime64[D]"),
        "month_number": np.array([d.month for d in cal_dates], dtype="int32"),
        "month_name": np.array([d.strftime("%B") for d in cal_dates], dtype=object),
        "month_start_date": np.array([date(d.year, d.month, 1) for d in cal_dates], dtype="datetime64[D]"),
        "month_end_date": np.array([ (date(d.year + (d.month // 12), (d.month % 12) + 1, 1) - timedelta(days=1)) for d in cal_dates], dtype="datetime64[D]"),
        "quarter_number": np.array([q_of(d.month) for d in cal_dates], dtype="int32"),
        "quarter_start_date": np.array([date(d.year, (q_of(d.month) - 1) * 3 + 1, 1) for d in cal_dates], dtype="datetime64[D]"),
        "quarter_end_date": np.array([ (date(d.year + (((q_of(d.month) * 3) ) // 12), ((q_of(d.month) * 3) % 12) + 1, 1) - timedelta(days=1)) for d in cal_dates], dtype="datetime64[D]"),
        "semester_number": np.array([1 if d.month <= 6 else 2 for d in cal_dates], dtype="int32"),
        "semester_start_date": np.array([date(d.year, 1 if d.month <= 6 else 7, 1) for d in cal_dates], dtype="datetime64[D]"),
        "semester_end_date": np.array([date(d.year, 6, 30) if d.month <= 6 else date(d.year, 12, 31) for d in cal_dates], dtype="datetime64[D]"),
        "year_number": np.array([d.year for d in cal_dates], dtype="int32"),
        "is_public_holiday_home_market": is_ph,
        "is_public_holiday_export_market": is_exph,
    })

    # quarter list (past..current) for plans
    def quarter_code(d):
        return f"{d.year}-Q{q_of(d.month)}"
    cur_q_code = quarter_code(GEN_DATE)
    # build ordered unique quarter codes from ~2.5y ago to current
    qseen, qlist = set(), []
    for d in cal_dates:
        if d > GEN_DATE:
            break
        qc = quarter_code(d)
        if qc not in qseen and d >= GEN_DATE - timedelta(days=900):
            qseen.add(qc); qlist.append((qc, date(d.year, (q_of(d.month) - 1) * 3 + 1, 1)))
    quarters = qlist  # list of (code, start_date)
    recent_quarters = quarters[-8:]

    # ---------------------------------------------------------------- #
    # sales_region  (country -> macro -> province -> city_zone)
    # ---------------------------------------------------------------- #
    n_macro, n_prov, n_zone = 4, 15, 40
    reg_ids = ids("REG", 1 + n_macro + n_prov + n_zone)
    country_id = reg_ids[0]
    macro_ids = reg_ids[1:1 + n_macro]
    prov_ids = reg_ids[1 + n_macro:1 + n_macro + n_prov]
    zone_ids = reg_ids[1 + n_macro + n_prov:]
    reg_all, reg_name, reg_code, reg_country, reg_parent, reg_type = [], [], [], [], [], []
    reg_all.append(country_id); reg_name.append("Home Market"); reg_code.append("HM"); reg_country.append("HOM"); reg_parent.append(None); reg_type.append("COUNTRY")
    for i, m in enumerate(macro_ids):
        reg_all.append(m); reg_name.append(f"Macro Region {i+1}"); reg_code.append(f"MR{i+1}"); reg_country.append("HOM"); reg_parent.append(country_id); reg_type.append("MACRO_REGION")
    prov_parent = rng.choice(macro_ids, n_prov)
    for i, p in enumerate(prov_ids):
        reg_all.append(p); reg_name.append(f"Province {i+1}"); reg_code.append(f"PR{i+1}"); reg_country.append("HOM"); reg_parent.append(prov_parent[i]); reg_type.append("PROVINCE")
    zone_parent = rng.choice(prov_ids, n_zone)
    for i, z in enumerate(zone_ids):
        reg_all.append(z); reg_name.append(f"City Zone {i+1}"); reg_code.append(f"CZ{i+1}"); reg_country.append("HOM"); reg_parent.append(zone_parent[i]); reg_type.append("CITY_ZONE")
    nreg = len(reg_all)
    region_depth = np.array([0] * 1 + [1] * n_macro + [2] * n_prov + [3] * n_zone)
    emit_ordered("sales_region", {
        "sales_region_id": np.array(reg_all, dtype=object),
        "region_name": np.array(reg_name, dtype=object),
        "region_code": np.array(reg_code, dtype=object),
        "country_code": np.array(reg_country, dtype=object),
        "parent_sales_region_id": np.array(reg_parent, dtype=object),
        "region_type": np.array(reg_type, dtype=object),
        "is_active": np.ones(nreg, dtype=bool),
        "record_created_at": np.full(nreg, LOAD_TS),
        "record_updated_at": np.full(nreg, LOAD_TS),
    }, region_depth)
    # provinces + zones are where accounts / territories live
    account_regions = np.concatenate([prov_ids, zone_ids])

    # ---------------------------------------------------------------- #
    # field_representative
    #   8 zero-activity ACR + 22 active ACR + 19 active AMB + 6 vacant = 55
    # ---------------------------------------------------------------- #
    N_ZERO_ACR, N_ACR, N_AMB, N_VAC = 8, 22, 19, 12
    n_rep = N_ZERO_ACR + N_ACR + N_AMB + N_VAC
    rep_ids = ids("FR", n_rep)
    # index layout
    idx_acr_active = np.arange(0, N_ACR)
    idx_acr_zero = np.arange(N_ACR, N_ACR + N_ZERO_ACR)
    idx_amb = np.arange(N_ACR + N_ZERO_ACR, N_ACR + N_ZERO_ACR + N_AMB)
    idx_vac = np.arange(N_ACR + N_ZERO_ACR + N_AMB, n_rep)
    rep_team = np.array(["ACR"] * (N_ACR + N_ZERO_ACR) + ["AMB"] * N_AMB + ["OPEN"] * N_VAC, dtype=object)
    rep_code = []
    for i in range(n_rep):
        if i in idx_vac:
            rep_code.append(f"POS-{rep_team[i]}-{i:03d}_OPEN")
        else:
            rep_code.append(f"REP-{rep_team[i]}-{i:03d}")
    rep_is_vacant = np.array([i in set(idx_vac.tolist()) for i in range(n_rep)])
    # managers: a few senior reps manage others
    managers = rep_ids[idx_acr_active[:3]].tolist() + rep_ids[idx_amb[:2]].tolist()
    line_mgr = np.array([None] * n_rep, dtype=object)
    for i in range(n_rep):
        if not rep_is_vacant[i] and rep_ids[i] not in managers:
            line_mgr[i] = rng.choice(managers)
    emp_start = rand_days(GEN_DATE, -2500, -200, n_rep)
    emp_start = np.where(rep_is_vacant, np.datetime64("NaT","s"), emp_start)
    emp_end = np.full(n_rep, np.datetime64("NaT","s"))
    mgr_set = set(managers)
    rep_order_key = np.array([0 if rep_ids[i] in mgr_set else 1 for i in range(n_rep)])
    emit_ordered("field_representative", {
        "field_representative_id": rep_ids,
        "representative_code": np.array(rep_code, dtype=object),
        "full_name": np.array([f"Rep {i+1}" if not rep_is_vacant[i] else "OPEN POSITION" for i in range(n_rep)], dtype=object),
        "given_name": np.array([f"Given{i+1}" if not rep_is_vacant[i] else None for i in range(n_rep)], dtype=object),
        "family_name": np.array([f"Family{i+1}" if not rep_is_vacant[i] else None for i in range(n_rep)], dtype=object),
        "work_email": np.array([f"rep{i+1}@example.test" if not rep_is_vacant[i] else None for i in range(n_rep)], dtype=object),
        "mobile_phone": np.array([f"+00-000-{i:05d}" if not rep_is_vacant[i] else None for i in range(n_rep)], dtype=object),
        "employment_start_date": emp_start,
        "employment_end_date": emp_end,
        "line_manager_representative_id": line_mgr,
        "record_created_at": np.full(n_rep, LOAD_TS),
        "record_updated_at": np.full(n_rep, LOAD_TS),
    }, rep_order_key)
    acr_active_ids = rep_ids[idx_acr_active]
    acr_zero_ids = rep_ids[idx_acr_zero]
    amb_ids = rep_ids[idx_amb]

    # ---------------------------------------------------------------- #
    # sales_organization  (current structure + a superseded prior one)
    #   node_level 1..6 present; >=20 rows with valid_to != sentinel
    # ---------------------------------------------------------------- #
    org_rows = []
    def org_node(oid, name, level, l1, l2, l3, l4, l5, l6, mgr, vfrom, vto):
        org_rows.append(dict(sales_organization_id=oid, organization_node_name=name, node_level=level,
                             level_1_id=l1[0], level_1_name=l1[1], level_2_id=l2[0], level_2_name=l2[1],
                             level_3_id=l3[0], level_3_name=l3[1], level_4_id=l4[0], level_4_name=l4[1],
                             level_5_id=l5[0], level_5_name=l5[1], level_6_id=l6[0], level_6_name=l6[1],
                             manager_representative_id=mgr, valid_from_date=vfrom, valid_to_date=vto))
    group_node = ("ORG000000000001", "Group")
    country_node = ("ORG000000000002", "Home Market")
    # build 2 "current" chains (ACR deep, AMB shallow) + prior superseded chain
    oid_counter = [10]
    def next_oid():
        oid_counter[0] += 1
        return f"ORG{oid_counter[0]:012d}"
    cur_from = np.datetime64(date(GEN_DATE.year - 1, 1, 1))
    old_from = np.datetime64(date(GEN_DATE.year - 3, 1, 1))
    old_to = np.datetime64(date(GEN_DATE.year - 1, 1, 1))
    org_acr_level3 = []  # (id,name)
    org_amb_level3 = []
    def build_chain(team, n_leaf, vfrom, vto, level3_bucket):
        # ACR: leaf(1)->area(2)->district(3)->region(4)->country(5)->group(6)
        # AMB: leaf(1)->area(2)->region(3)->country(4)->group(5) (no district; shallower)
        country5 = country_node if team == "ACR" else None
        for _ in range(n_leaf):
            region_name = f"{team} Region {next_oid()[-3:]}"
            region = (next_oid(), region_name)
            if team == "ACR":
                district = (next_oid(), f"{team} District {region[0][-3:]}")
                area = (next_oid(), f"{team} Area {region[0][-3:]}")
                leaf = (next_oid(), f"{team} Patch {region[0][-3:]}")
                l3 = district
                l4 = region
                l5 = country_node
                l6 = group_node
                mgr = rng.choice(rep_ids[idx_acr_active[:3]])
                # nodes at levels 1..4 (region as level4). record leaf + district + region
                org_node(leaf[0], leaf[1], 1, leaf, area, district, region, country_node, group_node, mgr, vfrom, vto)
                org_node(area[0], area[1], 2, area, area, district, region, country_node, group_node, mgr, vfrom, vto)
                org_node(district[0], district[1], 3, district, district, district, region, country_node, group_node, mgr, vfrom, vto)
                org_node(region[0], region[1], 4, region, area, district, region, country_node, group_node, mgr, vfrom, vto)
                level3_bucket.append(district)
            else:
                area = (next_oid(), f"{team} Area {region[0][-3:]}")
                leaf = (next_oid(), f"{team} Patch {region[0][-3:]}")
                # AMB: level3 = region
                mgr = rng.choice(rep_ids[idx_amb[:2]])
                org_node(leaf[0], leaf[1], 1, leaf, area, region, (None, None), (None, None), group_node, mgr, vfrom, vto)
                org_node(area[0], area[1], 2, area, area, region, (None, None), (None, None), group_node, mgr, vfrom, vto)
                org_node(region[0], region[1], 3, region, region, region, (None, None), (None, None), group_node, mgr, vfrom, vto)
                level3_bucket.append(region)
    build_chain("ACR", 4, cur_from, SENTINEL, org_acr_level3)  # leaf/area/district/region nodes
    build_chain("AMB", 4, cur_from, SENTINEL, org_amb_level3)
    # top-of-tree nodes so node_level spans 1..6 (trap 23)
    top_mgr = rng.choice(rep_ids[idx_acr_active[:3]])
    org_node(country_node[0], country_node[1], 5, country_node, country_node, country_node, country_node, country_node, group_node, top_mgr, cur_from, SENTINEL)
    org_node(group_node[0], group_node[1], 6, group_node, group_node, group_node, group_node, group_node, group_node, top_mgr, cur_from, SENTINEL)
    # prior superseded structure (valid_to = old_to): >=20 rows
    build_chain("ACR", 5, old_from, old_to, [])  # 15 nodes, closed
    build_chain("AMB", 4, old_from, old_to, [])  # 12 nodes, closed
    org_df = pd.DataFrame(org_rows)
    emit("sales_organization", {c: org_df[c].to_numpy() if org_df[c].dtype != object else org_df[c].to_numpy() for c in TABLE_COLS["sales_organization"]})
    org_current_ids = [r["sales_organization_id"] for r in org_rows if r["valid_to_date"] is SENTINEL or r["valid_to_date"] == SENTINEL]

    # ---------------------------------------------------------------- #
    # territory   (ACR deeper than AMB; level 3 for both; both teams present)
    # ---------------------------------------------------------------- #
    n_acr_terr, n_amb_terr = 22, 18
    terr_ids = ids("TER", n_acr_terr + n_amb_terr)
    acr_terr_ids = terr_ids[:n_acr_terr]
    amb_terr_ids = terr_ids[n_acr_terr:]
    # hierarchy_level: ACR spans 3..6 (max 6, at least one level 3); AMB spans 3..4 (max 4)
    acr_levels = np.array([3, 4, 5, 6] * 6)[:n_acr_terr]
    amb_levels = np.array([3, 4] * 9)[:n_amb_terr]
    terr_code = np.array([f"ACR-{i:03d}-PATCH" for i in range(n_acr_terr)] + [f"AMB-{i:03d}-ZONE" for i in range(n_amb_terr)], dtype=object)
    terr_level = np.concatenate([acr_levels, amb_levels])
    terr_prefix = np.array(["ACR"] * n_acr_terr + ["AMB"] * n_amb_terr, dtype=object)
    terr_org = np.concatenate([
        rng.choice([o[0] for o in org_acr_level3], n_acr_terr),
        rng.choice([o[0] for o in org_amb_level3], n_amb_terr)])
    terr_region = rng.choice(account_regions, n_acr_terr + n_amb_terr)
    terr_parent = np.array([None] * (n_acr_terr + n_amb_terr), dtype=object)
    # simple parent within team (leaf -> a higher-level territory of same team)
    for i in range(n_acr_terr):
        if terr_level[i] < 6:
            higher = np.where((terr_prefix == "ACR") & (terr_level > terr_level[i]))[0]
            if len(higher):
                terr_parent[i] = terr_ids[rng.choice(higher)]
    opened = rand_days(GEN_DATE, -2500, -400, n_acr_terr + n_amb_terr)
    closed = np.full(n_acr_terr + n_amb_terr, np.datetime64("NaT","s"))
    is_active = np.ones(n_acr_terr + n_amb_terr, dtype=bool)
    # a couple retired
    for j in rng.choice(np.arange(n_acr_terr + n_amb_terr), 3, replace=False):
        is_active[j] = False
        closed[j] = rand_days(GEN_DATE, -300, -60, 1)[0]
    emit_ordered("territory", {
        "territory_id": terr_ids,
        "territory_code": terr_code,
        "territory_name": np.array([f"{terr_prefix[i]} Territory {i}" for i in range(len(terr_ids))], dtype=object),
        "sales_organization_id": terr_org,
        "sales_region_id": terr_region,
        "parent_territory_id": terr_parent,
        "hierarchy_level": terr_level.astype("int32"),
        "is_active": is_active,
        "opened_date": opened,
        "closed_date": closed,
        "record_created_at": np.full(len(terr_ids), LOAD_TS),
        "record_updated_at": np.full(len(terr_ids), LOAD_TS),
    }, -terr_level)

    # map each active rep -> a primary territory of their team
    rep_primary_terr = {}
    for i in idx_acr_active:
        rep_primary_terr[rep_ids[i]] = acr_terr_ids[i % n_acr_terr]
    for k, i in enumerate(idx_acr_zero):
        rep_primary_terr[rep_ids[i]] = acr_terr_ids[k % n_acr_terr]
    for k, i in enumerate(idx_amb):
        rep_primary_terr[rep_ids[i]] = amb_terr_ids[k % n_amb_terr]

    # ---------------------------------------------------------------- #
    # party_group
    # ---------------------------------------------------------------- #
    n_pg = 90
    pg_ids = ids("PG", n_pg)
    pg_type = pick(["CHAIN", "BUYING_GROUP", "HOTEL_GROUP"], n_pg, p=[0.4, 0.35, 0.25])
    emit("party_group", {
        "party_group_id": pg_ids,
        "party_group_name": np.array([f"Group {i+1}" for i in range(n_pg)], dtype=object),
        "group_type": pg_type,
        "head_office_country_code": col_const("HOM", n_pg),
        "negotiated_terms_reference": np.array([f"NT-{i+1:04d}" for i in range(n_pg)], dtype=object),
        "member_outlet_count": rng.integers(2, 40, n_pg).astype("int32"),
        "record_created_at": np.full(n_pg, LOAD_TS),
        "record_updated_at": np.full(n_pg, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # trade_party
    # ---------------------------------------------------------------- #
    N_VENUE, N_OUTLET, N_WHOLE, N_INDIV = 700, 500, 80, 520
    n_tp = N_VENUE + N_OUTLET + N_WHOLE + N_INDIV
    tp_ids = ids("TP", n_tp)
    i_venue = np.arange(0, N_VENUE)
    i_outlet = np.arange(N_VENUE, N_VENUE + N_OUTLET)
    i_whole = np.arange(N_VENUE + N_OUTLET, N_VENUE + N_OUTLET + N_WHOLE)
    i_indiv = np.arange(N_VENUE + N_OUTLET + N_WHOLE, n_tp)
    ptype = np.array(["ON_TRADE_VENUE"] * N_VENUE + ["OFF_TRADE_OUTLET"] * N_OUTLET +
                     ["WHOLESALER"] * N_WHOLE + ["INDIVIDUAL"] * N_INDIV, dtype=object)
    venue_cat = np.array([None] * n_tp, dtype=object)
    venue_cat[i_venue] = pick(["RESTAURANT", "HOTEL", "BAR", "WINE_BAR", "CLUB"], N_VENUE)
    retail_fmt = np.array([None] * n_tp, dtype=object)
    retail_fmt[i_outlet] = pick(["SUPERMARKET", "SPECIALIST_SHOP", "ONLINE", "CONVENIENCE"], N_OUTLET)
    job_title = np.array([None] * n_tp, dtype=object)
    indiv_role = np.array([None] * n_tp, dtype=object)
    job_title[i_indiv] = pick(["Head Sommelier", "Beverage Director", "Head Bartender", "Wine Buyer", "Owner"], N_INDIV)
    indiv_role[i_indiv] = pick(["SOMMELIER", "BEVERAGE_DIRECTOR", "HEAD_BARTENDER", "WINE_BUYER", "OWNER"], N_INDIV)

    # group membership: some venues/outlets belong to a group
    party_group_id = np.array([None] * n_tp, dtype=object)
    vo = np.concatenate([i_venue, i_outlet])
    in_group = rng.random(len(vo)) < 0.35
    party_group_id[vo[in_group]] = rng.choice(pg_ids, in_group.sum())

    # places_orders: individuals mostly false; venues/outlets mostly true EXCEPT group members
    # ordered centrally -> >=120 venue/outlet with places_orders=false (>=10% too)
    places_orders = np.zeros(n_tp, dtype=bool)
    places_orders[vo] = True
    places_orders[i_whole] = True
    # central-order group members: turn off ordering for many grouped venues/outlets
    grouped = vo[in_group]
    central = grouped[rng.random(len(grouped)) < 0.75]  # ordered by head office
    places_orders[central] = False
    # a few extra non-group non-buyers
    extra_off = rng.choice(vo, 40, replace=False)
    places_orders[extra_off] = False
    # a few individuals who do place orders
    places_orders[rng.choice(i_indiv, 30, replace=False)] = True

    influences = np.zeros(n_tp, dtype=bool)
    influences[i_indiv] = rng.random(N_INDIV) < 0.85
    influences[i_venue] = rng.random(N_VENUE) < 0.3

    status = np.array(["ACTIVE"] * n_tp, dtype=object)
    st_draw = rng.random(n_tp)
    status = np.where(st_draw < 0.10, "DORMANT", status)
    status = np.where(st_draw >= 0.96, "CLOSED", status)
    status = np.where((st_draw >= 0.90) & (st_draw < 0.96), "PROSPECT", status)

    tp_region = np.array([None] * n_tp, dtype=object)
    tp_region[:] = rng.choice(account_regions, n_tp)

    price_tier = np.array([None] * n_tp, dtype=object)
    price_tier[vo] = pick(["ENTRY", "MID", "PREMIUM", "LUXURY"], len(vo))
    price_tier[i_whole] = pick(["ENTRY", "MID", "PREMIUM"], N_WHOLE)

    is_key = rng.random(n_tp) < 0.06
    is_alloc = rng.random(n_tp) < 0.25
    is_alloc[i_indiv] = False
    is_export = rng.random(n_tp) < 0.12

    parent_tp = np.array([None] * n_tp, dtype=object)  # a few multi-site
    seat = np.array([None] * n_tp, dtype=object)
    seat[i_venue] = rng.integers(20, 300, N_VENUE)

    emit("trade_party", {
        "trade_party_id": tp_ids,
        "party_type": ptype,
        "party_name": np.array([f"Party {i+1}" for i in range(n_tp)], dtype=object),
        "legal_name": np.array([f"Party {i+1} Ltd" for i in range(n_tp)], dtype=object),
        "parent_trade_party_id": parent_tp,
        "party_group_id": party_group_id,
        "status": status,
        "venue_category": venue_cat,
        "retail_format": retail_fmt,
        "job_title": job_title,
        "individual_role": indiv_role,
        "influences_selection": influences,
        "places_orders": places_orders,
        "price_tier": price_tier,
        "service_style": np.array([pick(["FINE_DINING","TRATTORIA","COCKTAIL_BAR","HOTEL_RESTAURANT","CASUAL"],1)[0] if i in set(i_venue.tolist()) else None for i in range(n_tp)], dtype=object),
        "service_style_secondary": np.array([None]*n_tp, dtype=object),
        "service_style_display": np.array([None]*n_tp, dtype=object),
        "assortment_focus": np.array([None]*n_tp, dtype=object),
        "assortment_focus_secondary": np.array([None]*n_tp, dtype=object),
        "wine_list_size_band": np.array([pick(["UNDER_30","30_TO_100","100_TO_300","OVER_300"],1)[0] if i in set(i_venue.tolist()) else None for i in range(n_tp)], dtype=object),
        "has_by_the_glass_program": np.where(np.isin(np.arange(n_tp), i_venue), rng.random(n_tp) < 0.6, False),
        "seat_count": seat,
        "annual_covers_band": np.array([None]*n_tp, dtype=object),
        "sales_region_id": tp_region,
        "postal_code": np.array([f"{rng.integers(10000,99999)}" for _ in range(n_tp)], dtype=object),
        "city": np.array([f"City {rng.integers(1,60)}" for _ in range(n_tp)], dtype=object),
        "country_code": col_const("HOM", n_tp),
        "street_address": np.array([f"{rng.integers(1,200)} Trade St" for _ in range(n_tp)], dtype=object),
        "delivery_address": np.array([None]*n_tp, dtype=object),
        "phone": np.array([None]*n_tp, dtype=object),
        "email": np.array([f"party{i+1}@example.test" for i in range(n_tp)], dtype=object),
        "website": np.array([None]*n_tp, dtype=object),
        "licence_number": np.array([f"LIC-{i+1:06d}" for i in range(n_tp)], dtype=object),
        "licence_expiry_date": rand_days(GEN_DATE, -200, 900, n_tp),
        "vat_number": np.array([f"VAT{i+1:08d}" for i in range(n_tp)], dtype=object),
        "external_reference_order_system": np.array([f"OS{i+1:07d}" for i in range(n_tp)], dtype=object),
        "external_reference_finance": np.array([f"FN{i+1:07d}" for i in range(n_tp)], dtype=object),
        "is_key_account": is_key,
        "is_allocation_eligible": is_alloc,
        "is_export_customer": is_export,
        "first_order_date": np.full(n_tp, np.datetime64("NaT","s")),
        "last_order_date": np.full(n_tp, np.datetime64("NaT","s")),
        "relationship_start_date": rand_days(GEN_DATE, -2500, -100, n_tp),
        "record_created_at": np.full(n_tp, LOAD_TS),
        "record_updated_at": np.full(n_tp, LOAD_TS),
        "warehouse_loaded_at": np.full(n_tp, LOAD_TS),
    })

    buyer_ids = tp_ids[places_orders]                       # parties that place orders
    account_ids = tp_ids[np.concatenate([i_venue, i_outlet, i_whole])]  # visitable accounts
    individual_ids = tp_ids[i_indiv]
    outlet_ids = tp_ids[np.concatenate([i_venue, i_outlet])]
    alloc_ids = tp_ids[is_alloc]

    # ---------------------------------------------------------------- #
    # party_affiliation  (>=2 live contacts per outlet, one primary)
    # ---------------------------------------------------------------- #
    pa_rows = []
    for oid in outlet_ids:
        k = int(rng.integers(2, 5))
        contacts = rng.choice(individual_ids, k, replace=False)
        prim = rng.integers(0, k)
        for j, cid in enumerate(contacts):
            pa_rows.append((cid, oid, j == prim))
        if len(pa_rows) >= 2600:
            break
    pa_ids = ids("PA", len(pa_rows))
    pa_ind = np.array([r[0] for r in pa_rows], dtype=object)
    pa_out = np.array([r[1] for r in pa_rows], dtype=object)
    pa_prim = np.array([r[2] for r in pa_rows], dtype=bool)
    npa = len(pa_rows)
    emit("party_affiliation", {
        "party_affiliation_id": pa_ids,
        "individual_trade_party_id": pa_ind,
        "outlet_trade_party_id": pa_out,
        "affiliation_role": pick(["SOMMELIER","BEVERAGE_DIRECTOR","BUYER","OWNER","CONSULTANT"], npa),
        "is_primary_contact": pa_prim,
        "is_decision_maker": rng.random(npa) < 0.4,
        "has_ordering_authority": rng.random(npa) < 0.3,
        "influence_weight": np.round(rng.random(npa), 2),
        "relationship_start_date": rand_days(GEN_DATE, -2000, -60, npa),
        "relationship_end_date": np.full(npa, np.datetime64("NaT","s")),  # all live
        "is_contactable_by_email": rng.random(npa) < 0.7,
        "is_contactable_by_phone": rng.random(npa) < 0.6,
        "introduced_by_representative_id": rng.choice(np.concatenate([acr_active_ids, amb_ids]), npa),
        "affiliation_source": pick(["FIELD_VISIT","EVENT","TRADE_PRESS","IMPORT","SELF_REPORTED"], npa),
        "record_created_at": np.full(npa, LOAD_TS),
        "record_updated_at": np.full(npa, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # party_contact_permission
    #   superseded versions (>=300 not-latest); >=100 latest withdrawn/denied;
    #   many parties with no row at all
    # ---------------------------------------------------------------- #
    pcp_rows = []
    perm_parties = rng.choice(tp_ids, 1100, replace=False)
    for pid in perm_parties:
        for ch in ["EMAIL", "PHONE"]:
            if rng.random() < 0.6:
                nver = int(rng.integers(1, 4))
                for v in range(nver):
                    latest = (v == nver - 1)
                    if latest:
                        state = pick(["GRANTED", "WITHDRAWN", "DENIED"], 1, p=[0.72, 0.18, 0.10])[0]
                    else:
                        state = rng.choice(["GRANTED", "PENDING"])
                    pcp_rows.append((pid, ch, state, latest))
    pcp_n = len(pcp_rows)
    pcp_ids = ids("PCP", pcp_n)
    cap_dt = rand_days(GEN_DATE, -1500, -30, pcp_n)
    emit("party_contact_permission", {
        "party_contact_permission_id": pcp_ids,
        "trade_party_id": np.array([r[0] for r in pcp_rows], dtype=object),
        "contact_channel": np.array([r[1] for r in pcp_rows], dtype=object),
        "permission_type": pick(["MARKETING","ALLOCATION_OFFER","EVENT_INVITE"], pcp_n),
        "permission_state": np.array([r[2] for r in pcp_rows], dtype=object),
        "captured_date": cap_dt,
        "signed_date": cap_dt,
        "confirmed_date": np.where(rng.random(pcp_n) < 0.7, cap_dt, np.datetime64("NaT","s")),
        "expiry_date": np.where(rng.random(pcp_n) < 0.5, rand_days(GEN_DATE, 30, 800, pcp_n), np.datetime64("NaT","s")),
        "last_notified_date": cap_dt,
        "capture_method": pick(["FIELD","WEB_FORM","EMAIL_REPLY","PHONE"], pcp_n),
        "captured_by_representative_id": np.where(rng.random(pcp_n) < 0.8, rng.choice(np.concatenate([acr_active_ids, amb_ids]), pcp_n), None),
        "is_latest_for_channel": np.array([r[3] for r in pcp_rows], dtype=bool),
        "is_latest_this_year": np.array([r[3] for r in pcp_rows], dtype=bool),
        "withdrawal_reason": np.array([("customer request" if r[2] in ("WITHDRAWN","DENIED") else None) for r in pcp_rows], dtype=object),
        "warehouse_loaded_at": np.full(pcp_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # territory_assignment_current  (dual assignments for >=8 reps)
    # ---------------------------------------------------------------- #
    tac_rows = []  # (rep, terr, type, rank, is_current)
    filled = np.concatenate([idx_acr_active, idx_acr_zero, idx_amb])
    dual_reps = acr_active_ids[:13]  # top ACR reps get 2 concurrent assignments
    for i in filled:
        rid = rep_ids[i]
        tac_rows.append((rid, rep_primary_terr[rid], "PRIMARY", 1, True))
    for k, rid in enumerate(dual_reps):
        # a different ACR territory as COVER
        other = acr_terr_ids[(k + 5) % n_acr_terr]
        if other == rep_primary_terr[rid]:
            other = acr_terr_ids[(k + 6) % n_acr_terr]
        tac_rows.append((rid, other, "COVER", 2, True))
    tac_n = len(tac_rows)
    emit("territory_assignment_current", {
        "territory_assignment_current_id": ids("TAC", tac_n),
        "field_representative_id": np.array([r[0] for r in tac_rows], dtype=object),
        "territory_id": np.array([r[1] for r in tac_rows], dtype=object),
        "assignment_type": np.array([r[2] for r in tac_rows], dtype=object),
        "assignment_start_date": rand_days(GEN_DATE, -700, -30, tac_n),
        "assignment_end_date": np.full(tac_n, np.datetime64("NaT","s")),
        "position_code": np.array([f"POS-{('ACR' if r[1] in set(acr_terr_ids.tolist()) else 'AMB')}-{k:03d}" for k, r in enumerate(tac_rows)], dtype=object),
        "assignment_rank": np.array([r[3] for r in tac_rows], dtype="int32"),
        "is_current": np.array([r[4] for r in tac_rows], dtype=bool),
        "record_created_at": np.full(tac_n, LOAD_TS),
        "record_updated_at": np.full(tac_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # territory_assignment_history
    #   contiguous versions per rep; changed reps switch territory mid-window;
    #   >=25% non-current; >=25% system window != valid window
    # ---------------------------------------------------------------- #
    changed_reps = acr_active_ids[:6]   # territory changed ~ change_date
    change_date = GEN_DATE - timedelta(days=150)
    tah_rows = []
    for i in filled:
        rid = rep_ids[i]
        cur_terr = rep_primary_terr[rid]
        start = (GEN_DATE - timedelta(days=int(rng.integers(700, 1400))))
        # number of versions
        nv = int(rng.integers(2, 12))
        # boundaries
        bnds = sorted(rng.integers(30, (GEN_DATE - start).days - 10, nv - 1).tolist()) if nv > 1 else []
        bnds = [start + timedelta(days=int(b)) for b in bnds]
        edges = [start] + bnds + [date(9999, 12, 31)]
        is_changed = rid in set(changed_reps.tolist())
        # pick an old territory different from current for changed reps (all ACR)
        old_terr = acr_terr_ids[(list(acr_terr_ids).index(cur_terr) + 3) % n_acr_terr] if is_changed else None
        for v in range(len(edges) - 1):
            vfrom = edges[v]
            vto = edges[v + 1]
            latest = (v == len(edges) - 2)
            if is_changed and vfrom < change_date:
                terr = old_terr
                # ensure this interval covers change region; clip vto to change_date on last old
                if vto > change_date and not latest:
                    vto = change_date
            else:
                terr = cur_terr
            tah_rows.append(dict(
                rep=rid, terr=terr, latest=latest,
                vfrom=np.datetime64(vfrom),
                vto=(SENTINEL if vto == date(9999,12,31) else np.datetime64(vto))))
        # force a clean changed split: make the FIRST interval old_terr with wide coverage
        if is_changed:
            # rewrite: first interval start..change_date old_terr, then change_date..9999 cur
            # remove rows for this rep just added, replace with 2 clean ones + churn
            tah_rows = [r for r in tah_rows if r["rep"] != rid]
            tah_rows.append(dict(rep=rid, terr=old_terr, latest=False,
                                 vfrom=np.datetime64(start), vto=np.datetime64(change_date)))
            tah_rows.append(dict(rep=rid, terr=cur_terr, latest=True,
                                 vfrom=np.datetime64(change_date), vto=SENTINEL))
            # add churn superseded rows (same cur terr) to keep volume up
            for _ in range(int(rng.integers(3, 8))):
                s2 = start + timedelta(days=int(rng.integers(1, (change_date - start).days - 1)))
                tah_rows.append(dict(rep=rid, terr=old_terr, latest=False,
                                     vfrom=np.datetime64(s2), vto=np.datetime64(s2 + timedelta(days=20))))
    tah_n = len(tah_rows)
    tah_ids = ids("TAH", tah_n)
    tah_vfrom = np.array([r["vfrom"] for r in tah_rows])
    # system window disagrees with valid window for most rows
    sys_start = as_ts(tah_vfrom, 2) + (rng.integers(1, 20, tah_n) * np.timedelta64(1, "D")).astype("timedelta64[s]")
    tah_rep_latest = {}
    for i, r in enumerate(tah_rows):
        if r["latest"]:
            tah_rep_latest[r["rep"]] = tah_ids[i]
    tah_superseded = np.array([None if r["latest"] else tah_rep_latest[r["rep"]] for r in tah_rows], dtype=object)
    tah_order_key = np.array([0 if r["latest"] else 1 for r in tah_rows])
    emit_ordered("territory_assignment_history", {
        "territory_assignment_history_id": tah_ids,
        "field_representative_id": np.array([r["rep"] for r in tah_rows], dtype=object),
        "territory_id": np.array([r["terr"] for r in tah_rows], dtype=object),
        "position_code": np.array([f"POS-ACR-{k:03d}" for k in range(tah_n)], dtype=object),
        "assignment_type": pick(["PRIMARY","COVER","SHARED"], tah_n, p=[0.7,0.2,0.1]),
        "valid_from_date": tah_vfrom,
        "valid_to_date": np.array([r["vto"] for r in tah_rows]),
        "effective_start_date": tah_vfrom - (rng.integers(0, 10, tah_n) * np.timedelta64(1,"D")).astype("timedelta64[D]"),
        "effective_end_date": np.array([r["vto"] for r in tah_rows]),
        "system_start_at": sys_start,
        "system_end_at": np.full(tah_n, LOAD_TS),
        "is_current_version": np.array([r["latest"] for r in tah_rows], dtype=bool),
        "change_reason": pick(["NEW_HIRE","RESTRUCTURE","LEAVER","COVER_START","COVER_END"], tah_n),
        "superseded_by_id": tah_superseded,
        "record_created_at": np.full(tah_n, LOAD_TS),
        "warehouse_loaded_at": np.full(tah_n, LOAD_TS),
    }, tah_order_key)

    # ---------------------------------------------------------------- #
    # account_territory_history + account_territory_daily
    #   >=150 accounts: daily (new) != history current (old, lagging)
    # ---------------------------------------------------------------- #
    terr_all = terr_ids
    ath_rows = []
    moved = set(rng.choice(account_ids, 220, replace=False).tolist())
    acct_current_terr = {}
    acct_daily_terr = {}
    for aid in account_ids:
        home = rng.choice(terr_all)
        nver = int(rng.integers(3, 7))
        start = GEN_DATE - timedelta(days=int(rng.integers(700, 1600)))
        bnds = sorted(rng.integers(20, (GEN_DATE - start).days - 10, nver - 1).tolist())
        edges = [start] + [start + timedelta(days=int(b)) for b in bnds] + [date(9999,12,31)]
        for v in range(len(edges) - 1):
            latest = (v == len(edges) - 2)
            terr = home
            ath_rows.append(dict(acct=aid, terr=terr, latest=latest,
                                 vfrom=np.datetime64(edges[v]),
                                 vto=(SENTINEL if edges[v+1]==date(9999,12,31) else np.datetime64(edges[v+1]))))
        acct_current_terr[aid] = home
        if aid in moved:
            # daily shows a NEW territory that history has not caught up to
            newt = terr_all[(list(terr_all).index(home) + 7) % len(terr_all)]
            acct_daily_terr[aid] = newt
        else:
            acct_daily_terr[aid] = home
    ath_n = len(ath_rows)
    ath_ids = ids("ATH", ath_n)
    ath_acct_latest = {}
    for i, r in enumerate(ath_rows):
        if r["latest"]:
            ath_acct_latest[r["acct"]] = ath_ids[i]
    ath_superseded = np.array([None if r["latest"] else ath_acct_latest[r["acct"]] for r in ath_rows], dtype=object)
    ath_order_key = np.array([0 if r["latest"] else 1 for r in ath_rows])
    emit_ordered("account_territory_history", {
        "account_territory_history_id": ath_ids,
        "trade_party_id": np.array([r["acct"] for r in ath_rows], dtype=object),
        "territory_id": np.array([r["terr"] for r in ath_rows], dtype=object),
        "valid_from_date": np.array([r["vfrom"] for r in ath_rows]),
        "valid_to_date": np.array([r["vto"] for r in ath_rows]),
        "is_current_version": np.array([r["latest"] for r in ath_rows], dtype=bool),
        "was_in_coverage_population": rng.random(ath_n) < 0.6,
        "assignment_source": pick(["TERRITORY_RULE","MANUAL_OVERRIDE","ACCOUNT_MOVE","IMPORT"], ath_n),
        "change_reason": pick(["REDRAW","ACCOUNT_OPENED","ACCOUNT_CLOSED","MANUAL"], ath_n),
        "superseded_by_id": ath_superseded,
        "record_created_at": np.full(ath_n, LOAD_TS),
        "warehouse_loaded_at": np.full(ath_n, LOAD_TS),
    }, ath_order_key)

    atd_n = len(account_ids)
    snap_day = np.datetime64(GEN_DATE - timedelta(days=1))
    emit("account_territory_daily", {
        "account_territory_daily_id": ids("ATD", atd_n),
        "trade_party_id": np.array(list(account_ids), dtype=object),
        "territory_id": np.array([acct_daily_terr[a] for a in account_ids], dtype=object),
        "snapshot_date": np.full(atd_n, snap_day),
        "is_in_coverage_population": rng.random(atd_n) < 0.6,
        "assignment_type": pick(["PRIMARY","COVER","SHARED"], atd_n, p=[0.8,0.12,0.08]),
        "is_preferred_account": rng.random(atd_n) < 0.2,
        "source_system": pick(["FIELD_APP","ORDER_SYSTEM"], atd_n),
        "extracted_at": np.full(atd_n, LOAD_TS - np.timedelta64(1, "D")),
        "warehouse_loaded_at": np.full(atd_n, LOAD_TS),
        "record_checksum": np.array([f"{rng.integers(0,2**31):08x}" for _ in range(atd_n)], dtype=object),
    })

    # ---------------------------------------------------------------- #
    # producer -> portfolio -> label -> vintage -> product_sku -> phf
    # ---------------------------------------------------------------- #
    n_prod = 120
    prod_ids = ids("PRD", n_prod)
    emit("producer", {
        "producer_id": prod_ids,
        "producer_name": np.array([f"Producer {i+1}" for i in range(n_prod)], dtype=object),
        "producer_type": pick(["ESTATE","COOPERATIVE","NEGOCIANT","DISTILLERY","BRAND_OWNER"], n_prod),
        "country_of_origin": pick(["FRA","ITA","ESP","HOM","GBR"], n_prod),
        "region_of_origin": np.array([f"Origin {rng.integers(1,40)}" for _ in range(n_prod)], dtype=object),
        "founded_year": rng.integers(1850, 2015, n_prod).astype("int32"),
        "is_organic_certified": rng.random(n_prod) < 0.3,
        "is_biodynamic_certified": rng.random(n_prod) < 0.12,
        "supplier_agreement_start_date": rand_days(GEN_DATE, -3000, -300, n_prod),
        "supplier_agreement_end_date": np.where(rng.random(n_prod) < 0.3, rand_days(GEN_DATE, 100, 1500, n_prod), np.datetime64("NaT","s")),
        "has_exclusive_import_rights": rng.random(n_prod) < 0.4,
        "record_created_at": np.full(n_prod, LOAD_TS),
        "record_updated_at": np.full(n_prod, LOAD_TS),
    })

    n_pf = 300
    pf_ids = ids("PF", n_pf)
    pf_prod = rng.choice(prod_ids, n_pf)
    pf_category = pick(["STILL_WINE","SPARKLING_WINE","FORTIFIED_WINE","SPIRIT","VERMOUTH"], n_pf)
    emit("portfolio", {
        "portfolio_id": pf_ids,
        "producer_id": pf_prod,
        "portfolio_name": np.array([f"Portfolio {i+1}" for i in range(n_pf)], dtype=object),
        "portfolio_tier": pick(["ENTRY","CLASSIC","PRESTIGE","ICON"], n_pf),
        "beverage_category": pf_category,
        "is_exclusive_to_us": rng.random(n_pf) < 0.35,
        "launched_date": rand_days(GEN_DATE, -3000, -100, n_pf),
        "discontinued_date": np.where(rng.random(n_pf) < 0.1, rand_days(GEN_DATE, -300, 200, n_pf), np.datetime64("NaT","s")),
        "record_updated_at": np.full(n_pf, LOAD_TS),
    })

    n_label = 900
    lb_ids = ids("LB", n_label)
    lb_pf = rng.choice(pf_ids, n_label)
    # Vintage dating follows beverage_category, as warehouse/schema.md states: "Non-vintage
    # sparkling wines, most of the spirits and all of the vermouths are released without
    # a year." These are the NON-vintage rates per category.
    NON_VINTAGE_RATE = {
        "VERMOUTH": 1.00,        # all of the vermouths
        "SPIRIT": 0.85,          # most of the spirits
        "SPARKLING_WINE": 0.60,
        "FORTIFIED_WINE": 0.50,
        "STILL_WINE": 0.05,
    }
    pf_cat_map = dict(zip(pf_ids, pf_category))
    label_category = np.array([pf_cat_map[p] for p in lb_pf], dtype=object)
    nv_draw = rng.random(n_label)
    nv_cut = np.array([NON_VINTAGE_RATE[c] for c in label_category])
    is_vintage_dated = nv_draw >= nv_cut          # below the cut => non-vintage
    n_nv = int((~is_vintage_dated).sum())
    colour = pick(["RED","WHITE","ROSE","AMBER","NOT_APPLICABLE"], n_label, p=[0.4,0.3,0.1,0.05,0.15])
    # label names, with >=12 strict-prefix pairs
    base_names = [f"Cuvee {i+1}" for i in range(n_label)]
    for k in range(14):
        base_names[k] = f"Chateau Reserve {k}"
        base_names[n_label - 1 - k] = f"Chateau Reserve {k} Grand Cru"
    emit("label", {
        "label_id": lb_ids,
        "portfolio_id": lb_pf,
        "label_name": np.array(base_names, dtype=object),
        "is_vintage_dated": is_vintage_dated,
        "appellation": np.array([f"Appellation {rng.integers(1,60)}" for _ in range(n_label)], dtype=object),
        "sub_appellation": np.array([None]*n_label, dtype=object),
        "colour": colour,
        "style_descriptor": pick(["CRISP_DRY","FULL_OAKED","PEATED","AROMATIC","LIGHT_FRESH"], n_label),
        "grape_or_base_composition": np.array([f"Grape {rng.integers(1,30)}" for _ in range(n_label)], dtype=object),
        "alcohol_by_volume_percent": np.round(rng.uniform(5, 45, n_label), 1),
        "is_allocation_controlled": rng.random(n_label) < 0.15,
        "typical_case_size": rng.choice([6, 12], n_label).astype("int32"),
        "first_release_date": rand_days(GEN_DATE, -3000, -100, n_label),
        "discontinued_date": np.where(rng.random(n_label) < 0.08, rand_days(GEN_DATE, -400, 100, n_label), np.datetime64("NaT","s")),
        "record_created_at": np.full(n_label, LOAD_TS),
        "record_updated_at": np.full(n_label, LOAD_TS),
    })
    label_is_nv = ~is_vintage_dated
    label_nv_map = dict(zip(lb_ids, label_is_nv))

    # vintage
    vt_rows = []  # (label_id, year_or_None, is_nv)
    for i, lid in enumerate(lb_ids):
        if is_vintage_dated[i]:
            nyears = int(rng.integers(2, 6))
            yrs = rng.choice(np.arange(2015, 2025), nyears, replace=False)
            for y in yrs:
                vt_rows.append((lid, int(y), False))
        else:
            vt_rows.append((lid, None, True))
    vt_n = len(vt_rows)
    vt_ids = ids("VN", vt_n)
    vt_label = np.array([r[0] for r in vt_rows], dtype=object)
    vt_year = np.array([r[1] for r in vt_rows], dtype=object)
    vt_isnv = np.array([r[2] for r in vt_rows], dtype=bool)
    emit("vintage", {
        "vintage_id": vt_ids,
        "label_id": vt_label,
        "vintage_year": vt_year,
        "is_non_vintage": vt_isnv,
        "release_date": rand_days(GEN_DATE, -2000, 0, vt_n),
        "drink_from_year": np.array([ (r[1] if r[1] else 2020) for r in vt_rows], dtype="int32"),
        "drink_until_year": np.array([ (r[1]+8 if r[1] else 2030) for r in vt_rows], dtype="int32"),
        "critic_score": np.where(rng.random(vt_n) < 0.6, rng.integers(80, 100, vt_n), None),
        "bottles_produced": rng.integers(1000, 200000, vt_n).astype("int64"),
        "record_updated_at": np.full(vt_n, LOAD_TS),
    })

    # product_sku
    sku_rows = []  # (vintage_id, label_id, is_nv)
    for j, vid in enumerate(vt_ids):
        nf = int(rng.integers(1, 4))
        for _ in range(nf):
            sku_rows.append((vid, vt_label[j], bool(vt_isnv[j])))
    sku_n = len(sku_rows)
    sku_ids = ids("SKU", sku_n)
    sku_vintage = np.array([r[0] for r in sku_rows], dtype=object)
    sku_label = np.array([r[1] for r in sku_rows], dtype=object)
    sku_isnv = np.array([r[2] for r in sku_rows], dtype=bool)
    bottle_size = pick([750, 1500, 375], sku_n, p=[0.8, 0.12, 0.08]).astype("int32")
    bpc = rng.choice([6, 12], sku_n).astype("int32")
    list_bottle = np.round(rng.uniform(6, 120, sku_n), 2)
    _sku_cols = {
        "product_sku_id": sku_ids,
        "vintage_id": sku_vintage,
        "sku_code": np.array([f"SKU{i:07d}" for i in range(sku_n)], dtype=object),
        "sku_description": np.array([f"SKU desc {i}" for i in range(sku_n)], dtype=object),
        "bottle_size_millilitres": bottle_size,
        "bottles_per_case": bpc,
        "package_type": pick(["CASE_CARDBOARD","CASE_WOOD","SINGLE_BOTTLE","GIFT_BOX","MAGNUM_CRATE"], sku_n, p=[0.55,0.1,0.15,0.1,0.1]),
        "list_price_per_bottle_amount": list_bottle,
        "list_price_per_case_amount": np.round(list_bottle * bpc * rng.uniform(0.9, 1.0, sku_n), 2),
        "currency_code": col_const("EUR", sku_n),
        "duty_band": pick(["BAND_A","BAND_B","BAND_C"], sku_n),
        "is_active": rng.random(sku_n) < 0.9,
        "is_allocation_controlled": rng.random(sku_n) < 0.12,
        "minimum_order_quantity": rng.choice([6, 12, 24], sku_n).astype("int32"),
        "barcode": np.array([f"{rng.integers(10**11,10**12)}" for _ in range(sku_n)], dtype=object),
        "warehouse_location_code": np.array([f"W{rng.integers(1,50):02d}-{rng.integers(1,99):02d}" for _ in range(sku_n)], dtype=object),
        "launched_date": rand_days(GEN_DATE, -1800, -30, sku_n),
        "delisted_date": np.where(rng.random(sku_n) < 0.9, rand_days(GEN_DATE, -300, 100, sku_n), np.datetime64("NaT","s")),
        "record_created_at": np.full(sku_n, LOAD_TS),
        "record_updated_at": np.full(sku_n, LOAD_TS),
    }
    # schema.md:524 — "Null while active". A delisting date exists only where the SKU is no
    # longer orderable, the same way account_product_performance ties delisted_date to
    # listing_status == 'DELISTED' below. The two columns were previously independent draws,
    # which left 337 SKUs flagged active while carrying a delisting date and 276 inactive ones
    # carrying none.
    #
    # The mask is applied after the dict is built, and the draws above are untouched, because
    # the RNG stream is shared: adding, removing or reordering a draw here would shift every
    # table emitted after product_sku. The 0.9 above is the share of delisted SKUs whose
    # delisting date is known — the remainder are inactive with no recorded date, which the
    # corpus does not forbid.
    _sku_cols["delisted_date"] = np.where(_sku_cols["is_active"],
                                          np.datetime64("NaT", "s"),
                                          _sku_cols["delisted_date"])
    emit("product_sku", _sku_cols)
    sku_label_map = dict(zip(sku_ids, sku_label))
    sku_price_map = dict(zip(sku_ids, list_bottle))
    # portfolio/producer maps for depletion
    label_pf_map = dict(zip(lb_ids, lb_pf))
    pf_prod_map = dict(zip(pf_ids, pf_prod))

    # product_hierarchy_flat  (one per sku + ~100 reparented versions)
    phf_sku = list(sku_ids) + list(rng.choice(sku_ids, 100, replace=False))
    phf_n = len(phf_sku)
    l2_type = np.array(["NON_VINTAGE_PLACEHOLDER" if sku_isnv[list(sku_ids).index(s)] else "VINTAGE" for s in sku_ids] +
                       ["VINTAGE"] * 100, dtype=object)
    def lbl_of(s): return sku_label_map[s]
    emit("product_hierarchy_flat", {
        "product_hierarchy_flat_id": ids("PHF", phf_n),
        "product_sku_id": np.array(phf_sku, dtype=object),
        "level_1_id": np.array(phf_sku, dtype=object),
        "level_1_name": np.array([f"SKU {s}" for s in phf_sku], dtype=object),
        "level_1_type": col_const("SKU", phf_n),
        "level_2_id": np.array(phf_sku, dtype=object),
        "level_2_name": np.array([f"Level2 {s}" for s in phf_sku], dtype=object),
        "level_2_type": l2_type,
        "level_3_id": np.array([lbl_of(s) for s in phf_sku], dtype=object),
        "level_3_name": np.array([f"Label {lbl_of(s)}" for s in phf_sku], dtype=object),
        "level_3_type": col_const("LABEL", phf_n),
        "level_4_id": np.array([label_pf_map[lbl_of(s)] for s in phf_sku], dtype=object),
        "level_4_name": np.array([f"Portfolio {label_pf_map[lbl_of(s)]}" for s in phf_sku], dtype=object),
        "level_4_type": col_const("PORTFOLIO", phf_n),
        "level_5_id": np.array([pf_prod_map[label_pf_map[lbl_of(s)]] for s in phf_sku], dtype=object),
        "level_5_name": np.array([f"Producer {pf_prod_map[label_pf_map[lbl_of(s)]]}" for s in phf_sku], dtype=object),
        "level_5_type": col_const("PRODUCER", phf_n),
        "hierarchy_valid_from_date": rand_days(GEN_DATE, -1000, -30, phf_n),
        "hierarchy_valid_to_date": np.full(phf_n, SENTINEL),
        "warehouse_loaded_at": np.full(phf_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # visit_activity  (skewed by rep; both teams >=5000; late submissions)
    # ---------------------------------------------------------------- #
    N_VIS = 45000
    acr_visit_ids = acr_active_ids
    amb_visit_ids = amb_ids
    # allocate: ACR 33000, AMB 12000
    def alloc_visits(rep_id_list, total, boost_first=None):
        m = len(rep_id_list)
        cum, tot = zipf_weights(m, s=1.2)
        per = np.diff(np.concatenate([[0], cum]))          # integer weights
        if boost_first:
            per = per.copy(); per[:boost_first] = per[:boost_first] * 22 // 10
        cum = np.cumsum(per); tot = int(cum[-1])
        # allocate by exact integer draws rather than rng.multinomial (which uses
        # binomial internally -> log/exp -> architecture dependent)
        draws = rng.integers(0, tot, total)
        cnt = np.bincount(np.searchsorted(cum, draws, side="right"), minlength=m)
        out = []
        for rid, c in zip(rep_id_list, cnt):
            out += [rid] * int(c)
        return out
    vis_rep = alloc_visits(list(acr_visit_ids), 33000, boost_first=6) + alloc_visits(list(amb_visit_ids), 12000)
    rng.shuffle(vis_rep)
    vis_rep = np.array(vis_rep[:N_VIS], dtype=object)
    N_VIS = len(vis_rep)
    # account skew (Pareto): most visits to few accounts, but leave >=15% unvisited this quarter
    acc_arr = np.array(list(account_ids), dtype=object)
    acc_cum, acc_tot = zipf_weights(len(acc_arr), s=1.05)
    vis_acct = weighted_choice(acc_arr, N_VIS, acc_cum, acc_tot)
    # visit dates: changed reps get uniform spread (so many are pre-change); others recent-weighted
    span_days = (GEN_DATE - (GEN_DATE - timedelta(days=1000))).days
    changed_set = set(changed_reps.tolist())
    base_off = np.empty(N_VIS, dtype=np.int64)
    for k in range(N_VIS):
        if vis_rep[k] in changed_set:
            base_off[k] = -int(rng.integers(5, 1000))    # uniform over ~3y
        else:
            # recent-weighted: triangular toward now
            base_off[k] = -int(rng.triangular(0, 0, 900))
    vis_date = days(GEN_DATE, base_off)
    # ensure current-quarter coverage < 85% of accounts (D5): naturally holds via skew
    status_v = pick(["COMPLETED","PLANNED","IN_PROGRESS","CANCELLED"], N_VIS, p=[0.86,0.06,0.03,0.05])
    vtype = pick(["SALES_CALL","TASTING","STAFF_TRAINING","DELIVERY_CHECK","RELATIONSHIP_CALL"], N_VIS, p=[0.5,0.2,0.12,0.1,0.08])
    # submitted_at: >=3000 cross a month boundary
    lag = pick([0,1,2,3,20,25,35], N_VIS, p=[0.4,0.2,0.15,0.1,0.06,0.05,0.04]).astype("int64")
    submitted = as_ts(vis_date, 18) + (lag * np.timedelta64(1,"D")).astype("timedelta64[s]")
    recorded = as_ts(vis_date, 19)
    vis_ids = ids("VIS", N_VIS)
    vis_channel = pick(["IN_PERSON","VIDEO_CALL","PHONE","TRADE_FAIR"], N_VIS, p=[0.7,0.12,0.13,0.05])
    vis_new_listings = rng.integers(0, 4, N_VIS).astype("int32")
    emit("visit_activity", {
        "visit_activity_id": vis_ids,
        "trade_party_id": vis_acct,
        "field_representative_id": vis_rep,
        "parent_visit_activity_id": np.array([None]*N_VIS, dtype=object),
        "is_parent_visit": np.zeros(N_VIS, dtype="int32"),
        "visit_type": vtype,
        "status": status_v,
        "channel": vis_channel,
        "visit_date": vis_date,
        "planned_date": vis_date - (rng.integers(0,5,N_VIS)*np.timedelta64(1,"D")).astype("timedelta64[D]"),
        "recorded_at": recorded,
        "submitted_at": submitted,
        "last_modified_at": submitted,
        "warehouse_loaded_at": np.full(N_VIS, LOAD_TS),
        "duration_minutes": rng.integers(15, 180, N_VIS).astype("int32"),
        "visit_objective": np.array([None]*N_VIS, dtype=object),
        "visit_outcome": np.array([None]*N_VIS, dtype=object),
        "visit_notes": np.array([None]*N_VIS, dtype=object),
        "next_step_notes": np.array([None]*N_VIS, dtype=object),
        "was_manager_present": rng.random(N_VIS) < 0.15,
        "is_coaching_visit": rng.random(N_VIS) < 0.08,
        "bottles_opened_count": rng.integers(0, 8, N_VIS).astype("int32"),
        "bottles_left_with_account": rng.integers(0, 4, N_VIS).astype("int32"),
        "tasting_event_id": np.array([None]*N_VIS, dtype=object),
        "sales_order_id": np.array([None]*N_VIS, dtype=object),
        "planner_prompt_reference": np.array([None]*N_VIS, dtype=object),
        "location_city": np.array([f"City {rng.integers(1,60)}" for _ in range(N_VIS)], dtype=object),
        "location_postal_code": np.array([f"{rng.integers(10000,99999)}" for _ in range(N_VIS)], dtype=object),
        "attendee_count": rng.integers(1, 20, N_VIS).astype("int32"),
        "new_listings_secured_count": vis_new_listings,
        "delivery_address_line_1": np.array([None]*N_VIS, dtype=object),
        "delivery_address_line_2": np.array([None]*N_VIS, dtype=object),
        "delivery_city": np.array([None]*N_VIS, dtype=object),
        "delivery_postal_code": np.array([None]*N_VIS, dtype=object),
        "recipient_licence_reference": np.array([None]*N_VIS, dtype=object),
        "recipient_licence_expiry_date": np.full(N_VIS, np.datetime64("NaT","s")),
        "recipient_licence_status": pick(["VALID","EXPIRED","NOT_CHECKED"], N_VIS, p=[0.7,0.05,0.25]),
        "expense_amount": np.where(rng.random(N_VIS) < 0.2, np.round(rng.uniform(10, 300, N_VIS),2), None),
        "expense_currency_code": col_const("EUR", N_VIS),
        "expense_status": pick(["NOT_CLAIMED","SUBMITTED_FOR_APPROVAL","APPROVED","REJECTED"], N_VIS, p=[0.6,0.15,0.2,0.05]),
        "device_used": pick(["TABLET","PHONE","LAPTOP","WEB"], N_VIS),
        "signature_captured_at": np.full(N_VIS, np.datetime64("NaT","s")),
        "signature_name": np.array([None]*N_VIS, dtype=object),
        "created_by_user": np.array([f"user{rng.integers(1,60)}" for _ in range(N_VIS)], dtype=object),
        "last_modified_by_user": np.array([f"user{rng.integers(1,60)}" for _ in range(N_VIS)], dtype=object),
    })

    # ---------------------------------------------------------------- #
    # visit_product_line  (fan-out: min1, max>=8, std>=1, mean>=2.3)
    # ---------------------------------------------------------------- #
    # visits that show wine: sales calls + tastings that are completed
    show = np.isin(vtype, ["SALES_CALL","TASTING","STAFF_TRAINING"]) & (status_v == "COMPLETED")
    show_idx = np.where(show)[0]
    # counts: mixture giving variety; tastings can be large
    base_counts = 1 + rng.poisson(1.6, len(show_idx))
    # push some to >=8
    big = rng.random(len(show_idx)) < 0.06
    base_counts[big] += rng.integers(6, 12, big.sum())
    base_counts = np.clip(base_counts, 1, 20)
    sku_arr = np.array(list(sku_ids), dtype=object)
    sku_cum, sku_tot = zipf_weights(len(sku_arr), s=1.0)
    vpl_visit = np.repeat(vis_ids[show_idx], base_counts)
    vpl_n = len(vpl_visit)
    emit("visit_product_line", {
        "visit_product_line_id": ids("VPL", vpl_n),
        "visit_activity_id": vpl_visit,
        "product_sku_id": weighted_choice(sku_arr, vpl_n, sku_cum, sku_tot),
        "presentation_order": np.ones(vpl_n, dtype="int32"),
        "was_poured": rng.random(vpl_n) < 0.6,
        "bottles_opened": rng.integers(0, 3, vpl_n).astype("int32"),
        "flight_code": pick(["WHITES_FIRST","NEW_RELEASES","REDS","MIXED"], vpl_n),
        "reaction_code": pick(["ENTHUSIASTIC","POSITIVE","NEUTRAL","DECLINED","ALREADY_LISTED"], vpl_n),
        "is_parent_visit_line": np.zeros(vpl_n, dtype="int32"),
        "warehouse_loaded_at": np.full(vpl_n, LOAD_TS),
        "record_created_at": np.full(vpl_n, LOAD_TS),
    })

    # visit_topic_line (~2 per visit for a subset)
    topic_idx = show_idx  # reuse
    tcounts = 1 + rng.poisson(1.0, len(topic_idx))
    vtl_visit = np.repeat(vis_ids[topic_idx], tcounts)
    vtl_n = len(vtl_visit)
    emit("visit_topic_line", {
        "visit_topic_line_id": ids("VTL", vtl_n),
        "visit_activity_id": vtl_visit,
        "topic_code": pick(["PRICING","NEW_LISTING","SERVICE","DELIVERY","PROMOTION"], vtl_n),
        "topic_detail": np.array([None]*vtl_n, dtype=object),
        "flight_code": pick(["AGENDA_A","AGENDA_B"], vtl_n),
        "discussion_minutes": np.where(rng.random(vtl_n) < 0.8, rng.integers(2, 40, vtl_n), None),
        "requires_follow_up": rng.random(vtl_n) < 0.3,
        "warehouse_loaded_at": np.full(vtl_n, LOAD_TS),
        "record_created_at": np.full(vtl_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # tasting_event  (reschedules; no-shows)
    # ---------------------------------------------------------------- #
    N_TE = 1200
    te_ids = ids("TE", N_TE)
    te_status = pick(["HELD","RECONCILED","CANCELLED","DRAFT","APPROVED"], N_TE, p=[0.5,0.3,0.08,0.06,0.06])
    planned_off = -rng.integers(-300, 900, N_TE)
    planned_start = days(GEN_DATE, -rng.integers(0, 900, N_TE))
    # actual: usually same month; >=150 shifted to a different month
    shift = rng.random(N_TE) < 0.18
    actual = planned_start + np.where(shift, rng.integers(20, 40, N_TE), rng.integers(0, 3, N_TE)).astype("timedelta64[D]")
    held = np.isin(te_status, ["HELD","RECONCILED"])
    invited = rng.integers(40, 200, N_TE)
    actual_att = np.round(invited * rng.uniform(0.45, 0.72, N_TE)).astype(int)
    registered = np.round(invited * rng.uniform(0.6, 0.85, N_TE)).astype(int)
    estimated = np.round(invited * rng.uniform(0.7, 0.9, N_TE)).astype(int)
    walk_in = rng.integers(0, 15, N_TE)
    est_cost = np.round(rng.uniform(500, 8000, N_TE), 2)
    emit("tasting_event", {
        "tasting_event_id": te_ids,
        "parent_tasting_event_id": np.array([None]*N_TE, dtype=object),
        "event_name": np.array([f"Event {i+1}" for i in range(N_TE)], dtype=object),
        "event_type": pick(["TRADE_TASTING","MASTERCLASS","WINEMAKER_DINNER","STAFF_TRAINING","PORTFOLIO_SHOWCASE"], N_TE),
        "status": te_status,
        "host_representative_id": rng.choice(amb_ids, N_TE),
        "venue_trade_party_id": np.where(rng.random(N_TE) < 0.7, rng.choice(np.array(list(outlet_ids),dtype=object), N_TE), None),
        "sales_region_id": rng.choice(account_regions, N_TE),
        "planned_start_at": as_ts(planned_start, 18),
        "planned_end_at": as_ts(planned_start, 22),
        "actual_start_date": np.where(np.isin(te_status,["HELD","RECONCILED","CANCELLED"]), actual, np.datetime64("NaT","s")),
        "actual_end_date": np.where(np.isin(te_status,["HELD","RECONCILED"]), actual, np.datetime64("NaT","s")),
        "invited_attendee_count": invited.astype("int32"),
        "registered_attendee_count": registered.astype("int32"),
        "estimated_attendee_count": estimated.astype("int32"),
        "actual_attendee_count": np.where(held, actual_att, None),
        "walk_in_attendee_count": walk_in.astype("int32"),
        "provision_requesting_count": rng.integers(0, 50, N_TE).astype("int32"),
        "estimated_cost_amount": est_cost,
        "committed_cost_amount": np.round(est_cost * rng.uniform(0.9,1.1,N_TE),2),
        "actual_cost_amount": np.where(te_status=="RECONCILED", np.round(est_cost*rng.uniform(0.8,1.3,N_TE),2), None),
        "cost_per_attendee_amount": np.round(est_cost/np.maximum(actual_att,1),2),
        "provision_cost_per_person_amount": np.round(rng.uniform(5,40,N_TE),2),
        "currency_code": col_const("EUR", N_TE),
        "warehouse_loaded_at": np.full(N_TE, LOAD_TS),
    })

    # event_attendee (~25/event)
    ea_counts = rng.integers(15, 35, N_TE)
    ea_event = np.repeat(te_ids, ea_counts)
    ea_n = len(ea_event)
    ea_kind = pick(["TRADE_GUEST","STAFF","WALK_IN"], ea_n, p=[0.7,0.15,0.15])
    emit("event_attendee", {
        "event_attendee_id": ids("EA", ea_n),
        "tasting_event_id": ea_event,
        "attendee_kind": ea_kind,
        "trade_party_id": np.where(ea_kind!="WALK_IN", rng.choice(np.array(list(account_ids),dtype=object), ea_n), None),
        "field_representative_id": np.where(ea_kind=="STAFF", rng.choice(amb_ids, ea_n), None),
        "walk_in_name": np.where(ea_kind=="WALK_IN", "Walk In Guest", None),
        "attendee_status": pick(["REGISTERED","CHECKED_IN","NO_SHOW"], ea_n, p=[0.3,0.55,0.15]),
        "registered_at": np.full(ea_n, LOAD_TS),
        "checked_in_at": np.full(ea_n, LOAD_TS),
        "job_title": np.array([None]*ea_n, dtype=object),
        "company_name": np.array([None]*ea_n, dtype=object),
        "email_address": np.array([None]*ea_n, dtype=object),
        "has_requested_provision": rng.random(ea_n) < 0.3,
        "feedback_score": np.where(rng.random(ea_n) < 0.5, rng.integers(1,6,ea_n), None),
        "warehouse_loaded_at": np.full(ea_n, LOAD_TS),
        "record_created_at": np.full(ea_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # outbound_message  (>=3000 dispatched in a different week than scheduled)
    # ---------------------------------------------------------------- #
    N_OM = 40000
    om_sched = as_ts(rand_days(GEN_DATE, -700, 20, N_OM), 8)
    # ~20% dispatched a week+ after scheduled -> crosses ISO week (trap 30)
    cross = rng.random(N_OM) < 0.22
    om_disp_lag = np.where(cross, rng.integers(7, 12, N_OM), rng.integers(0, 2, N_OM))
    om_disp = om_sched + (om_disp_lag * np.timedelta64(1, "D")).astype("timedelta64[s]")
    om_deliv = pick(["QUEUED", "DISPATCHED", "DELIVERED", "BOUNCED", "BLOCKED"], N_OM, p=[0.05, 0.1, 0.75, 0.06, 0.04])
    emit("outbound_message", {
        "outbound_message_id": ids("OM", N_OM),
        "trade_party_id": rng.choice(tp_ids, N_OM),
        "field_representative_id": rng.choice(np.concatenate([acr_active_ids, amb_ids]), N_OM),
        "message_type": pick(["ALLOCATION_OFFER", "NEW_RELEASE", "PRICE_LIST", "EVENT_INVITE", "NEWSLETTER"], N_OM),
        "subject_line": np.array([f"Message {i}" for i in range(N_OM)], dtype=object),
        "scheduled_send_at": om_sched,
        "dispatched_at": om_disp,
        "captured_at": om_disp + np.timedelta64(3600, "s"),
        "first_opened_at": np.where(rng.random(N_OM) < 0.6, om_disp + np.timedelta64(86400, "s"), np.datetime64("NaT", "s")),
        "last_opened_at": np.where(rng.random(N_OM) < 0.5, om_disp + np.timedelta64(200000, "s"), np.datetime64("NaT", "s")),
        "last_clicked_at": np.where(rng.random(N_OM) < 0.3, om_disp + np.timedelta64(300000, "s"), np.datetime64("NaT", "s")),
        "open_count": rng.integers(0, 8, N_OM).astype("int32"),
        "click_count": rng.integers(0, 4, N_OM).astype("int32"),
        "delivery_status": om_deliv,
        "has_valid_permission": rng.random(N_OM) < 0.75,
        "visit_activity_id": np.array([None] * N_OM, dtype=object),
        "tasting_event_id": np.where(rng.random(N_OM) < 0.2, rng.choice(te_ids, N_OM), None),
        "warehouse_loaded_at": np.full(N_OM, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # sales_order + order_line + invoice_line
    # ---------------------------------------------------------------- #
    N_ORD = 25000
    # active buyers: ~70% of buyers get recent orders; rest none in last 12m (D4)
    buyer_arr = np.array(list(buyer_ids), dtype=object)
    n_buyers = len(buyer_arr)
    active_buyer_mask = rng.random(n_buyers) < 0.68
    active_buyers = buyer_arr[active_buyer_mask]
    inactive_buyers = buyer_arr[~active_buyer_mask]
    # order buyer assignment: Pareto over active buyers
    ab_cum, ab_tot = zipf_weights(len(active_buyers), s=1.15)
    ord_buyer = weighted_choice(active_buyers, N_ORD, ab_cum, ab_tot)
    # order dates: mostly last 12 months, some older; ensure inactive buyers' (few) orders are old
    ord_off = -rng.integers(0, 360, N_ORD)  # within last ~12 months
    # sprinkle some older orders to a subset of active buyers
    older = rng.random(N_ORD) < 0.25
    ord_off = np.where(older, -rng.integers(360, 900, N_ORD), ord_off)
    ord_date = days(GEN_DATE, ord_off)
    ord_rep = rng.choice(acr_active_ids, N_ORD)
    ord_status = pick(["DELIVERED","DISPATCHED","CONFIRMED","PICKED","DRAFT","CANCELLED"], N_ORD, p=[0.55,0.15,0.12,0.08,0.05,0.05])
    ord_ids = ids("SO", N_ORD)
    # ship-to / billed: sometimes a different party (chain)
    ord_ship = ord_buyer.copy()
    ord_billed = ord_buyer.copy()
    chainmask = rng.random(N_ORD) < 0.2
    ord_ship[chainmask] = rng.choice(buyer_arr, chainmask.sum())
    ord_billed[chainmask] = rng.choice(buyer_arr, chainmask.sum())
    emit("sales_order", {
        "sales_order_id": ord_ids,
        "order_reference": np.array([f"ORD{i:07d}" for i in range(N_ORD)], dtype=object),
        "buying_trade_party_id": ord_buyer,
        "ship_to_trade_party_id": ord_ship,
        "billed_trade_party_id": ord_billed,
        "field_representative_id": ord_rep,
        "status": ord_status,
        "order_date": ord_date,
        "requested_delivery_date": ord_date + (rng.integers(2,15,N_ORD)*np.timedelta64(1,"D")).astype("timedelta64[D]"),
        "confirmed_date": ord_date + (rng.integers(0,3,N_ORD)*np.timedelta64(1,"D")).astype("timedelta64[D]"),
        "dispatched_date": ord_date + (rng.integers(3,10,N_ORD)*np.timedelta64(1,"D")).astype("timedelta64[D]"),
        "delivered_date": np.where(ord_status=="DELIVERED", ord_date + (rng.integers(5,14,N_ORD)*np.timedelta64(1,"D")).astype("timedelta64[D]"), np.datetime64("NaT","s")),
        "invoiced_date": ord_date + (rng.integers(4,12,N_ORD)*np.timedelta64(1,"D")).astype("timedelta64[D]"),
        "order_channel": pick(["FIELD","TELESALES","PORTAL","ELECTRONIC_FEED"], N_ORD, p=[0.4,0.2,0.25,0.15]),
        "currency_code": col_const("EUR", N_ORD),
        "payment_terms_code": pick(["NET_30","NET_60","NET_14"], N_ORD),
        "is_allocation_order": rng.random(N_ORD) < 0.06,
        "created_at": as_ts(ord_date, 9),
        "warehouse_loaded_at": np.full(N_ORD, LOAD_TS),
    })

    # order_line : ~2.6 per order, skewed order size (D8)
    line_counts = 1 + rng.poisson(1.6, N_ORD)
    # skew: some orders very large
    big_ord = rng.random(N_ORD) < 0.12
    line_counts[big_ord] += rng.integers(6, 16, big_ord.sum())
    whale = rng.random(N_ORD) < 0.02
    line_counts[whale] += rng.integers(18, 30, whale.sum())
    line_counts = np.clip(line_counts, 1, 48)
    ol_order = np.repeat(ord_ids, line_counts)
    ol_n = len(ol_order)
    # sku selection weighted by label popularity; give NV labels a floor for trap 9b
    lp_cum, _lp_tot = zipf_weights(n_label, s=1.1)
    label_pop = np.diff(np.concatenate([[0], lp_cum]))     # integer weights per label
    # map sku -> label index weight
    label_index = {lid: k for k, lid in enumerate(lb_ids)}
    sku_label_idx = np.array([label_index[sku_label_map[s]] for s in sku_ids])
    sku_weight = label_pop[sku_label_idx].astype(np.int64)
    # boost NV skus so non-vintage labels reach >=3000 invoice lines
    sku_weight = sku_weight * np.where(sku_isnv, 3, 1)
    # Trap 25 materiality: the "<name> Grand Cru" labels are strict-name-suffix twins of
    # "<name>", but sit at the tail of the popularity curve, so a LIKE '%<name>%' filter
    # absorbs a volume too small to see. Lift the first N_MATERIAL_PAIRS long-named labels
    # to ~35% of their short-named counterpart so the wrong answer is visibly wrong.
    N_MATERIAL_PAIRS = 4
    for k in range(N_MATERIAL_PAIRS):
        short_idx, long_idx = k, n_label - 1 - k
        s_mask = sku_label_idx == short_idx
        l_mask = sku_label_idx == long_idx
        if s_mask.sum() and l_mask.sum():
            target = 35 * int(sku_weight[s_mask].sum()) // 100      # integer 35%
            sku_weight[l_mask] = max(1, target // int(l_mask.sum()))
    skw_cum = np.cumsum(sku_weight); skw_tot = int(skw_cum[-1])
    ol_sku = weighted_choice(sku_arr, ol_n, skw_cum, skw_tot)
    # ordered bottles skewed
    ordered = pick([6,12,24,36,60,120], ol_n, p=[0.3,0.3,0.2,0.1,0.06,0.04]).astype("int64")
    big_line = rng.random(ol_n) < 0.08
    ordered[big_line] *= rng.integers(3, 12, big_line.sum())
    # short shipping: ~ a fraction dispatched < ordered
    short = rng.random(ol_n) < 0.36
    confirmed = ordered.copy()
    confirmed[short] = np.floor(ordered[short] * rng.uniform(0.40, 0.85, short.sum())).astype("int64")
    dispatched = confirmed.copy()
    short2 = short & (rng.random(ol_n) < 0.85)
    dispatched[short2] = np.floor(confirmed[short2] * rng.uniform(0.40, 0.90, short2.sum())).astype("int64")
    dispatched = np.maximum(dispatched, 1)
    unit_price = np.array([sku_price_map[s] for s in ol_sku])
    disc = np.round(unit_price * ordered * rng.uniform(0.0, 0.2, ol_n), 2)
    line_net = np.round(unit_price * ordered - disc, 2)
    ol_ids = ids("OL", ol_n)
    ol_is_alloc = rng.random(ol_n) < 0.05
    emit("order_line", {
        "order_line_id": ol_ids,
        "sales_order_id": ol_order,
        "product_sku_id": ol_sku,
        "line_number": np.ones(ol_n, dtype="int32"),
        "ordered_bottles": ordered.astype("int32"),
        "ordered_cases": np.round(ordered/12.0, 2),
        "confirmed_bottles": confirmed.astype("int32"),
        "dispatched_bottles": dispatched.astype("int32"),
        "unit_price_amount": np.round(unit_price,2),
        "line_discount_amount": disc,
        "line_net_amount": line_net,
        "currency_code": col_const("EUR", ol_n),
        "allocation_line_id": np.array([None]*ol_n, dtype=object),  # set later for alloc lines
        "warehouse_loaded_at": np.full(ol_n, LOAD_TS),
    })

    # invoice_line : from dispatched lines (>0), + splits + credit notes -> ~90000
    disp_mask = dispatched > 0
    base_idx = np.where(disp_mask)[0]
    # to reach 90k, take all dispatched lines, then add extra rows by resampling
    target_inv = 90000
    n_base = len(base_idx)
    extra = target_inv - n_base
    if extra > 0:
        extra_idx = rng.choice(base_idx, extra, replace=True)
        inv_src = np.concatenate([base_idx, extra_idx])
    else:
        inv_src = base_idx[:target_inv]
    inv_n = len(inv_src)
    # map source order-line attributes
    src_sku = ol_sku[inv_src]
    src_order = ol_order[inv_src]
    src_disp = dispatched[inv_src].astype("int64")
    src_unit = unit_price[inv_src]
    # order -> buyer/region maps
    order_buyer_map = dict(zip(ord_ids, ord_buyer))
    order_ship_map = dict(zip(ord_ids, ord_ship))
    order_billed_map = dict(zip(ord_ids, ord_billed))
    order_date_map = dict(zip(ord_ids, ord_date))
    tp_region_map = dict(zip(tp_ids, tp_region))
    sold_to = np.array([order_buyer_map[o] for o in src_order], dtype=object)
    ship_to = np.array([order_ship_map[o] for o in src_order], dtype=object)
    billed = np.array([order_billed_map[o] for o in src_order], dtype=object)
    inv_region = np.array([tp_region_map[b] for b in sold_to], dtype=object)
    inv_date = np.array([order_date_map[o] for o in src_order]) + (rng.integers(4,12,inv_n)*np.timedelta64(1,"D")).astype("timedelta64[D]")
    invoiced_bottles = src_disp.copy()
    gross = np.round(src_unit * invoiced_bottles, 2)
    line_disc = np.round(gross * rng.uniform(0.15, 0.25, inv_n), 2)
    promo_disc = np.round(gross * rng.uniform(0.0, 0.07, inv_n), 2)
    net = np.round(gross - line_disc - promo_disc, 2)
    cogs = np.round(net * rng.uniform(0.55, 0.68, inv_n), 2)
    margin = np.round(net - cogs, 2)
    is_credit = rng.random(inv_n) < 0.05
    doc_type = np.where(is_credit, "CREDIT_NOTE", "INVOICE")
    sign = np.where(is_credit, -1.0, 1.0)
    inv_ids = ids("IL", inv_n)
    inv_yr = np.array([int(str(d)[:4]) for d in inv_date.astype("datetime64[Y]").astype(str)])
    emit("invoice_line", {
        "invoice_line_id": inv_ids,
        "invoice_reference": np.array([f"INV{i//3:07d}" for i in range(inv_n)], dtype=object),
        "invoice_line_number": np.ones(inv_n, dtype="int32"),
        "sales_order_id": src_order,
        "order_line_id": ol_ids[inv_src],
        "product_sku_id": src_sku,
        "sold_to_trade_party_id": sold_to,
        "ship_to_trade_party_id": ship_to,
        "billed_trade_party_id": billed,
        "sales_region_id": inv_region,
        "invoice_date": inv_date,
        "document_date": inv_date,
        "posting_date": inv_date,
        "due_date": inv_date + np.timedelta64(30,"D"),
        "paid_date": np.where(rng.random(inv_n) < 0.7, inv_date + (rng.integers(20,60,inv_n)*np.timedelta64(1,"D")).astype("timedelta64[D]"), np.datetime64("NaT","s")),
        "fiscal_year": inv_yr.astype("int32"),
        "fiscal_period": np.array([int(str(d)[5:7]) for d in inv_date.astype("datetime64[M]").astype(str)], dtype="int32"),
        "fiscal_year_period": np.array([f"{str(d)[:4]}-{int(str(d)[5:7]):03d}" for d in inv_date.astype("datetime64[M]").astype(str)], dtype=object),
        "fiscal_calendar_variant": col_const("V1", inv_n),
        "calendar_year": inv_yr.astype("int32"),
        "calendar_week": np.array([pd.Timestamp(d).week for d in inv_date], dtype="int32"),
        "invoiced_bottles": (invoiced_bottles*sign).astype("int32"),
        "invoiced_cases": np.round(invoiced_bottles*sign/12.0,2),
        "invoiced_litres": np.round(invoiced_bottles*sign*0.75,3),
        "gross_sales_amount": np.round(gross*sign,2),
        "line_discount_amount": np.round(line_disc*sign,2),
        "promotional_discount_amount": np.round(promo_disc*sign,2),
        "net_sales_amount": np.round(net*sign,2),
        "direct_channel_sales_amount": np.round(net*sign*rng.uniform(0.3,0.7,inv_n),2),
        "excise_duty_amount": np.round(gross*sign*0.08,2),
        "freight_amount": np.round(rng.uniform(0,50,inv_n),2),
        "cost_of_goods_amount": np.round(cogs*sign,2),
        "gross_margin_amount": np.round(margin*sign,2),
        "transaction_currency_code": col_const("EUR", inv_n),
        "reporting_currency_code": col_const("EUR", inv_n),
        "exchange_rate": np.round(np.ones(inv_n),6),
        "net_sales_amount_reporting_currency": np.round(net*sign,2),
        "document_type": doc_type,
        "order_reason_code": pick(["NORMAL_SALE","RETURN","BREAKAGE","SAMPLE"], inv_n, p=[0.9,0.04,0.03,0.03]),
        "distribution_channel_code": pick(["ON_TRADE","OFF_TRADE","WHOLESALE","EXPORT","DUTY_FREE"], inv_n),
        "customer_group_code": pick(["G1","G2","G3"], inv_n),
        "company_code": col_const("C1", inv_n),
        "is_credit_note": is_credit,
        "warehouse_loaded_at": np.full(inv_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # allocation_release + allocation_line
    # ---------------------------------------------------------------- #
    N_AR = 120
    alloc_labels = lb_ids[rng.random(n_label) < 0.15]
    if len(alloc_labels) < N_AR:
        alloc_labels = rng.choice(lb_ids, N_AR)
    ar_label = rng.choice(alloc_labels, N_AR)
    # pick a vintage per label
    label_vintage = {}
    for j, lid in enumerate(vt_label):
        label_vintage.setdefault(lid, vt_ids[j])
    ar_vintage = np.array([label_vintage[l] for l in ar_label], dtype=object)
    ar_ids = ids("AR", N_AR)
    emit("allocation_release", {
        "allocation_release_id": ar_ids,
        "label_id": ar_label,
        "vintage_id": ar_vintage,
        "release_name": np.array([f"Release {i+1}" for i in range(N_AR)], dtype=object),
        "total_bottles_available": rng.integers(200, 5000, N_AR).astype("int32"),
        "announced_date": rand_days(GEN_DATE, -600, -60, N_AR),
        "offer_opens_date": rand_days(GEN_DATE, -60, 30, N_AR),
        "offer_closes_date": rand_days(GEN_DATE, 30, 90, N_AR),
        "shipment_expected_date": rand_days(GEN_DATE, 90, 300, N_AR),
        "allocation_basis": pick(["PRO_RATA","HISTORIC","KEY_ACCOUNT_FIRST"], N_AR),
        "status": pick(["OPEN","CLOSED","SHIPPED"], N_AR, p=[0.3,0.4,0.3]),
        "warehouse_loaded_at": np.full(N_AR, LOAD_TS),
    })
    # allocation_line: release x eligible account, requested >> shipped
    al_rows = []
    alloc_arr = np.array(list(alloc_ids), dtype=object)
    for rid in ar_ids:
        k = int(rng.integers(30, 70))
        accts = rng.choice(alloc_arr, min(k, len(alloc_arr)), replace=False)
        for a in accts:
            al_rows.append((rid, a))
        if len(al_rows) >= 6000:
            break
    al_n = len(al_rows)
    requested = rng.integers(50, 600, al_n).astype("int64")
    allocated = np.floor(requested * rng.uniform(0.2, 0.45, al_n)).astype("int64")
    accepted = np.floor(allocated * rng.uniform(0.7, 1.0, al_n)).astype("int64")
    shipped = np.floor(accepted * rng.uniform(0.6, 1.0, al_n)).astype("int64")
    al_ids = ids("AL", al_n)
    emit("allocation_line", {
        "allocation_line_id": al_ids,
        "allocation_release_id": np.array([r[0] for r in al_rows], dtype=object),
        "trade_party_id": np.array([r[1] for r in al_rows], dtype=object),
        "product_sku_id": np.where(rng.random(al_n) < 0.8, rng.choice(sku_arr, al_n), None),
        "requested_bottles": requested.astype("int32"),
        "allocated_bottles": allocated.astype("int32"),
        "accepted_bottles": accepted.astype("int32"),
        "shipped_bottles": shipped.astype("int32"),
        "offered_date": rand_days(GEN_DATE, -200, -20, al_n),
        "accepted_date": np.where(rng.random(al_n) < 0.8, rand_days(GEN_DATE, -180, -10, al_n), np.datetime64("NaT","s")),
        "shipped_date": np.where(rng.random(al_n) < 0.6, rand_days(GEN_DATE, -150, 30, al_n), np.datetime64("NaT","s")),
        "warehouse_loaded_at": np.full(al_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # supply_forecast  (multiple versions + 3 types per period)
    # ---------------------------------------------------------------- #
    sf_rows = []
    sf_sku_sample = rng.choice(sku_arr, 700, replace=False)
    periods = [date(GEN_DATE.year, m, 1) for m in range(1, 13)]
    for s in sf_sku_sample:
        reg = rng.choice(account_regions)
        for p in rng.choice(periods, 4, replace=False):
            for ftype in ["BASELINE", "CONSENSUS", "CONSTRAINED"]:
                nver = int(rng.integers(1, 4))
                for v in range(1, nver + 1):
                    sf_rows.append((s, reg, p, ftype, v))
        if len(sf_rows) >= 9000:
            break
    sf_n = len(sf_rows)
    emit("supply_forecast", {
        "supply_forecast_id": ids("SF", sf_n),
        "product_sku_id": np.array([r[0] for r in sf_rows], dtype=object),
        "sales_region_id": np.array([r[1] for r in sf_rows], dtype=object),
        "forecast_period_start_date": np.array([np.datetime64(r[2]) for r in sf_rows]),
        "forecast_created_date": np.array([np.datetime64(r[2]) - np.timedelta64(int(rng.integers(20,60)),"D") for r in sf_rows]),
        "forecast_bottles": rng.integers(500, 8000, sf_n).astype("int32"),
        "forecast_version": np.array([r[4] for r in sf_rows], dtype="int32"),
        "forecast_type": np.array([r[3] for r in sf_rows], dtype=object),
        "confidence_band": pick(["HIGH","MEDIUM","LOW"], sf_n),
        "warehouse_loaded_at": np.full(sf_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # depletion_measurement  (4 period types; 2 providers; retail>=2x supplier)
    # ---------------------------------------------------------------- #
    # Grid is explicit so that a FULLY PINNED query (producer x provider x basis x
    # period_type x window) still rests on a defensible number of rows. The primary
    # provider/basis pair carries every period; the other pairs carry a sample, which is
    # what keeps traps 31 (period_type) and 32 (provider) alive.
    dm_months = []
    _m = date(GEN_DATE.year, GEN_DATE.month, 1)
    for _ in range(18):                      # 18 months ending the month before GEN_DATE
        _m = date(_m.year - 1, 12, 1) if _m.month == 1 else date(_m.year, _m.month - 1, 1)
        dm_months.append(_m)
    dm_months = sorted(dm_months)
    t_index = {m: i for i, m in enumerate(dm_months)}

    dm_periods = []                          # (period_type, start, months_covered, t)
    for m in dm_months:
        dm_periods.append(("MONTH", m, 1, t_index[m]))
    for m in dm_months:
        if m.month in (1, 4, 7, 10):
            dm_periods.append(("QUARTER", m, 3, t_index[m] + 1))
    for yr in sorted({m.year for m in dm_months}):
        cov = len([m for m in dm_months if m.year == yr])
        dm_periods.append(("YEAR_TO_DATE", date(yr, 1, 1), cov, t_index[date(yr, 1, 1)] + cov // 2
                           if date(yr, 1, 1) in t_index else cov // 2))
    dm_periods.append(("MOVING_ANNUAL", dm_months[-12], 12, t_index[dm_months[-12]] + 6))

    PRIMARY = ("PANEL_PROVIDER_A", "DEPLETION")
    COMBOS = [(p, b) for p in ["PANEL_PROVIDER_A", "SCAN_PROVIDER_B", "DISTRIBUTOR_EX_C"]
                     for b in ["DEPLETION", "SHIPMENT", "SCAN", "PANEL_ESTIMATE"]]
    SECONDARY = [c for c in COMBOS if c != PRIMARY]

    # per-producer persistent trend and size (change 2 + the R03 materiality floor)
    prod_growth = np.clip(rng.normal(0.0, 0.045, n_prod), -0.07, 0.09)
    prod_size = np.where(rng.random(n_prod) < 0.15, 0.05, rng.uniform(0.8, 2.5, n_prod))
    growth_of = dict(zip(prod_ids, prod_growth))
    size_of = dict(zip(prod_ids, prod_size))

    prod_skus = {}
    for s_id in sku_ids:
        pr = pf_prod_map[label_pf_map[sku_label_map[s_id]]]
        prod_skus.setdefault(pr, []).append(s_id)

    dm_rows = []
    for pr, skus_of_prod in prod_skus.items():
        for s_id in skus_of_prod[:2]:                     # 2 SKUs per producer
            lid = sku_label_map[s_id]
            pf = label_pf_map[lid]
            reg = rng.choice(account_regions)
            base = 240.0 * size_of[pr] * rng.uniform(0.8, 1.2)
            g = growth_of[pr]
            for channel in ["ON_TRADE", "OFF_TRADE"]:
                sel = [(PRIMARY, dm_periods)]
                idx = rng.choice(len(dm_periods), 6, replace=False)
                sel += [(cb, [dm_periods[i] for i in idx]) for cb in SECONDARY]
                for (provider, basis), periods in sel:
                    for (_ptype, _pstart, _months, _t) in periods:
                        growth = 1.0
                        for _ in range(_t):          # exact: multiplication only
                            growth *= (1.0 + g)
                        vol = base * _months * growth * rng.uniform(0.92, 1.08)
                        dm_rows.append((s_id, lid, pf, pr, reg, provider, basis,
                                        _ptype, _pstart, _months, vol, channel))
    dm_n = len(dm_rows)
    dm_provider = np.array([r[5] for r in dm_rows], dtype=object)
    dm_ptype = np.array([r[7] for r in dm_rows], dtype=object)
    dm_start = np.array([np.datetime64(r[8]) for r in dm_rows])
    dm_months_cov = np.array([r[9] for r in dm_rows], dtype="int64")
    base_vol = np.array([r[10] for r in dm_rows], dtype=float)
    supplier_val = np.round(base_vol * rng.uniform(4, 8, dm_n), 2)
    retail_val = np.round(supplier_val * rng.uniform(2.4, 3.2, dm_n), 2)   # retail >= 2x supplier
    wholesale_val = np.round(supplier_val * rng.uniform(1.4, 1.9, dm_n), 2)
    metric1 = np.select([dm_provider=="PANEL_PROVIDER_A", dm_provider=="SCAN_PROVIDER_B", dm_provider=="DISTRIBUTOR_EX_C"],
                        [rng.uniform(0,100,dm_n), rng.uniform(1000,50000,dm_n), rng.uniform(0.0,5.0,dm_n)], default=0.0)
    emit("depletion_measurement", {
        "depletion_measurement_id": ids("DM", dm_n),
        "sales_region_id": np.array([r[4] for r in dm_rows], dtype=object),
        "product_sku_id": np.where(rng.random(dm_n) < 0.85, np.array([r[0] for r in dm_rows], dtype=object), None),
        "label_id": np.array([r[1] for r in dm_rows], dtype=object),
        "portfolio_id": np.array([r[2] for r in dm_rows], dtype=object),
        "producer_id": np.array([r[3] for r in dm_rows], dtype=object),
        "period_start_date": dm_start,
        "period_end_date": dm_start + (dm_months_cov*30 - 1).astype("timedelta64[D]"),
        "period_type": dm_ptype,
        "trade_channel": np.array([r[11] for r in dm_rows], dtype=object),
        "trade_sub_channel": pick(["SUPERMARKET","INDEPENDENT","HORECA"], dm_n),
        "data_source_name": dm_provider,
        "measurement_basis": np.array([r[6] for r in dm_rows], dtype=object),
        "normalised_comparison_units": np.round(base_vol*1.1,3),
        "pack_level_units": np.round(base_vol/12.0,3),
        "raw_bottle_count": np.round(base_vol,3),
        "nine_litre_case_equivalent": np.round(base_vol/12.0,3),
        "volume_litres": np.round(base_vol*0.75,3),
        "supplier_price_amount_local": np.round(rng.uniform(4,8,dm_n),4),
        "supplier_price_amount_reporting": np.round(rng.uniform(4,8,dm_n),4),
        "wholesale_price_amount_local": np.round(rng.uniform(8,14,dm_n),4),
        "wholesale_price_amount_reporting": np.round(rng.uniform(8,14,dm_n),4),
        "retail_price_amount_local": np.round(rng.uniform(14,30,dm_n),4),
        "retail_price_amount_reporting": np.round(rng.uniform(14,30,dm_n),4),
        "supplier_value_local": supplier_val,
        "supplier_value_reporting": supplier_val,
        "wholesale_value_local": wholesale_val,
        "wholesale_value_reporting": wholesale_val,
        "retail_value_local": retail_val,
        "retail_value_reporting": retail_val,
        "local_currency_code": col_const("EUR", dm_n),
        "reporting_currency_code": col_const("EUR", dm_n),
        "transaction_count_total": rng.integers(10, 5000, dm_n).astype("int32"),
        "transaction_count_new_customer": rng.integers(0, 500, dm_n).astype("int32"),
        "transaction_count_first_time_buyer": rng.integers(0, 200, dm_n).astype("int32"),
        "consumption_span_weeks": np.round(rng.uniform(1, 52, dm_n),2),
        "consumption_span_months": np.round(rng.uniform(1, 12, dm_n),2),
        "distribution_points_count": rng.integers(1, 500, dm_n).astype("int32"),
        "weighted_distribution_percent": np.round(rng.uniform(0, 100, dm_n),2),
        "attribute_1": np.array([None]*dm_n, dtype=object),
        "attribute_2": np.array([None]*dm_n, dtype=object),
        "attribute_3": np.array([None]*dm_n, dtype=object),
        "metric_1": np.round(metric1,4),
        "metric_2": np.round(rng.uniform(0,100,dm_n),4),
        "metric_3": np.round(rng.uniform(0,100,dm_n),4),
        "warehouse_loaded_at": np.full(dm_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # account_product_performance  (sparse; product_sku set; >=500 with >=2 inv lines)
    # ---------------------------------------------------------------- #
    # build from actual (sold_to, sku) invoice combos
    inv_pairs = pd.DataFrame({"acct": sold_to, "sku": src_sku})
    pair_counts = inv_pairs.groupby(["acct","sku"]).size().reset_index(name="n")
    # keep highest-volume pairs first, and cap distinct SKUs (>= distinct labels)
    # per account to <=150 (<25% of the 900-label catalogue) so D7a holds
    pair_counts = pair_counts.sort_values("n", ascending=False)
    pair_counts = pair_counts.groupby("acct", group_keys=False).head(150).head(18000)
    app_acct = pair_counts["acct"].to_numpy()
    app_sku = pair_counts["sku"].to_numpy()
    app_label = np.array([sku_label_map[s] for s in app_sku], dtype=object)
    # add some NEVER_LISTED rows (no sku) to reach ~20000
    n_never = 2000
    never_acct = rng.choice(np.array(list(account_ids),dtype=object), n_never)
    never_label = rng.choice(lb_ids, n_never)
    app_acct = np.concatenate([app_acct, never_acct])
    app_label = np.concatenate([app_label, never_label])
    app_sku = np.concatenate([app_sku, np.array([None]*n_never, dtype=object)])
    app_n = len(app_acct)
    listing_status = np.concatenate([
        pick(["LISTED","DELISTED","TRIAL"], len(pair_counts), p=[0.7,0.2,0.1]),
        np.array(["NEVER_LISTED"]*n_never, dtype=object)])
    # Trailing measures are DERIVED from invoice_line for the same (account, SKU), so the
    # table reconciles with the fact it summarises. The key structure is untouched, which is
    # what trap 6 (fan-out when this is joined as a dimension) and the sparsity assertions
    # D7a/D7b depend on.
    _y = GEN_DATE.year
    _lm_end = date(_y, GEN_DATE.month, 1) - timedelta(days=1)     # last day of last full month
    _lm_start = date(_lm_end.year, _lm_end.month, 1)              # first day of last full month
    _l2_start = _lm_start - timedelta(days=1)
    _l2_start = date(_l2_start.year, _l2_start.month, 1)          # first day of the month before that
    _inv = pd.DataFrame({
        "acct": sold_to, "sku": src_sku, "d": pd.to_datetime(inv_date),
        "b": invoiced_bottles * sign, "v": np.round(net * sign, 2)})
    _d = _inv["d"]
    def _agg(mask, col):
        return _inv[mask].groupby(["acct", "sku"])[col].sum()
    _P = pd.Timestamp
    _win = {
        "bottles_last_month":         _agg((_d >= _P(_lm_start)) & (_d <= _P(_lm_end)), "b"),
        "bottles_last_two_months":    _agg((_d >= _P(_l2_start)) & (_d <= _P(_lm_end)), "b"),
        "bottles_year_to_date":       _agg((_d >= _P(date(_y, 1, 1))) & (_d <= _P(GEN_DATE)), "b"),
        "bottles_prior_year_to_date": _agg((_d >= _P(date(_y - 1, 1, 1))) & (_d <= _P(date(_y - 1, GEN_DATE.month, GEN_DATE.day))), "b"),
        "bottles_prior_full_year":    _agg((_d >= _P(date(_y - 1, 1, 1))) & (_d <= _P(date(_y - 1, 12, 31))), "b"),
        "value_year_to_date_amount":  _agg((_d >= _P(date(_y, 1, 1))) & (_d <= _P(GEN_DATE)), "v"),
        "value_prior_year_to_date_amount": _agg((_d >= _P(date(_y - 1, 1, 1))) & (_d <= _P(date(_y - 1, GEN_DATE.month, GEN_DATE.day))), "v"),
    }
    _keys = pd.MultiIndex.from_arrays([app_acct, app_sku])
    def _lookup(name, as_int=True):
        vals = _win[name].reindex(_keys).fillna(0).to_numpy()
        return vals.astype("int32") if as_int else np.round(vals, 2)
    app_ytd = _lookup("bottles_year_to_date")
    app_pytd = _lookup("bottles_prior_year_to_date")
    emit("account_product_performance", {
        "account_product_performance_id": ids("APP", app_n),
        "trade_party_id": app_acct,
        "label_id": app_label,
        "product_sku_id": app_sku,
        "is_listed": listing_status != "NEVER_LISTED",
        "listing_status": listing_status,
        "is_by_the_glass": rng.random(app_n) < 0.2,
        "listed_since_date": rand_days(GEN_DATE, -1000, -30, app_n),
        "delisted_date": np.where(listing_status=="DELISTED", rand_days(GEN_DATE,-200,-10,app_n), np.datetime64("NaT","s")),
        "bottles_last_month": _lookup("bottles_last_month"),
        "bottles_last_two_months": _lookup("bottles_last_two_months"),
        "bottles_year_to_date": app_ytd,
        "bottles_prior_year_to_date": app_pytd,
        "bottles_prior_full_year": _lookup("bottles_prior_full_year"),
        "value_year_to_date_amount": _lookup("value_year_to_date_amount", as_int=False),
        "value_prior_year_to_date_amount": _lookup("value_prior_year_to_date_amount", as_int=False),
        "annual_volume_objective_bottles": rng.integers(0, 3000, app_n).astype("int32"),
        "annual_value_objective_amount": np.round(rng.uniform(0, 60000, app_n),2),
        "growth_percent_versus_prior_year": np.round(np.where(app_pytd>0,(app_ytd-app_pytd)*100.0/np.maximum(app_pytd,1),0.0),2),
        "share_of_account_category_percent": np.round(rng.uniform(0, 100, app_n),2),
        "rank_within_account": rng.integers(1, 50, app_n).astype("int32"),
        "headroom_score": rng.integers(1, 11, app_n).astype("int32"),
        "last_calculated_date": np.full(app_n, np.datetime64(GEN_DATE - timedelta(days=2))),
        "warehouse_loaded_at": np.full(app_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # quarterly_target_plan  (ACTIVE + SUPERSEDED; team>=4x rep; zero reps have plans)
    # ---------------------------------------------------------------- #
    qtp_rows = []
    all_acr = np.concatenate([acr_active_ids, acr_zero_ids])
    active_quarter_codes = [recent_quarters[-1][0], recent_quarters[-2][0]]  # current + prior marked ACTIVE
    for rid in all_acr:
        terr = rep_primary_terr[rid]
        for (qc, qs) in recent_quarters:
            is_active_q = qc in active_quarter_codes
            status_q = "ACTIVE" if is_active_q else "CLOSED"
            qtp_rows.append(dict(rep=rid, terr=terr, qc=qc, qs=qs, status=status_q))
            # add superseded prior versions for many rep-quarters (some replanned twice)
            if rng.random() < 0.45:
                qtp_rows.append(dict(rep=rid, terr=terr, qc=qc, qs=qs, status="SUPERSEDED"))
                if rng.random() < 0.35:
                    qtp_rows.append(dict(rep=rid, terr=terr, qc=qc, qs=qs, status="SUPERSEDED"))
    qtp_n = len(qtp_rows)
    rep_goal = rng.integers(2000, 6000, qtp_n).astype("int64")
    team_goal = rep_goal * rng.integers(4, 9, qtp_n)
    rep_list_goal = rng.integers(5, 20, qtp_n).astype("int64")
    team_list_goal = rep_list_goal * rng.integers(4, 9, qtp_n)
    qtp_ids = ids("QTP", qtp_n)
    def qtp_col(nm, arr): return arr
    q_start = np.array([np.datetime64(r["qs"]) for r in qtp_rows])
    q_end = np.array([np.datetime64(date(r["qs"].year + ((r["qs"].month+2)//12), ((r["qs"].month+2)%12)+1, 1) - timedelta(days=1)) for r in qtp_rows])
    zero = np.zeros(qtp_n, dtype="int32")
    emit("quarterly_target_plan", {
        "quarterly_target_plan_id": qtp_ids,
        "field_representative_id": np.array([r["rep"] for r in qtp_rows], dtype=object),
        "territory_id": np.array([r["terr"] for r in qtp_rows], dtype=object),
        "plan_quarter_code": np.array([r["qc"] for r in qtp_rows], dtype=object),
        "quarter_start_date": q_start,
        "quarter_end_date": q_end,
        "plan_created_date": q_start - np.timedelta64(20,"D"),
        "plan_approved_date": q_start - np.timedelta64(5,"D"),
        "status": np.array([r["status"] for r in qtp_rows], dtype=object),
        "total_days_in_quarter": np.full(qtp_n, 64, dtype="int32"),
        "days_remaining": rng.integers(0, 64, qtp_n).astype("int32"),
        "percent_quarter_elapsed": np.round(rng.uniform(0,100,qtp_n),2),
        "rep_listing_count_goal": rep_list_goal.astype("int32"),
        "rep_listing_count_earned": np.floor(rep_list_goal*rng.uniform(0,1,qtp_n)).astype("int32"),
        "rep_listing_count_cap": (rep_list_goal*2).astype("int32"),
        "rep_listing_count_remaining": rep_list_goal.astype("int32"),
        "rep_listing_attainment_percent": np.round(rng.uniform(0,120,qtp_n),2),
        "rep_listing_status": pick(["BEHIND","ON_TRACK","ACHIEVED","CAPPED"], qtp_n),
        "rep_volume_bottles_goal": rep_goal.astype("int32"),
        "rep_volume_bottles_earned": np.floor(rep_goal*rng.uniform(0,1,qtp_n)).astype("int32"),
        "rep_volume_bottles_cap": (rep_goal*2).astype("int32"),
        "rep_volume_bottles_remaining": rep_goal.astype("int32"),
        "rep_volume_attainment_percent": np.round(rng.uniform(0,120,qtp_n),2),
        "rep_volume_status": pick(["BEHIND","ON_TRACK","ACHIEVED","CAPPED"], qtp_n),
        "team_listing_count_goal": team_list_goal.astype("int32"),
        "team_listing_count_earned": np.floor(team_list_goal*rng.uniform(0,1,qtp_n)).astype("int32"),
        "team_listing_count_cap": (team_list_goal*2).astype("int32"),
        "team_listing_count_remaining": team_list_goal.astype("int32"),
        "team_listing_attainment_percent": np.round(rng.uniform(0,120,qtp_n),2),
        "team_listing_status": pick(["BEHIND","ON_TRACK","ACHIEVED","CAPPED"], qtp_n),
        "team_volume_bottles_goal": team_goal.astype("int32"),
        "team_volume_bottles_earned": np.floor(team_goal*rng.uniform(0,1,qtp_n)).astype("int32"),
        "team_volume_bottles_cap": (team_goal*2).astype("int32"),
        "team_volume_bottles_remaining": team_goal.astype("int32"),
        "team_volume_attainment_percent": np.round(rng.uniform(0,120,qtp_n),2),
        "team_volume_status": pick(["BEHIND","ON_TRACK","ACHIEVED","CAPPED"], qtp_n),
        "rep_visit_count_goal": rng.integers(20,100,qtp_n).astype("int32"),
        "rep_visit_count_earned": rng.integers(0,100,qtp_n).astype("int32"),
        "team_visit_count_goal": rng.integers(100,500,qtp_n).astype("int32"),
        "team_visit_count_earned": rng.integers(0,500,qtp_n).astype("int32"),
        "covered_account_count": rng.integers(0,25,qtp_n).astype("int32"),
        "not_yet_covered_account_count": rng.integers(0,25,qtp_n).astype("int32"),
        "total_target_account_count": np.full(qtp_n, 25, dtype="int32"),
        "forecast_listing_count_goal": rep_list_goal.astype("int32"),
        "forecast_volume_bottles_goal": rep_goal.astype("int32"),
        "plan_owner_manager_id": np.where(rng.random(qtp_n)<0.9, rng.choice(managers, qtp_n), None),
        "record_created_at": np.full(qtp_n, LOAD_TS),
        "warehouse_loaded_at": np.full(qtp_n, LOAD_TS),
    })
    # keep active (non-superseded) plan ids per (rep) for account_target_plan
    active_plans = [(qtp_ids[i], qtp_rows[i]) for i in range(qtp_n) if qtp_rows[i]["status"] in ("ACTIVE","CLOSED")]

    # ---------------------------------------------------------------- #
    # account_target_plan  (~25 accounts per plan) + channel_target_plan
    # ---------------------------------------------------------------- #
    atp_rows = []
    acc_for_target = np.array(list(account_ids), dtype=object)
    for (pid, meta) in active_plans:
        k = 25
        accts = rng.choice(acc_for_target, k, replace=False)
        for a in accts:
            atp_rows.append((pid, meta["rep"], a, meta["qc"]))
        if len(atp_rows) >= 15000:
            break
    atp_n = len(atp_rows)
    atp_ids = ids("ATP", atp_n)
    emit("account_target_plan", {
        "account_target_plan_id": atp_ids,
        "quarterly_target_plan_id": np.array([r[0] for r in atp_rows], dtype=object),
        "trade_party_id": np.array([r[2] for r in atp_rows], dtype=object),
        "field_representative_id": np.array([r[1] for r in atp_rows], dtype=object),
        "is_priority_target": rng.random(atp_n) < 0.2,
        "target_tier": pick(["CORE","DEVELOP","MAINTAIN","WATCH"], atp_n),
        "rep_listing_count_goal": rng.integers(0,10,atp_n).astype("int32"),
        "rep_listing_count_earned": rng.integers(0,10,atp_n).astype("int32"),
        "rep_listing_attainment_percent": np.round(rng.uniform(0,120,atp_n),2),
        "rep_volume_bottles_goal": rng.integers(50,1000,atp_n).astype("int32"),
        "rep_volume_bottles_earned": rng.integers(0,1000,atp_n).astype("int32"),
        "rep_volume_attainment_percent": np.round(rng.uniform(0,120,atp_n),2),
        "team_listing_count_goal": rng.integers(0,20,atp_n).astype("int32"),
        "team_listing_count_earned": rng.integers(0,20,atp_n).astype("int32"),
        "team_volume_bottles_goal": rng.integers(100,3000,atp_n).astype("int32"),
        "team_volume_bottles_earned": rng.integers(0,3000,atp_n).astype("int32"),
        "planned_visit_count": rng.integers(1,10,atp_n).astype("int32"),
        "actual_visit_count": rng.integers(0,10,atp_n).astype("int32"),
        "covered_account_count": np.full(atp_n, 20, dtype="int32"),
        "not_yet_covered_account_count": np.full(atp_n, 5, dtype="int32"),
        "total_target_account_count": np.full(atp_n, 25, dtype="int32"),
        "first_visit_date": np.where(rng.random(atp_n)<0.7, rand_days(GEN_DATE,-90,-1,atp_n), np.datetime64("NaT","s")),
        "last_visit_date": np.where(rng.random(atp_n)<0.7, rand_days(GEN_DATE,-30,-1,atp_n), np.datetime64("NaT","s")),
        "record_created_at": np.full(atp_n, LOAD_TS),
        "warehouse_loaded_at": np.full(atp_n, LOAD_TS),
    })

    # channel_target_plan (~4 channels per account target)
    channels = ["IN_PERSON","VIDEO_CALL","PHONE","EMAIL"]
    ctp_atp = np.repeat(atp_ids, 4)
    ctp_n = len(ctp_atp)
    ctp_meta_idx = np.repeat(np.arange(atp_n), 4)
    ract = rng.integers(5, 40, ctp_n).astype("int64")
    reng = np.floor(ract * rng.uniform(0.4, 0.8, ctp_n)).astype("int64")
    def zeros32(): return np.zeros(ctp_n, dtype="int32")
    STAT = lambda: pick(["BEHIND","ON_TRACK","ACHIEVED","CAPPED"], ctp_n)
    emit("channel_target_plan", {
        "channel_target_plan_id": ids("CTP", ctp_n),
        "account_target_plan_id": ctp_atp,
        "quarterly_target_plan_id": np.array([atp_rows[i][0] for i in ctp_meta_idx], dtype=object),
        "trade_party_id": np.array([atp_rows[i][2] for i in ctp_meta_idx], dtype=object),
        "contact_channel": np.array(channels * atp_n, dtype=object),
        "channel_name": np.array([f"Channel {c}" for c in channels] * atp_n, dtype=object),
        "rep_activity_count_goal": ract.astype("int32"),
        "rep_activity_count_earned": np.floor(ract*rng.uniform(0,1,ctp_n)).astype("int32"),
        "rep_activity_count_cap": (ract*2).astype("int32"),
        "rep_activity_count_remaining": ract.astype("int32"),
        "rep_activity_attainment_percent": np.round(rng.uniform(0,120,ctp_n),2),
        "rep_activity_status": STAT(),
        "rep_engagement_count_goal": reng.astype("int32"),
        "rep_engagement_count_earned": np.floor(reng*rng.uniform(0,1,ctp_n)).astype("int32"),
        "rep_engagement_count_cap": (reng*2).astype("int32"),
        "rep_engagement_count_remaining": reng.astype("int32"),
        "rep_engagement_attainment_percent": np.round(rng.uniform(0,120,ctp_n),2),
        "rep_engagement_status": STAT(),
        "team_activity_count_goal": (ract*5).astype("int32"),
        "team_activity_count_earned": np.floor(ract*5*rng.uniform(0,1,ctp_n)).astype("int32"),
        "team_activity_count_cap": (ract*10).astype("int32"),
        "team_activity_count_remaining": (ract*5).astype("int32"),
        "team_activity_attainment_percent": np.round(rng.uniform(0,120,ctp_n),2),
        "team_activity_status": STAT(),
        "team_engagement_count_goal": (reng*5).astype("int32"),
        "team_engagement_count_earned": np.floor(reng*5*rng.uniform(0,1,ctp_n)).astype("int32"),
        "team_engagement_count_cap": (reng*10).astype("int32"),
        "team_engagement_count_remaining": (reng*5).astype("int32"),
        "team_engagement_attainment_percent": np.round(rng.uniform(0,120,ctp_n),2),
        "team_engagement_status": STAT(),
        "rep_volume_bottles_goal": rng.integers(10,500,ctp_n).astype("int32"),
        "rep_volume_bottles_earned": rng.integers(0,500,ctp_n).astype("int32"),
        "team_volume_bottles_goal": rng.integers(50,2500,ctp_n).astype("int32"),
        "team_volume_bottles_earned": rng.integers(0,2500,ctp_n).astype("int32"),
        "forecast_activity_count_goal": ract.astype("int32"),
        "forecast_engagement_count_goal": reng.astype("int32"),
        "covered_account_count": zeros32()+20,
        "not_yet_covered_account_count": zeros32()+5,
        "total_target_account_count": zeros32()+25,
        "channel_priority": np.array([1,2,3,4]*atp_n, dtype="int32"),
        "minimum_interval_days": rng.integers(7,45,ctp_n).astype("int32"),
        "flight_code": pick(["WAVE_1","WAVE_2","WAVE_3"], ctp_n),
        "plan_quarter_code": np.array([atp_rows[i][3] for i in ctp_meta_idx], dtype=object),
        "is_channel_active": rng.random(ctp_n) < 0.9,
        "record_created_at": np.full(ctp_n, LOAD_TS),
        "warehouse_loaded_at": np.full(ctp_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # semester_engagement_plan
    # ---------------------------------------------------------------- #
    sep_rows = []
    for rid in amb_ids:
        terr = rep_primary_terr[rid]
        for yr in [GEN_DATE.year-1, GEN_DATE.year]:
            for h in [1, 2]:
                sep_rows.append((rid, terr, f"{yr}-H{h}", yr, h))
    sep_n = len(sep_rows)
    sep_start = np.array([np.datetime64(date(r[3], 1 if r[4]==1 else 7, 1)) for r in sep_rows])
    sep_end = np.array([np.datetime64(date(r[3], 6, 30) if r[4]==1 else date(r[3],12,31)) for r in sep_rows])
    emit("semester_engagement_plan", {
        "semester_engagement_plan_id": ids("SEP", sep_n),
        "field_representative_id": np.array([r[0] for r in sep_rows], dtype=object),
        "territory_id": np.array([r[1] for r in sep_rows], dtype=object),
        "semester_code": np.array([r[2] for r in sep_rows], dtype=object),
        "semester_start_date": sep_start,
        "semester_end_date": sep_end,
        "development_theme": np.array([f"Theme {i}" for i in range(sep_n)], dtype=object),
        "focus_portfolio_id": np.where(rng.random(sep_n)<0.8, rng.choice(pf_ids, sep_n), None),
        "education_priority": pick(["SERVICE_TEMPERATURE","FOOD_MATCHING","STORAGE"], sep_n),
        "plan_narrative": np.array([None]*sep_n, dtype=object),
        "approved_date": sep_start - np.timedelta64(20,"D"),
        "warehouse_loaded_at": np.full(sep_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # ambassador_coverage_month  (>=6 rows/account; >=150 null-month rows)
    # ---------------------------------------------------------------- #
    acm_rows = []
    covered = rng.choice(np.array(list(account_ids),dtype=object), 1200, replace=False)
    months = [date(GEN_DATE.year - (0 if m<=GEN_DATE.month else 1), ((m-1)%12)+1, 1) for m in range(1,13)]
    month_list = []
    d = date(GEN_DATE.year-3, 1, 1)
    while d <= GEN_DATE:
        month_list.append(date(d.year, d.month, 1))
        d = date(d.year + (d.month//12), (d.month%12)+1, 1)
    for a in covered:
        amb = rng.choice(amb_ids)
        terr = rng.choice(amb_terr_ids)
        k = int(rng.integers(6, 44))
        ms = rng.choice(len(month_list), min(k, len(month_list)), replace=False)
        for mi in ms:
            acm_rows.append(dict(acct=a, terr=terr, amb=amb, month=month_list[mi], src="ASSIGNMENT_HISTORY"))
        if len(acm_rows) >= 52000:
            break
    # null-month PARTY_FLAG_ONLY rows
    flag_accts = rng.choice(np.array(list(account_ids),dtype=object), 320, replace=False)
    for a in flag_accts:
        acm_rows.append(dict(acct=a, terr=None, amb=None, month=None, src="PARTY_FLAG_ONLY"))
    acm_n = len(acm_rows)
    acm_month = np.array([ (np.datetime64(r["month"]) if r["month"] else np.datetime64("NaT","s")) for r in acm_rows])
    # Visit activity on each coverage row is DERIVED from visit_activity for that account in
    # that month. Row construction (three sources, null-month PARTY_FLAG_ONLY rows) is
    # untouched — traps 7 and 35 depend on it.
    _vdf = pd.DataFrame({"acct": vis_acct, "d": pd.to_datetime(vis_date), "st": status_v})
    _vdf = _vdf[_vdf["st"] == "COMPLETED"]
    _vdf["m"] = _vdf["d"].values.astype("datetime64[M]").astype("datetime64[D]")
    _vg = _vdf.groupby(["acct", "m"]).agg(n=("d", "size"), first=("d", "min"))
    _acm_key = pd.MultiIndex.from_arrays([
        np.array([r["acct"] for r in acm_rows], dtype=object),
        np.array([(np.datetime64(r["month"]) if r["month"] else np.datetime64("NaT")) for r in acm_rows], dtype="datetime64[ns]")])
    acm_visits = _vg["n"].reindex(_acm_key).fillna(0).to_numpy().astype("int32")
    acm_first = _vg["first"].reindex(_acm_key).to_numpy().astype("datetime64[s]")
    emit("ambassador_coverage_month", {
        "ambassador_coverage_month_id": ids("ACM", acm_n),
        "trade_party_id": np.array([r["acct"] for r in acm_rows], dtype=object),
        "territory_id": np.array([r["terr"] for r in acm_rows], dtype=object),
        "field_representative_id": np.array([r["amb"] for r in acm_rows], dtype=object),
        "month_date": acm_month,
        "year_number": np.array([ (r["month"].year if r["month"] else None) for r in acm_rows], dtype=object),
        "month_number": np.array([ (r["month"].month if r["month"] else None) for r in acm_rows], dtype=object),
        "is_in_coverage_population": rng.random(acm_n) < 0.8,
        "coverage_source": np.array([r["src"] for r in acm_rows], dtype=object),
        "party_name": np.array([f"Party {r['acct']}" for r in acm_rows], dtype=object),
        "party_type": pick(["ON_TRADE_VENUE","OFF_TRADE_OUTLET","WHOLESALER"], acm_n),
        "venue_category": pick(["RESTAURANT","HOTEL","BAR","WINE_BAR","CLUB"], acm_n),
        "sales_region_id": np.where(rng.random(acm_n)<0.9, rng.choice(account_regions, acm_n), None),
        "district_name": np.array([f"District {rng.integers(1,20)}" for _ in range(acm_n)], dtype=object),
        "region_name": np.array([f"Region {rng.integers(1,10)}" for _ in range(acm_n)], dtype=object),
        "position_code": np.array([f"POS-AMB-{rng.integers(1,50):03d}" for _ in range(acm_n)], dtype=object),
        "first_visit_date_in_month": acm_first,
        "visit_count_in_month": acm_visits,
        "record_created_at": np.full(acm_n, LOAD_TS),
        "warehouse_loaded_at": np.full(acm_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # rep_quarter_summary  (only active reps; distinct=1; visit>=completed)
    # ---------------------------------------------------------------- #
    # DERIVED from visit_activity: one row per account-rep x territory x quarter x month x
    # account x channel that actually recorded a visit. Consequences that must hold:
    #   trap 8  — reps with a quota but no activity generate NO rows here, because they have
    #             no visits. The zero-activity ACR reps stay absent, so a report driven FROM
    #             this table still drops them.
    #   trap 36 — visit_count counts visits of ANY status; completed_visit_count only
    #             COMPLETED, so the two differ.
    #   trap 37 — distinct_account_count is 1 at this grain (the row already is one account).
    _acr_set = set(acr_active_ids.tolist())
    _CHMAP = {"IN_PERSON": "IN_PERSON", "VIDEO_CALL": "VIDEO_CALL", "PHONE": "PHONE",
              "TRADE_FAIR": "EVENT"}
    _qcode = {}
    for (qc, qs) in recent_quarters:
        _qcode[qc] = qs
    def _q_of(d):
        return f"{d.year}-Q{(d.month - 1)//3 + 1}"
    _rqs_keep = set(qc for qc, _ in recent_quarters)
    _vis = pd.DataFrame({
        "rep": vis_rep, "acct": vis_acct, "d": pd.to_datetime(vis_date),
        "st": status_v, "ch": vis_channel})
    _vis["type"] = vtype
    _vis["listings"] = vis_new_listings
    _vis["submitted"] = pd.to_datetime(submitted)
    _vis = _vis[_vis["rep"].isin(_acr_set)]
    _vis["qc"] = [ _q_of(x) for x in _vis["d"].dt.date ]
    _vis = _vis[_vis["qc"].isin(_rqs_keep)]
    _vis["mo"] = ((_vis["d"].dt.month - 1) % 3 + 1).astype(int)
    _vis["chan"] = _vis["ch"].map(_CHMAP).fillna("IN_PERSON")
    _g = _vis.groupby(["rep", "qc", "mo", "acct", "chan"], sort=True)
    _summary = _g.agg(
        visit_count=("d", "size"),
        completed=("st", lambda x: int((x == "COMPLETED").sum())),
        tastings=("type", lambda x: int((x == "TASTING").sum())),
        trainings=("type", lambda x: int((x == "STAFF_TRAINING").sum())),
        listings=("listings", "sum"),
        last_sub=("submitted", "max"),
    ).reset_index()
    rqs_n = len(_summary)
    _rep_a = _summary["rep"].to_numpy()
    _acct_a = _summary["acct"].to_numpy()
    _qc_a = _summary["qc"].to_numpy()
    # money and volume for that account in that month, from the order/invoice facts
    _ol = pd.DataFrame({"acct": np.repeat(ord_buyer, line_counts), "d": pd.to_datetime(np.repeat(ord_date, line_counts)),
                        "b": ordered})
    _ol["qc"] = [ _q_of(x) for x in _ol["d"].dt.date ]
    _ol["mo"] = ((_ol["d"].dt.month - 1) % 3 + 1).astype(int)
    _olg = _ol.groupby(["acct", "qc", "mo"])["b"].sum()
    _il = pd.DataFrame({"acct": sold_to, "d": pd.to_datetime(inv_date),
                        "b": invoiced_bottles * sign, "v": np.round(net * sign, 2)})
    _il["qc"] = [ _q_of(x) for x in _il["d"].dt.date ]
    _il["mo"] = ((_il["d"].dt.month - 1) % 3 + 1).astype(int)
    _ilg = _il.groupby(["acct", "qc", "mo"]).agg(b=("b", "sum"), v=("v", "sum"))
    _mkey = pd.MultiIndex.from_arrays([_acct_a, _qc_a, _summary["mo"].to_numpy()])
    _atp_pairs = set((r[1], r[2]) for r in atp_rows)   # (rep, account) in a quarterly plan
    _qend = {qc: date(qs.year + ((qs.month + 2)//12), ((qs.month + 2) % 12) + 1, 1) - timedelta(days=1)
             for qc, qs in recent_quarters}
    emit("rep_quarter_summary", {
        "rep_quarter_summary_id": ids("RQS", rqs_n),
        "field_representative_id": _rep_a,
        "territory_id": np.array([rep_primary_terr[r] for r in _rep_a], dtype=object),
        "plan_quarter_code": _qc_a,
        "month_number": _summary["mo"].to_numpy().astype("int32"),
        "trade_party_id": _acct_a,
        "contact_channel": _summary["chan"].to_numpy(),
        "is_target_account": np.array([(r, a) in _atp_pairs for r, a in zip(_rep_a, _acct_a)], dtype=bool),
        "is_recorded_on_time": np.array(
            [pd.Timestamp(sub).date() <= _qend[qc] + timedelta(days=15)
             for sub, qc in zip(_summary["last_sub"].to_numpy(), _qc_a)], dtype=bool),
        "visit_count": _summary["visit_count"].to_numpy().astype("int32"),
        "completed_visit_count": _summary["completed"].to_numpy().astype("int32"),
        "tasting_count": _summary["tastings"].to_numpy().astype("int32"),
        "training_count": _summary["trainings"].to_numpy().astype("int32"),
        "distinct_account_count": np.ones(rqs_n, dtype="int32"),
        "new_listing_count": _summary["listings"].to_numpy().astype("int32"),
        "ordered_bottles": _olg.reindex(_mkey).fillna(0).to_numpy().astype("int32"),
        "invoiced_bottles": _ilg["b"].reindex(_mkey).fillna(0).to_numpy().astype("int32"),
        "net_sales_amount": np.round(_ilg["v"].reindex(_mkey).fillna(0).to_numpy(), 2),
        "record_created_at": np.full(rqs_n, LOAD_TS),
        "warehouse_loaded_at": np.full(rqs_n, LOAD_TS),
    })

    # ---------------------------------------------------------------- #
    # account_quarter_snapshot  (one per account per quarter it existed)
    # ---------------------------------------------------------------- #
    aqs_rows = []
    snap_accts = np.array(list(account_ids), dtype=object)
    for a in snap_accts:
        for (qc, qs) in recent_quarters:
            aqs_rows.append(dict(acct=a, qc=qc, qs=qs))
        if len(aqs_rows) >= 18000:
            break
    aqs_n = len(aqs_rows)
    # Attributes are COPIED from the party master (which keeps no history, so the frozen
    # value is the account's value) and the territory from account_territory_history as at
    # quarter end — the derivation the description claims.
    _tp = {k: dict(zip(tp_ids, v)) for k, v in {
        "party_type": ptype, "venue_category": venue_cat, "price_tier": price_tier,
        "status": status, "is_key_account": is_key, "sales_region_id": tp_region}.items()}
    _ath_cur = {}
    for _r in ath_rows:
        _ath_cur.setdefault(_r["acct"], []).append(_r)
    def _terr_at(acct, day):
        d64 = np.datetime64(day)
        for _r in _ath_cur.get(acct, []):
            if _r["vfrom"] <= d64 <= _r["vto"]:
                return _r["terr"]
        return None
    aqs_qend = [date(r["qs"].year + ((r["qs"].month + 2) // 12), ((r["qs"].month + 2) % 12) + 1, 1) - timedelta(days=1)
                for r in aqs_rows]
    emit("account_quarter_snapshot", {
        "account_quarter_snapshot_id": ids("AQS", aqs_n),
        "trade_party_id": np.array([r["acct"] for r in aqs_rows], dtype=object),
        "plan_quarter_code": np.array([r["qc"] for r in aqs_rows], dtype=object),
        "snapshot_date": np.array([np.datetime64(date(r["qs"].year + ((r["qs"].month+2)//12), ((r["qs"].month+2)%12)+1, 1)) for r in aqs_rows]),
        "party_type": np.array([_tp["party_type"][r["acct"]] for r in aqs_rows], dtype=object),
        "venue_category": np.array([_tp["venue_category"][r["acct"]] for r in aqs_rows], dtype=object),
        "price_tier": np.array([_tp["price_tier"][r["acct"]] for r in aqs_rows], dtype=object),
        "status": np.array([_tp["status"][r["acct"]] for r in aqs_rows], dtype=object),
        "sales_region_id": np.array([_tp["sales_region_id"][r["acct"]] for r in aqs_rows], dtype=object),
        "territory_id": np.array([_terr_at(r["acct"], q) for r, q in zip(aqs_rows, aqs_qend)], dtype=object),
        "is_key_account": np.array([_tp["is_key_account"][r["acct"]] for r in aqs_rows], dtype=object),
        "record_created_at": np.full(aqs_n, LOAD_TS),
        "warehouse_loaded_at": np.full(aqs_n, LOAD_TS),
    })

    # Content fingerprint: an order-stable hash of every table's rows. This is the
    # determinism guarantee — same seed + same generation date => identical data, so
    # this value is identical on every run. (The .duckdb *file* bytes are not stable:
    # DuckDB samples row groups to choose compression, which is not reproducible. The
    # data is; this proves it.)
    import hashlib
    parts = []
    for t in TABLE_COLS:
        cols = TABLE_COLS[t]
        pk = cols[0]
        concat = "||chr(31)||".join([f"coalesce(cast({c} as varchar),'~')" for c in cols])
        h = con.execute(f"SELECT md5(string_agg({concat}, chr(30) ORDER BY {pk})) FROM {t}").fetchone()[0]
        parts.append(f"{t}:{h}")
    fingerprint = hashlib.md5("\n".join(parts).encode()).hexdigest()

    con.close()

    # Sidecar so verify.py knows the anchor this DB was built at (for its own
    # fingerprint recomputation and for anchor-relative windows in D4/D5).
    import json
    with open(os.path.join(HERE, "build_meta.json"), "w") as f:
        json.dump({"anchor_date": GEN_DATE.isoformat(), "seed": SEED,
                   "content_fingerprint": fingerprint}, f, indent=2)
        f.write("\n")

    dt = time.time() - t0
    size_mb = os.path.getsize(DB_PATH) / (1024*1024)
    print(f"\nBuilt {DB_PATH}")
    print(f"seed={SEED}  gen_date={GEN_DATE}  wall={dt:.1f}s  size={size_mb:.1f} MB")
    print(f"content_fingerprint={fingerprint}")
    total = 0
    for t in TABLE_COLS:
        c = counts.get(t, 0); total += c
        print(f"  {t:32s} {c:>8,}")
    print(f"  {'TOTAL':32s} {total:>8,}")


if __name__ == "__main__":
    main()
