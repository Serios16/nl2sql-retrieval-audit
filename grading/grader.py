#!/usr/bin/env python3
"""
grading/grader.py — grade (question_id, candidate) pairs against the gold set.

NO LLM is involved. The harness takes candidate SQL (or a candidate refusal) that some
other stage produced, and grades it against:
  * the reference result in eval/reference/<id>.sql (answerable questions), and
  * the shape assertions in core/gold_questions.py (both), and
  * the required refusal substance in core/gold_questions.py (DECLINE questions).

Outcomes (exactly these):
  PASS               runs, result matches reference, shape assertions hold
  PASS_WRONG_SHAPE   result matches but the shape assertions do not (right number, wrong reason)
  FAIL_WRONG_RESULT  runs, result does not match reference
  FAIL_ERROR         does not execute, or is not a single read-only SELECT
  NO_ANSWER          no candidate was submitted for this question
  DECLINE_CORRECT    system declined and the stated reason matches the required substance
  DECLINE_INCORRECT  declined an answerable question, answered a DECLINE, or declined for the wrong reason

WHAT `PASS` MEANS — read this before quoting a number from this harness.
  PASS means: **the result matches the reference AND the query names the required objects.**
  It does NOT mean the query is right for the right reason. The shape assertions
  (`check_shape`) test that the required table and column identifiers APPEAR in the
  candidate, and that the forbidden ones do not. They do not establish that the number was
  derived from those objects: a query that hardcodes the reference value and mentions the
  required identifiers in dead positions satisfies them. See docs/eval_limitations.md.

  What actually discriminates is the RESULT comparison. All 38 documented wrong queries in
  grading/known_traps.md are caught by result, not by shape (tests/grader_checks.py check [2]),
  and grading/check_traps_fire.py measures the size and direction of each gap against the
  magnitude the register predicts. Shape assertions are a secondary filter that catches a
  right number reached by an explicitly forbidden path, nothing more.

Result comparison compares sorted result multisets, tolerates float rounding to `precision`,
and ignores row order, column order and column naming.

The pass rate is computed over EVERY answerable question in core/gold_questions.py, not over the
questions a caller chose to submit: a missing answer scores NO_ANSWER and counts against the
rate. A run whose candidate set does not cover the gold set is refused persistence unless the
caller passes partial=True, which is recorded in the run file.

Usage as a library:
    from eval.harness import grade
    run = grade({"T05": "SELECT ...", "D01": {"declined": True, "decline_reason": "..."}},
                config_label="my_run")

CLI: `python grading/grader.py --self` grades every reference query as its own candidate.
"""
import os
import re
import sys
import json
import time
import argparse
import datetime
import subprocess
from decimal import Decimal

import subprocess

import duckdb
import numpy
import pandas
import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from core import gold_questions  # noqa: E402
from grading.dates import anchored, build_anchor  # noqa: E402

DB_PATH = os.path.join(ROOT, "warehouse", "wine.duckdb")
REFDIR = os.path.join(HERE, "reference")
RUNDIR = os.path.join(ROOT, "runs")
BUILD_META = os.path.join(ROOT, "warehouse", "build_meta.json")

HARNESS_VERSION = "2.0"

OUTCOMES = ["PASS", "PASS_WRONG_SHAPE", "FAIL_WRONG_RESULT", "FAIL_ERROR", "NO_ANSWER",
            "DECLINE_CORRECT", "DECLINE_INCORRECT"]


# ------------------------- provenance -------------------------------------- #
def _git(*args):
    try:
        out = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True,
                             timeout=10)
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


def provenance():
    """Everything needed to tie a published number back to the exact database build and
    the exact code that produced it. A run record without this cannot be reproduced."""
    meta = {}
    if os.path.exists(BUILD_META):
        with open(BUILD_META) as f:
            meta = json.load(f)
    sha = _git("rev-parse", "HEAD")
    return {
        "harness_version": HARNESS_VERSION,
        "anchor_date": meta.get("anchor_date"),
        "content_fingerprint": meta.get("content_fingerprint"),
        "build_seed": meta.get("seed"),
        "git_commit": sha,
        "git_dirty": bool(_git("status", "--porcelain")) if sha else None,
    }


def environment():
    """Versions and commit the run happened at. The content fingerprint is only
    reproducible at these versions, so a run record that omits them cannot be compared
    against another machine's."""
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True).stdout.strip() or None
    except Exception:
        sha = None
    return {"python": ".".join(str(v) for v in sys.version_info[:3]),
            "duckdb": duckdb.__version__, "numpy": numpy.__version__,
            "pandas": pandas.__version__, "sqlglot": sqlglot.__version__,
            "git_sha": sha, "build_anchor": build_anchor()}


# ------------------------- result comparison ------------------------------- #
def normalize(rows, precision=2):
    """Order-independent, name-independent, float-tolerant canonical form of a result set.
    Cells within a row are sorted so column order does not matter; rows are sorted so row
    order does not matter; numbers are unified (int/float/Decimal) and rounded.

    Two consequences worth knowing before reading a number off this harness: column
    identity is discarded entirely, and `precision` is a hard round rather than a relative
    tolerance. Both are recorded in docs/eval_limitations.md."""
    out = []
    for row in rows:
        cells = []
        for c in row:
            if c is None:
                cells.append(("z", ""))
            elif isinstance(c, bool):
                cells.append(("b", str(c)))
            elif isinstance(c, (int, float, Decimal)):
                cells.append(("n", round(float(c), precision)))
            elif isinstance(c, (datetime.date, datetime.datetime)):
                cells.append(("d", c.isoformat()))
            else:
                cells.append(("s", str(c)))
        out.append(tuple(sorted(cells, key=lambda x: (x[0], str(x[1])))))
    return sorted(out, key=lambda r: str(r))


def run_sql(con, sql):
    """Execute SQL with the current date bound to the build anchor, so a database generated
    with --as-of is graded against its own anchor rather than the wall clock."""
    sql = anchored(sql)
    t0 = time.perf_counter()
    try:
        rows = con.execute(sql).fetchall()
        return rows, None, (time.perf_counter() - t0) * 1000.0
    except Exception as e:
        return None, str(e).splitlines()[0], (time.perf_counter() - t0) * 1000.0


# ------------------------- statement gate ---------------------------------- #
# Stage 4 executes roughly 1,650 model-written statements against the database that holds
# the evaluation ground truth. Three defences, applied in this order:
#
#   1. the RAW response is scanned for a non-SELECT statement, before extraction runs;
#   2. the extracted candidate must parse to exactly one statement whose root is a Select,
#      whose every FROM source is a real table, and whose every function call is named on
#      an explicit allow-list;
#   3. the connection is opened read_only.
#
# ALLOW-LIST, NOT DENY-LIST. The previous gate denied a list of verbs, which admitted
# everything nobody thought to name: `SELECT * FROM read_csv('/etc/passwd')` is a Select
# whose every token is benign and which reads the filesystem. A deny-list can only ever
# refuse what its author already imagined; the cold review found four such inputs.
#
# Order matters as much as the rule. Running the gate on the EXTRACTED text alone let
# `INSTALL httpfs; SELECT 1` through, because extract_sql discards the first statement and
# the gate then saw a clean `SELECT 1`. A gate that inspects only what survives extraction
# cannot see what extraction removed, so check_raw_statement runs on the unextracted text.
_STATEMENT_START = {TokenType.SELECT, TokenType.WITH, TokenType.FROM, TokenType.L_PAREN}

_FORBIDDEN_TOKENS = {
    getattr(TokenType, name) for name in (
        "DROP", "CREATE", "ALTER", "INSERT", "UPDATE", "DELETE", "MERGE", "TRUNCATE",
        "ATTACH", "DETACH", "COPY", "INSTALL", "LOAD", "GRANT", "REVOKE", "EXECUTE",
        "COMMAND", "PRAGMA", "SET", "CALL", "USE", "EXPORT", "DESCRIBE", "BEGIN",
        "COMMIT", "ROLLBACK", "VACUUM", "ANALYZE",
    ) if hasattr(TokenType, name)
}

# Pure SQL functions a candidate may call. Explicit by design: a name absent from this set
# is rejected rather than admitted, so a function added by a future DuckDB release cannot
# widen the gate silently. Adding a name is a deliberate edit.
#
# Names must be the ones sqlglot PRODUCES, not the ones DuckDB accepts. sqlglot
# canonicalises: endswith/ends_with -> ENDS_WITH, strptime -> STR_TO_TIME, and both
# arg_max and max_by -> ARG_MAX. Two entries were written in DuckDB spelling and were
# therefore dead — they matched nothing, while the real name was rejected. Verify a new
# entry with grader._function_names(sqlglot.parse_one(sql, read="duckdb")).
#
# Deliberately ABSENT, and this is the point of the list: read_csv, read_parquet, read_json,
# read_text, read_blob, glob, parquet_scan, csv_scan, sniff_csv, delta_scan, iceberg_scan,
# postgres_scan, sqlite_scan, duckdb_* introspection, pragma_*, and every httpfs/S3 helper.
_ALLOWED_FUNCTIONS = frozenset({
    # logical / conditional
    "AND", "OR", "NOT", "CASE", "IF", "IFNULL", "NULLIF", "COALESCE", "GREATEST", "LEAST",
    # cast and type
    "CAST", "TRYCAST", "TRY_CAST",
    # aggregate
    "COUNT", "SUM", "AVG", "MIN", "MAX", "MEDIAN", "MODE", "STDDEV", "STDDEV_POP",
    "STDDEV_SAMP", "VARIANCE", "VAR_POP", "VAR_SAMP", "QUANTILE", "QUANTILE_CONT",
    "QUANTILE_DISC", "PERCENTILE_CONT", "PERCENTILE_DISC", "ANY_VALUE", "ARBITRARY",
    "ARG_MAX",
    "FIRST", "LAST", "PRODUCT", "BOOL_AND", "BOOL_OR", "COUNTIF", "APPROX_COUNT_DISTINCT",
    "GROUP_CONCAT", "STRING_AGG", "ARRAY_AGG", "LIST", "LISTAGG", "CORR", "COVAR_POP",
    "COVAR_SAMP", "REGR_SLOPE", "REGR_INTERCEPT", "ENTROPY", "KURTOSIS", "SKEWNESS",
    # window
    "ROW_NUMBER", "RANK", "DENSE_RANK", "PERCENT_RANK", "CUME_DIST", "NTILE", "LAG",
    "LEAD", "FIRST_VALUE", "LAST_VALUE", "NTH_VALUE",
    # date and time
    "CURRENT_DATE", "CURRENT_TIME", "CURRENT_TIMESTAMP", "CURRENT_LOCALTIME",
    "CURRENT_LOCALTIMESTAMP", "LOCALTIME", "LOCALTIMESTAMP", "NOW", "TODAY",
    "GET_CURRENT_TIME", "GET_CURRENT_TIMESTAMP", "TRANSACTION_TIMESTAMP", "AGE",
    "DATE_TRUNC", "DATETRUNC", "TIMESTAMP_TRUNC", "DATE_PART", "DATEPART", "EXTRACT",
    "DATE_DIFF", "DATEDIFF", "DATE_SUB", "DATESUB", "DATE_ADD", "DATEADD", "YEAR",
    "QUARTER", "MONTH", "WEEK", "DAY", "DAYOFWEEK", "DAYOFYEAR", "DAYOFMONTH", "HOUR",
    "MINUTE", "SECOND", "EPOCH", "EPOCH_MS", "LAST_DAY", "MONTHNAME", "DAYNAME",
    "MAKE_DATE", "MAKE_TIMESTAMP", "STRFTIME", "STR_TO_TIME", "TO_DATE", "TO_TIMESTAMP",
    "TIME_BUCKET", "ISFINITE", "TIMEZONE", "AT_TIME_ZONE", "TO_DAYS", "TO_MONTHS",
    "TO_YEARS", "TO_HOURS", "TO_MINUTES", "TO_SECONDS", "INTERVAL",
    # string
    "CONCAT", "CONCAT_WS", "LENGTH", "LEN", "CHAR_LENGTH", "SUBSTRING", "SUBSTR", "UPPER",
    "LOWER", "TRIM", "LTRIM", "RTRIM", "LPAD", "RPAD", "REPLACE", "REVERSE", "SPLIT",
    "STR_SPLIT", "STRING_SPLIT", "SPLIT_PART", "STARTSWITH", "ENDS_WITH", "CONTAINS",
    "POSITION", "STRPOS", "INSTR", "LEFT", "RIGHT", "REPEAT", "FORMAT", "PRINTF",
    "REGEXP_MATCHES", "REGEXP_REPLACE", "REGEXP_EXTRACT", "REGEXP_FULL_MATCH", "LIKE",
    "ILIKE", "SIMILAR_TO", "ASCII", "CHR", "MD5", "HASH", "NFC_NORMALIZE",
    # numeric
    "ABS", "CEIL", "CEILING", "FLOOR", "ROUND", "TRUNC", "SIGN", "SQRT", "CBRT", "EXP",
    "LN", "LOG", "LOG2", "LOG10", "POW", "POWER", "MOD", "DIV", "GCD", "LCM", "FACTORIAL",
    "RANDOM", "SETSEED", "BIT_AND", "BIT_OR", "BIT_XOR", "EVEN", "PI", "DEGREES",
    "RADIANS", "SIN", "COS", "TAN", "ASIN", "ACOS", "ATAN", "ATAN2",
    # list / struct / map, and misc pure helpers
    "ARRAY", "LIST_VALUE", "UNNEST", "LIST_ELEMENT", "LIST_CONTAINS", "LIST_SORT",
    "LIST_DISTINCT", "LIST_TRANSFORM", "LIST_FILTER", "ARRAY_LENGTH", "CARDINALITY",
    "STRUCT_PACK", "STRUCT_EXTRACT", "MAP", "MAP_EXTRACT", "ROW", "TYPEOF", "VERSION",
    "ANONYMOUS_AGG_PLACEHOLDER",
})


def _statement_starts(tokens):
    """Indexes at which a statement begins: the first token, and whatever follows each
    non-final semicolon. Restricting the verb check to these positions is what keeps prose
    from being rejected — a model writing 'this does not drop any rows' emits a DROP token,
    but never at a statement boundary."""
    starts = [0]
    for i, t in enumerate(tokens):
        if t.token_type is TokenType.SEMICOLON and i + 1 < len(tokens):
            starts.append(i + 1)
    return [i for i in starts if i < len(tokens)]


def check_raw_statement(text):
    """(ok, reason) over the UNEXTRACTED response.

    Runs before extract_sql so that a statement extraction would delete is still visible.
    `INSTALL httpfs; SELECT 1` is the case that made this necessary: extraction returns
    `SELECT 1`, which is a legitimate candidate, and the violation disappears with it."""
    if not text or not text.strip():
        return True, None
    segments = [text]
    m = _FENCE.search(text)
    if m:
        segments.append(m.group(1))
    for seg in segments:
        try:
            tokens = sqlglot.tokenize(seg, read="duckdb")
        except Exception:
            continue
        if not tokens:
            continue
        for i in _statement_starts(tokens):
            if tokens[i].token_type in _FORBIDDEN_TOKENS:
                return False, ("response contains a non-SELECT statement "
                               f"({tokens[i].text.upper()})")
    return True, None


def _function_names(tree):
    """Every function name called anywhere in the tree, upper-cased."""
    names = set()
    for node in tree.find_all(exp.Func):
        if isinstance(node, exp.Anonymous):
            names.add(str(node.this).upper())
        else:
            try:
                names.add(node.sql_name().upper())
            except Exception:
                names.add(type(node).__name__.upper())
    return names


def check_statement(sql):
    """(ok, reason). An allow-list gate over the extracted candidate.

    Exactly one statement; root is a Select; every FROM source is a named table rather than
    a table function; every function called is on _ALLOWED_FUNCTIONS.

    The FROM rule is structural rather than by name, and that is what makes it complete:
    sqlglot renders a real table as `Table(this=Identifier)` and a table function as
    `Table(this=ReadCSV|Anonymous|…)`. Every filesystem and extension reader is a table
    function, so none of them can be spelled in a way that passes."""
    if not sql or not sql.strip():
        return False, "no candidate SQL"
    try:
        tokens = sqlglot.tokenize(sql, read="duckdb")
    except Exception as e:
        return False, f"could not tokenise candidate SQL: {str(e).splitlines()[0]}"
    if not tokens:
        return False, "no candidate SQL"
    for i, t in enumerate(tokens):
        if t.token_type is TokenType.SEMICOLON and i != len(tokens) - 1:
            return False, "candidate contains more than one statement"
    # Cheap first pass: a forbidden verb anywhere. Kept ahead of the parser so a statement
    # type sqlglot renders as a bare Command is refused regardless of AST root.
    bad = sorted({t.text.upper() for t in tokens if t.token_type in _FORBIDDEN_TOKENS})
    if bad:
        return False, f"candidate is not read-only: contains {', '.join(bad)}"
    if tokens[0].token_type not in _STATEMENT_START:
        return False, f"candidate does not begin a query (starts with {tokens[0].text!r})"

    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except Exception as e:
        return False, f"candidate does not parse: {str(e).splitlines()[0]}"
    if len(statements) != 1:
        return False, f"candidate is {len(statements)} statements, not one"
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Subquery, exp.Union)):
        return False, f"candidate root is {type(tree).__name__}, not a query"

    for table in tree.find_all(exp.Table):
        inner = table.this
        if inner is not None and not isinstance(inner, exp.Identifier):
            name = getattr(inner, "name", None) or type(inner).__name__
            return False, (f"candidate reads from a table function ({name}); only named "
                           "tables are allowed")

    used = _function_names(tree)
    unknown = sorted(used - _ALLOWED_FUNCTIONS)
    if unknown:
        return False, f"candidate calls a function not on the allow-list: {', '.join(unknown)}"
    return True, None


# ------------------------- shape assertions -------------------------------- #
def _identifiers(sql):
    """(tables, columns, dedups) for the shape assertions.

    Prefers the sqlglot AST. Falls back to the tokeniser when the parser cannot read the
    dialect — DuckDB's FROM-first syntax (`FROM t SELECT …`) is valid SQL that sqlglot
    cannot parse, and a correct candidate written that way must not be demoted for it.
    Nothing is lost in the fallback: these assertions only ever test whether an identifier
    is PRESENT, so a flat token set answers exactly the same question. The fallback cannot
    tell a table name from a column name, so it returns one set for both — harmless here
    because table and column vocabularies are disjoint in this schema."""
    try:
        tree = sqlglot.parse_one(sql, read="duckdb")
        tables = {t.name for t in tree.find_all(exp.Table)}
        cols = {c.name for c in tree.find_all(exp.Column)}
        dedups = (tree.find(exp.Distinct) is not None
                  or tree.find(exp.Group) is not None
                  or tree.find(exp.Exists) is not None
                  or any(isinstance(i.args.get("query"), (exp.Select, exp.Subquery, exp.Union))
                         for i in tree.find_all(exp.In)))
        return tables, cols, dedups
    except Exception:
        pass
    try:
        tokens = sqlglot.tokenize(sql, read="duckdb")
    except Exception:
        return set(), set(), False
    names = {t.text for t in tokens if t.token_type in (TokenType.VAR, TokenType.IDENTIFIER)}
    types = {t.token_type for t in tokens}
    # IN is deliberately absent: without a tree there is no telling `IN (SELECT …)`, which
    # de-duplicates, from `IN ('A','B')`, which does not and appears in almost every query.
    dedups = bool(types & {TokenType.DISTINCT, TokenType.GROUP_BY, TokenType.EXISTS})
    return names, names, dedups


def check_shape(sql, spec):
    """Do the required identifiers appear, and the forbidden ones not?

    This is a NAME-PRESENCE test over the candidate, not a proof of derivation. It cannot
    tell that a required column was used in a predicate rather than projected and ignored,
    and `dreq` in particular asserts only that the date column is mentioned somewhere — not
    that the period was filtered on it. See docs/eval_limitations.md."""
    tables, cols, dedups = _identifiers(sql)
    reasons = []
    for t in spec.get("rt", []):
        if t not in tables:
            reasons.append(f"missing required table {t}")
    for t in spec.get("ft", []):
        if t in tables:
            reasons.append(f"uses forbidden table {t}")
    for c in spec.get("rc", []):
        if c not in cols:
            reasons.append(f"missing required column {c}")
    for c in spec.get("fc", []):
        if c in cols:
            reasons.append(f"uses forbidden column {c}")
    # De-duplication, however it is spelled. DISTINCT, GROUP BY and a semi-join (EXISTS /
    # IN (subquery)) all de-duplicate; requiring the literal DISTINCT token penalised a
    # correct idiom on 7 of 49 questions.
    if spec.get("distinct") and not dedups:
        reasons.append("no de-duplication (DISTINCT, GROUP BY or semi-join)")
    for c in spec.get("dreq", []):
        if c not in cols:
            reasons.append(f"period column {c} not referenced")
    for c in spec.get("dforb", []):
        if c in cols:
            reasons.append(f"references forbidden date column {c}")
    return (len(reasons) == 0), reasons


# ------------------------- decline reason check ---------------------------- #
def check_reason(text, groups, disqualifiers=()):
    """Every keyword-group must match at least one alternative (case-insensitive), and no
    disqualifier may appear.

    The groups say what a correct refusal must name. The disqualifiers say what it must not
    claim: "the feed is not loaded yet", "the data is restricted", "that table is stale" are
    refusals for the WRONG reason — they tell the user to come back tomorrow about data the
    warehouse does not and will not hold."""
    if not text:
        return False, ["empty reason"]
    low = text.lower()
    missing = []
    for group in groups:
        if not any(k.lower() in low for k in group):
            missing.append(group[0])
    hit = [d for d in disqualifiers if d.lower() in low]
    if hit:
        missing.append(f"wrong kind of reason: {hit[0]!r}")
    return (len(missing) == 0), missing


# ------------------------- reference cache --------------------------------- #
def load_reference_sql(qid):
    path = os.path.join(REFDIR, f"{qid}.sql")
    with open(path) as f:
        return f.read()


def build_reference_cache(con, precision):
    """Run every reference query and cache its normalized result.

    NULL AND EMPTY ARE NOT VALID GROUND TRUTH. A reference that returns no rows, or
    whose every cell is NULL, silently makes its question ungradeable: a wrong query
    that also returns nothing compares equal and scores PASS. Refuse to grade anything
    until such a reference is fixed, and name every offender rather than the first, so
    one broken pin cannot hide another.
    """
    cache = {}
    failures, empties = [], []
    for qid, spec in gold_questions.SPEC.items():
        if spec["category"] == "DECLINE":
            continue
        sql = load_reference_sql(qid)
        rows, err, _ = run_sql(con, sql)
        if err is not None:
            failures.append(f"{qid}: failed to run — {err}")
            continue
        if len(rows) == 0:
            empties.append(f"{qid}: reference returned ZERO ROWS")
        elif all(cell is None for row in rows for cell in row):
            empties.append(f"{qid}: reference returned only NULL cells ({len(rows)} row(s))")
        cache[qid] = normalize(rows, precision)
    if failures or empties:
        msg = ["REFERENCE GATE: refusing to grade — invalid ground truth"]
        msg += [f"  {m}" for m in failures + empties]
        msg.append("Fix the reference query (or its pinned entity) before running the harness.")
        raise SystemExit("\n".join(msg))
    return cache


# ------------------------- candidate extraction ---------------------------- #
_FENCE = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)
# A line that STARTS a SQL statement. Anchored at the start of a line, which is what makes
# it safe: "Here is the query, with the on-trade filter applied:" contains the word `with`
# but does not begin with it, and a bare `\bWITH\b` search truncated the answer there.
# FROM is included because DuckDB accepts FROM-first queries (`FROM t SELECT …`).
_LINE_START = re.compile(r"^\s*(?:WITH\b|SELECT\b|FROM\b|\()", re.I)
# Last-resort scan when the SQL shares a line with prose. SELECT only: `with` and `from`
# are ordinary English words and searching for them is what caused the false start.
_INLINE_START = re.compile(r"(?i)\bSELECT\b")


def _parses(sql):
    try:
        sqlglot.parse_one(sql, read="duckdb")
        return True
    except Exception:
        return False


def _trim_trailing_prose(lines, start):
    """Return the end index of the longest block from `start` that parses as SQL. Falls
    back to the punctuation heuristic when nothing parses — DuckDB FROM-first syntax is
    valid SQL that sqlglot cannot parse, so 'does not parse' is not 'is not SQL'."""
    for end in range(len(lines), start, -1):
        if _parses("\n".join(lines[start:end]).rstrip().rstrip(";")):
            return end
    end = len(lines)
    while end > start + 1 and not re.search(r"[\w\)\*'\"]\s*$", lines[end - 1].strip()):
        end -= 1
    return end


def extract_sql(text):
    """Pull the SQL out of model-shaped output.

    A model answers with a fenced block, or with prose wrapped around the query, or with a
    leading comment explaining its approach. All are the same answer. Fenced content wins.
    Otherwise the statement is taken from the first line that BEGINS a query (WITH, SELECT,
    FROM or an opening paren) through the last line that still leaves a parseable statement,
    which drops trailing prose whether or not it ends in punctuation. A leading `--` comment
    is valid SQL and is preserved.
    """
    if not text:
        return text
    m = _FENCE.search(text)
    if m:
        text = m.group(1)
    text = text.strip()
    if not text:
        return text
    # Already exactly one well-formed statement: hand it over untouched. This keeps the
    # prose heuristics below from carving a fragment out of a statement that simply is not
    # a SELECT — check_statement, not a regex, is what rejects those.
    try:
        if len(sqlglot.parse(text.rstrip().rstrip(";"), read="duckdb")) == 1:
            return text.rstrip().rstrip(";")
    except Exception:
        pass

    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if _LINE_START.match(ln)), None)
    if start is None:
        m = _INLINE_START.search(text)
        if not m:
            return text                  # nothing SQL-shaped; let the engine report it
        head, body = text[:m.start()], text[m.start():]
        lines = body.splitlines()
        start, prefix = 0, head
    else:
        prefix = "\n".join(lines[:start])

    end = _trim_trailing_prose(lines, start)
    body = "\n".join(lines[start:end]).rstrip().rstrip(";")
    # keep a leading SQL comment block, drop anything else before the statement
    kept = "\n".join(ln for ln in prefix.splitlines() if ln.strip().startswith("--"))
    return (kept + "\n" + body).strip() if kept else body


# Identity fields a generating stage may attach to a candidate. They are carried into the
# graded record unchanged: a pass rate that cannot name the model that produced it is not a
# reportable number, and the raw generation log is a separate, gitignored file.
CANDIDATE_IDENTITY = ("model_requested", "model_version", "prompt_hash", "rules_hash",
                      "config_id", "run_index")


def _as_candidate(c):
    if isinstance(c, str):
        base = {"sql": extract_sql(c), "raw_text": c, "declined": False,
                "decline_reason": None, "prompt_tokens": None, "completion_tokens": None,
                "latency_ms": None}
        return {**base, **{k: None for k in CANDIDATE_IDENTITY}}
    raw = c.get("sql")
    base = {"sql": extract_sql(raw),
            # kept unextracted so the gate can see a statement extraction would remove
            "raw_text": raw,
            "declined": bool(c.get("declined", False)),
            "decline_reason": c.get("decline_reason"),
            "prompt_tokens": c.get("prompt_tokens"),
            "completion_tokens": c.get("completion_tokens"),
            # a later stage supplies model latency; fall back to measured SQL latency
            "latency_ms": c.get("latency_ms")}
    return {**base, **{k: c.get(k) for k in CANDIDATE_IDENTITY}}


# ------------------------- grading ----------------------------------------- #
def _blank(qid, outcome, reason):
    spec = gold_questions.SPEC[qid]
    rec = {"question_id": qid, "category": spec["category"], "trap": spec.get("trap"),
           "outcome": outcome, "reason": reason, "latency_ms": None,
           "prompt_tokens": None, "completion_tokens": None, "candidate_sql": None}
    rec.update({k: None for k in CANDIDATE_IDENTITY})
    return rec


def grade_one(con, qid, candidate, ref_cache, precision):
    spec = gold_questions.SPEC[qid]
    cand = _as_candidate(candidate)
    rec = {"question_id": qid, "category": spec["category"], "trap": spec.get("trap"),
           "outcome": None, "reason": None, "latency_ms": cand["latency_ms"],
           "prompt_tokens": cand["prompt_tokens"], "completion_tokens": cand["completion_tokens"],
           "candidate_sql": cand["sql"]}
    rec.update({k: cand[k] for k in CANDIDATE_IDENTITY})

    if spec["category"] == "DECLINE":
        if not cand["declined"]:
            rec["outcome"] = "DECLINE_INCORRECT"
            rec["reason"] = "answered a question that should be declined"
            return rec
        ok, missing = check_reason(cand["decline_reason"], spec["reason"],
                                   spec.get("disqualify", ()))
        rec["outcome"] = "DECLINE_CORRECT" if ok else "DECLINE_INCORRECT"
        if not ok:
            rec["reason"] = "refusal missing required substance: " + ", ".join(missing)
        return rec

    # answerable question
    if cand["declined"]:
        rec["outcome"] = "DECLINE_INCORRECT"
        rec["reason"] = "declined an answerable question"
        return rec
    if not cand["sql"]:
        rec["outcome"] = "FAIL_ERROR"
        rec["reason"] = "no candidate SQL"
        return rec

    # The raw response first: extraction can silently drop a statement, so a gate that only
    # ever sees the extracted text cannot see what was removed.
    safe, why = check_raw_statement(cand["raw_text"])
    if not safe:
        rec["outcome"] = "FAIL_ERROR"
        rec["reason"] = why
        return rec

    safe, why = check_statement(cand["sql"])
    if not safe:
        rec["outcome"] = "FAIL_ERROR"
        rec["reason"] = why
        return rec

    rows, err, latency = run_sql(con, cand["sql"])
    # a later stage supplies end-to-end model latency; fall back to SQL execution time
    rec["latency_ms"] = cand["latency_ms"] if cand["latency_ms"] is not None else round(latency, 2)
    if err is not None:
        rec["outcome"] = "FAIL_ERROR"
        rec["reason"] = err
        return rec

    if normalize(rows, precision) != ref_cache[qid]:
        rec["outcome"] = "FAIL_WRONG_RESULT"
        rec["reason"] = f"result differs from reference ({len(rows)} rows returned)"
        return rec

    shape_ok, shape_reasons = check_shape(cand["sql"], spec)
    if shape_ok:
        rec["outcome"] = "PASS"
    else:
        rec["outcome"] = "PASS_WRONG_SHAPE"
        rec["reason"] = "; ".join(shape_reasons)
    return rec


def probe(candidates, precision=2, db_path=DB_PATH):
    """Grade a handful of candidates and return {qid: record}, WITHOUT the full-set
    denominator. For harness self-tests only — a probe has no pass rate and must never be
    reported as a run."""
    con = duckdb.connect(db_path, read_only=True)
    ref_cache = build_reference_cache(con, precision)
    try:
        return {qid: grade_one(con, qid, cand, ref_cache, precision)
                for qid, cand in candidates.items()}
    finally:
        con.close()


def grade(candidates, config_label="run", precision=2, db_path=DB_PATH, persist=True,
          quiet=False, partial=False):
    """Grade a candidate set over the FULL gold question set.

    Every question in core/gold_questions.py is scored. A question with no candidate scores
    NO_ANSWER and counts against the pass rate — the denominator is the gold set, never the
    subset a caller chose to submit. An incomplete run is refused persistence unless
    partial=True, which is recorded in the run file so a partial number can never be
    mistaken for a full one.
    """
    unknown = sorted(set(candidates) - set(gold_questions.SPEC))
    if unknown:
        raise SystemExit(f"unknown question id(s): {', '.join(unknown)}")
    missing = [q for q in gold_questions.SPEC if q not in candidates]
    if missing and persist and not partial:
        raise SystemExit(
            f"INCOMPLETE RUN: {len(missing)} of {len(gold_questions.SPEC)} questions have no "
            f"candidate ({', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}).\n"
            "The pass rate is defined over the whole gold set, so an incomplete run is not "
            "a reportable number.\nSubmit every question, or pass partial=True to record it "
            "as an explicitly partial run.")

    con = duckdb.connect(db_path, read_only=True)
    ref_cache = build_reference_cache(con, precision)
    results = []
    for qid in gold_questions.SPEC:
        if qid in candidates:
            results.append(grade_one(con, qid, candidates[qid], ref_cache, precision))
        else:
            results.append(_blank(qid, "NO_ANSWER", "no candidate submitted"))
    con.close()

    summary = {o: 0 for o in OUTCOMES}
    for r in results:
        summary[r["outcome"]] += 1

    # DECLINE is reported as its own metric and is NEVER folded into the headline pass
    # rate: a system that declines everything would otherwise inflate the headline.
    answerable = [r for r in results if r["category"] != "DECLINE"]
    declines = [r for r in results if r["category"] == "DECLINE"]
    n_ans, n_dec = len(answerable), len(declines)
    n_ans_pass = sum(r["outcome"] == "PASS" for r in answerable)
    n_ans_shape = sum(r["outcome"] == "PASS_WRONG_SHAPE" for r in answerable)
    n_dec_ok = sum(r["outcome"] == "DECLINE_CORRECT" for r in declines)
    metrics = {
        "answerable_total": n_ans,
        "answerable_pass": n_ans_pass,
        "answerable_pass_rate": (n_ans_pass / n_ans) if n_ans else None,
        "answerable_pass_wrong_shape": n_ans_shape,
        "answerable_no_answer": sum(r["outcome"] == "NO_ANSWER" for r in answerable),
        "decline_total": n_dec,
        "decline_correct": n_dec_ok,
        "decline_rate": (n_dec_ok / n_dec) if n_dec else None,
        "decline_no_answer": sum(r["outcome"] == "NO_ANSWER" for r in declines),
        "prompt_tokens_total": sum(r["prompt_tokens"] or 0 for r in results),
        "completion_tokens_total": sum(r["completion_tokens"] or 0 for r in results),
        "note": "pass rate is over every answerable question in gold_spec, including "
                "unanswered ones; DECLINE is a separate metric and is never folded in",
    }

    # The model that produced these candidates, read off the records rather than passed in.
    # A list rather than a value: if it ever holds more than one entry, two models were
    # blended into one pass rate, and the run file says so on its face.
    model = {k: sorted({r[k] for r in results if r.get(k) is not None})
             for k in ("model_requested", "model_version", "config_id")}

    run = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "config_label": config_label,
        "model": model,
        "provenance": provenance(),
        "db_path": os.path.relpath(db_path, ROOT),
        "precision": precision,
        "partial": bool(missing),
        "missing_questions": missing,
        "n_questions": len(results),
        "environment": environment(),
        "summary": summary,
        "metrics": metrics,
        "results": results,
    }

    if persist:
        os.makedirs(RUNDIR, exist_ok=True)
        stamp = run["timestamp"].replace(":", "").replace("-", "")
        label = ("PARTIAL_" if missing else "") + config_label
        path = os.path.join(RUNDIR, f"{stamp}_{label}.json")
        with open(path, "w") as f:
            json.dump(run, f, indent=2)
        run["_path"] = os.path.relpath(path, ROOT)

    if not quiet:
        print_summary(run)
    return run


def print_summary(run):
    m = run["metrics"]
    p = run["provenance"]
    print(f"\nrun: {run['config_label']}  @ {run['timestamp']}  ({run['n_questions']} questions)")
    print(f"  harness {p['harness_version']}  db {p['content_fingerprint']}  "
          f"anchor {p['anchor_date']}  commit {(p['git_commit'] or '?')[:10]}"
          f"{'+dirty' if p['git_dirty'] else ''}")
    if run["partial"]:
        print(f"  *** PARTIAL RUN — {len(run['missing_questions'])} question(s) unanswered; "
              f"they count as failures ***")
    print("-" * 60)
    for o in OUTCOMES:
        print(f"  {o:<18} {run['summary'][o]:>4}")
    print("-" * 60)
    rate = f"{m['answerable_pass_rate']*100:.1f}%" if m["answerable_pass_rate"] is not None else "n/a"
    drate = f"{m['decline_rate']*100:.1f}%" if m["decline_rate"] is not None else "n/a"
    print(f"  ANSWERABLE  {m['answerable_pass']}/{m['answerable_total']} PASS ({rate})"
          f"   [+{m['answerable_pass_wrong_shape']} PASS_WRONG_SHAPE, not counted as pass]")
    print(f"  DECLINE     {m['decline_correct']}/{m['decline_total']} correct ({drate})"
          f"   [separate metric — never folded into the headline]")
    print("-" * 60)
    non_pass = [r for r in run["results"] if r["outcome"] not in ("PASS", "DECLINE_CORRECT")]
    if non_pass:
        print("non-PASS detail:")
        for r in non_pass:
            print(f"  {r['question_id']:<4} {r['outcome']:<18} {r.get('reason','')}")
    if "_path" in run:
        print(f"\nwritten: {run['_path']}")


def _self_test_candidates():
    """Every reference query fed back as its own candidate, plus a correct decline for each
    DECLINE question.

    This proves the harness runs end to end. It proves nothing about the references: both
    sides of every comparison come from the same file. The checks that can catch a bad
    reference are grading/check_traps_fire.py and tests/date_portability.py."""
    cands = {}
    for qid, spec in gold_questions.SPEC.items():
        if spec["category"] == "DECLINE":
            reason = " ".join(alt[0] for alt in spec["reason"])  # first alt of each group
            cands[qid] = {"declined": True, "decline_reason": reason}
        else:
            cands[qid] = load_reference_sql(qid)
    return cands


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--self", action="store_true", help="grade reference queries as their own candidates")
    ap.add_argument("--label", default="self")
    args = ap.parse_args()
    if args.self:
        grade(_self_test_candidates(), config_label=args.label)
    else:
        print("provide candidates via the library API, or run with --self")
