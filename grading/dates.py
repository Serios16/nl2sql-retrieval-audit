"""
grading/dates.py — the build anchor, and current-date substitution.

Reference SQL, assertion SQL and candidate SQL all express periods relative to the
current date ("last quarter" = `date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH`
…). That keeps each file valid standalone SQL while making it portable: the same query
resolves to the right window whatever date the database was built at.

`anchored()` binds the current date to the date the database was generated at, rather than
to the wall clock, so a database built with `--as-of` is graded against its own anchor.

It binds every spelling DuckDB accepts, not just the uppercase keyword: candidate SQL is
written by a model and `current_date`, `now()`, `today()` and `CURRENT_TIMESTAMP` are all
common. A case-sensitive replace of `CURRENT_DATE` alone would leave those bound to the
wall clock, so a correct candidate would silently query the wrong window whenever the
anchor and the run date fall on opposite sides of a month, quarter or year boundary.
Occurrences inside string literals, quoted identifiers and comments are left alone.

This module is the ONLY definition of the period vocabulary. Nothing else in the
repository may restate a period as a date literal; see PERIODS below.
"""
import datetime
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# The database the graders read, and its build sidecar. Unset WINE_DB: warehouse/wine.duckdb and
# warehouse/build_meta.json, as always. WINE_DB=PATH: the database file at PATH, and the sidecar
# beside it with ".duckdb" replaced by ".build_meta.json"; that sidecar must exist, so the anchor
# never falls back to the wall clock for a database named this way.
_WINE_DB = os.environ.get("WINE_DB")
if _WINE_DB:
    DB_PATH = os.path.abspath(_WINE_DB)
    BUILD_META = os.path.splitext(DB_PATH)[0] + ".build_meta.json"
    if not os.path.isfile(DB_PATH) or not os.path.isfile(BUILD_META):
        raise SystemExit(f"WINE_DB={_WINE_DB}: need the database file and its sidecar "
                         f"{BUILD_META}")
else:
    DB_PATH = os.path.join(ROOT, "warehouse", "wine.duckdb")
    BUILD_META = os.path.join(ROOT, "warehouse", "build_meta.json")


def build_anchor():
    """The date the database was generated at (warehouse/build_meta.json), falling back to today
    only when the sidecar is missing."""
    if os.path.exists(BUILD_META):
        with open(BUILD_META) as f:
            return json.load(f)["anchor_date"]
    return datetime.date.today().isoformat()


# Every spelling of "now" DuckDB understands. Date-valued ones bind to DATE 'anchor';
# timestamp-valued ones bind to TIMESTAMP 'anchor 00:00:00' so that date_trunc, interval
# arithmetic and casts behave exactly as they would against the real clock.
#
# The authority for this list is DuckDB's own catalogue, not recall:
#   SELECT function_name FROM duckdb_functions() WHERE stability='CONSISTENT_WITHIN_QUERY'
# returns every function whose value is fixed for a query but varies between queries, which
# is exactly the clock-reading class. The keyword forms (CURRENT_DATE, LOCALTIME, …) are
# parsed as literals rather than functions and so do not appear there; they are listed here
# as well.
#
# Nothing that DuckDB does not implement belongs in this list. `get_current_date()` and
# `statement_timestamp()` were once matched here on the reasoning that rewriting an invented
# function costs nothing because such SQL would fail to parse anyway. It does not fail: the
# rewrite replaces the call with a literal, so the query then executes and can score PASS.
# That makes the grader repair the candidate's mistake, which is precisely how a pipeline
# comes to report one accuracy and execute at another. A function DuckDB does not have must
# reach the engine untouched and fail there.
_DATE_FORMS = ("current_date", "today")
_TIME_FORMS = ("current_time", "localtime", "current_localtime", "get_current_time")
# Longer alternatives first: localtimestamp must win over localtime, current_timestamp over
# current_time, and get_current_timestamp over get_current_time, or the shorter one matches
# the prefix and the rest is left dangling.
_NOW = re.compile(
    r"\bcurrent_timestamp\b"
    r"|\bcurrent_localtimestamp\s*\(\s*\)"
    r"|\bcurrent_localtime\s*\(\s*\)"
    r"|\btransaction_timestamp\s*\(\s*\)"
    r"|\bget_current_timestamp\s*\(\s*\)"
    r"|\bget_current_time\s*\(\s*\)"
    r"|\blocaltimestamp\b"
    r"|\blocaltime\b"
    r"|\bcurrent_date\b"
    r"|\bcurrent_time\b"
    r"|\bnow\s*\(\s*\)"
    r"|\btoday\s*\(\s*\)",
    re.I,
)

# Single-argument age(ts) names no clock keyword but reads one: DuckDB defines it as
# age(CURRENT_DATE, ts) — measured, not assumed. It cannot be neutralised by replacing a
# token because there is no token to replace; the anchor has to be injected as a first
# argument, which needs the argument list parsed well enough to count top-level commas.
_AGE = re.compile(r"\bage\s*\(", re.I)

# String literals, quoted identifiers and comments — regions anchored() must not rewrite.
_SKIP = re.compile(
    r"'(?:[^']|'')*'"          # single-quoted string, '' escape
    r"|\"(?:[^\"]|\"\")*\""    # double-quoted identifier
    r"|`[^`]*`"                # backtick identifier
    r"|--[^\n]*"               # line comment
    r"|/\*.*?\*/",             # block comment
    re.S,
)


def _bind(match, anchor):
    name = re.sub(r"[\s()]", "", match.group(0)).lower()
    if name in _DATE_FORMS:
        return f"DATE '{anchor}'"
    if name in _TIME_FORMS:
        return "TIME '00:00:00'"
    return f"TIMESTAMP '{anchor} 00:00:00'"


def _skip_spans(sql):
    """Character ranges that must never be rewritten: string literals, quoted identifiers
    and comments."""
    return [(m.start(), m.end()) for m in _SKIP.finditer(sql)]


def _in_span(pos, spans):
    return any(lo <= pos < hi for lo, hi in spans)


def _bind_age(sql, anchor):
    """Rewrite single-argument `age(x)` to the explicit two-argument form against the
    anchor. Two-argument `age(a, b)` is already explicit and is left alone — its own clock
    keywords, if any, are handled by _NOW.

    Counting top-level commas is what distinguishes the two forms, so the scan tracks
    nesting depth and steps over string literals and comments: `age(strptime(s, '%d,%m'))`
    is one argument even though it contains two commas.
    """
    spans = _skip_spans(sql)
    edits = []
    for m in _AGE.finditer(sql):
        if _in_span(m.start(), spans):
            continue
        depth, comma, i, n = 1, False, m.end(), len(sql)
        while i < n and depth:
            if _in_span(i, spans):
                i += 1
                continue
            ch = sql[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 1:
                comma = True
            i += 1
        if depth == 0 and not comma:
            edits.append(m.end())
    # Right to left, so an injection never invalidates an earlier offset.
    for pos in reversed(edits):
        sql = f"{sql[:pos]}DATE '{anchor}', {sql[pos:]}"
    return sql


def anchored(sql, anchor=None):
    """Bind the current date to the build anchor so a query is evaluated against the date
    the data was generated for, not the date the check happens to run.

    Rewrites CURRENT_DATE / current_date / today() to a DATE literal, and CURRENT_TIMESTAMP
    / now() / localtimestamp / get_current_timestamp() to a TIMESTAMP literal at midnight
    on the anchor. Time-valued forms (CURRENT_TIME, LOCALTIME, get_current_time()) bind to
    midnight. Single-argument age(x), which reads the clock without naming it, becomes
    age(DATE 'anchor', x). Text inside string literals, quoted identifiers and comments is
    left exactly as written.
    """
    if not sql:
        return sql
    a = anchor or build_anchor()
    sql = _bind_age(sql, a)
    out, pos = [], 0
    for skip in _SKIP.finditer(sql):
        out.append(_NOW.sub(lambda m: _bind(m, a), sql[pos:skip.start()]))
        out.append(skip.group(0))
        pos = skip.end()
    out.append(_NOW.sub(lambda m: _bind(m, a), sql[pos:]))
    return "".join(out)


# Period vocabulary, as SQL expressions over CURRENT_DATE. Used to write reference SQL and
# to assert in tests/date_portability.py that each window tracks the anchor.
#
# Bounds are INCLUSIVE on both ends: (lo, hi) means [lo, hi]. A reference filtering a
# TIMESTAMP column writes `>= lo AND < hi + 1 day` for the same window, which is the
# equivalent half-open form. This table is the single definition of every period; no other
# file restates one as a date literal.
Q = "date_trunc('quarter', CURRENT_DATE)"
M = "date_trunc('month', CURRENT_DATE)"
Y = "date_trunc('year', CURRENT_DATE)"

PERIODS = {
    "last_quarter":     (f"{Q} - INTERVAL 3 MONTH", f"{Q} - INTERVAL 1 DAY"),
    "this_quarter":     (f"{Q}", f"{Q} + INTERVAL 3 MONTH - INTERVAL 1 DAY"),
    "next_quarter":     (f"{Q} + INTERVAL 3 MONTH", f"{Q} + INTERVAL 6 MONTH - INTERVAL 1 DAY"),
    "last_month":       (f"{M} - INTERVAL 1 MONTH", f"{M} - INTERVAL 1 DAY"),
    # The first seven days of last month, inclusive: the 1st to the 7th. grading/reference/T30.sql
    # writes the same window half-open (`>= lo AND < lo + INTERVAL 7 DAY`) because
    # dispatched_at is a TIMESTAMP.
    "last_month_week1": (f"{M} - INTERVAL 1 MONTH", f"{M} - INTERVAL 1 MONTH + INTERVAL 6 DAY"),
    "last_year":        (f"{Y} - INTERVAL 1 YEAR", f"{Y} - INTERVAL 1 DAY"),
    "last_year_q3":     (f"{Y} - INTERVAL 1 YEAR + INTERVAL 6 MONTH", f"{Y} - INTERVAL 1 YEAR + INTERVAL 9 MONTH - INTERVAL 1 DAY"),
    "last_year_q1":     (f"{Y} - INTERVAL 1 YEAR", f"{Y} - INTERVAL 1 YEAR + INTERVAL 3 MONTH - INTERVAL 1 DAY"),
    "h1_this_year":     (f"{Y}", f"{Y} + INTERVAL 6 MONTH - INTERVAL 1 DAY"),
    # Rolling six-month windows: the six COMPLETE months before this one, and the six
    # before those. "First half of this year" is not portable — at a January anchor it has
    # not happened yet — so anything comparing half-years uses these instead.
    "last_6m":          (f"{M} - INTERVAL 6 MONTH", f"{M} - INTERVAL 1 DAY"),
    "prior_6m":         (f"{M} - INTERVAL 12 MONTH", f"{M} - INTERVAL 6 MONTH - INTERVAL 1 DAY"),
    "h2_last_year":     (f"{Y} - INTERVAL 6 MONTH", f"{Y} - INTERVAL 1 DAY"),
    "start_of_may":     (f"{Y} + INTERVAL 4 MONTH", None),
    "mid_last_year":    (f"{Y} - INTERVAL 6 MONTH", None),
}

# "this quarter" / "last quarter" as the plan_quarter_code strings the plan tables use.
QCODE_THIS = "year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR"
QCODE_LAST = ("year(CURRENT_DATE - INTERVAL 3 MONTH)::VARCHAR || '-Q' || "
              "quarter(CURRENT_DATE - INTERVAL 3 MONTH)::VARCHAR")


# Questions known NOT to be portable, with the reason. These are PARKED generator defects,
# not excused failures: tests/date_portability.py prints them on every run so the limitation
# stays visible, and any question that becomes non-portable OUTSIDE this set fails the run.
#
# T14/T33 pin a SKU and ask about "next quarter". warehouse/build.py builds supply_forecast from
#   periods = [date(GEN_DATE.year, m, 1) for m in range(1, 13)]
# — only the anchor's calendar year — and gives each sampled SKU 4 RANDOM months out of it.
# So at an October anchor the next quarter (Jan-Mar of the following year) does not exist for
# any SKU, and at other anchors a given SKU usually misses it. Fixing it means always emitting
# the three next-quarter months for every sampled SKU and drawing the sample deterministically
# so a pinned SKU survives a rebuild — a generator change, hence parked.
KNOWN_NON_PORTABLE = {
    "T14": "pinned SKU has no next-quarter forecast at some anchors (generator: supply_forecast periods)",
    "T33": "pinned SKU has no next-quarter forecast at some anchors (generator: supply_forecast periods)",
}
