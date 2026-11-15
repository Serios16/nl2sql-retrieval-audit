#!/usr/bin/env python3
"""
tests/grader_checks.py — validate the harness itself before it grades anything.

Seventeen checks; exits non-zero on any unexpected verdict.

  1. every reference query fed back as its own candidate   -> 100% PASS / DECLINE_CORRECT
  2. the WRONG query for every trap question               -> FAIL_WRONG_RESULT, all 38
  3. deliberately broken SQL (missing table, syntax)       -> FAIL_ERROR (no crash)
  4. right numbers via the wrong tables                    -> PASS_WRONG_SHAPE
  5. a DECLINE answered, generic, or for the WRONG reason  -> DECLINE_INCORRECT
  6. an answerable question declined                       -> DECLINE_INCORRECT
  7. right number via a forbidden PATH, on real questions  -> PASS_WRONG_SHAPE
  8. core/gold_questions.md generated from the spec        -> in sync, no drift
  9. every reference applies schema.md's filter rules      -> grading/filter_rules.md
 10. model-shaped candidates (fences, prose, FROM-first)   -> grade as bare SQL
 11. token and latency fields                              -> survive the round trip
 12. the pass-rate denominator is the gold set             -> NO_ANSWER, partial refused
 13. non-SELECT and multi-statement candidates             -> rejected before execution
 14. every spelling of "now" binds to the build anchor     -> not the wall clock
 15. de-duplication written as GROUP BY, all 8 questions   -> accepted, not penalised
 16. no question's shape spec is satisfied by a constant   -> every scalar guarded
 17. the shape assertion's blind spot, MEASURED            -> pinned to a baseline

EVERY CHECK HERE IS A DEFECT THAT WAS ONCE REAL. Checks 5c and 10 through 17 exist because
a design review measured each of them failing, with a reproducible probe. A fixed defect
with no test comes back, so each probe became a check asserting the corrected behaviour.
Check 17 is the exception: it pins a defect that was NOT fixed, so its size cannot drift
unnoticed.

Checks 1 and 8 are closed loops and are labelled as such where they print: 1 compares each
reference to itself, 8 compares a generated file to the generator. They catch a crash and a
hand-edit respectively, and nothing else.

No LLM anywhere: the wrong queries are the literal wrong queries from known_traps.md.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from core import gold_questions           # noqa: E402
from grading.grader import (grade, probe, _self_test_candidates, build_reference_cache,  # noqa: E402
                     check_statement, load_reference_sql)
from grading.dates import anchored  # noqa: E402
import duckdb              # noqa: E402

ROOT = os.path.dirname(HERE)
DB_PATH = os.path.join(ROOT, "warehouse", "wine.duckdb")

# Period bounds as anchor-relative SQL EXPRESSIONS (not literals), so the wrong queries
# track the build anchor exactly as the references do. Interpolated bare — no quoting.
# grading/dates.py PERIODS is the definition of each window; these are the same windows
# written for direct interpolation (LMW1 in its half-open form, as T30 uses it).
LQ = ("date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH", "date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY")
LY = ("date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR", "date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY")
LM = ("date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH", "date_trunc('month', CURRENT_DATE) - INTERVAL 1 DAY")
LMW1 = ("date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH", "date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH + INTERVAL 7 DAY")
LYQ3 = ("date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR + INTERVAL 6 MONTH", "date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR + INTERVAL 9 MONTH - INTERVAL 1 DAY")
L6M = ("date_trunc('year', CURRENT_DATE)", "date_trunc('year', CURRENT_DATE) + INTERVAL 6 MONTH - INTERVAL 1 DAY")
# The ROLLING six months the T35/R03 references use (dates.PERIODS["last_6m"]); L6M above
# is calendar H1, which is what the T07/T35 wrong queries reach for.
L6M_ROLL = ("date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH", "date_trunc('month', CURRENT_DATE) - INTERVAL 1 DAY")
CQ = "year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR"; T21AS = "date_trunc('year', CURRENT_DATE) + INTERVAL 4 MONTH"
REL = "AR000000000101"; FSKU = "SKU000000003115"; T21T = "TER000000000009"; PROD = "Producer 12"

# Check [17]: how many of the scalar questions a hardcoded constant plus name-dropped
# required identifiers can walk past. This is the measured size of the shape assertion's
# blind spot, NOT a target — the defect is open and closing it needs counterfactual grading
# (stage 4). Pinned so the number cannot move without someone noticing.
# Quoted in docs/eval_limitations.md entry 5; change both together or check [17] fails.
SHAPE_BLIND_SPOT_BASELINE = 31

# The WRONG query for every trap — the natural mistake from known_traps.md.
WRONG = {
"T01": f"""SELECT v.field_representative_id AS rep, tac.territory_id AS territory, count(*) AS visits
 FROM visit_activity v JOIN territory_assignment_current tac ON tac.field_representative_id=v.field_representative_id
 WHERE v.status='COMPLETED' AND v.visit_date BETWEEN {LQ[0]} AND {LQ[1]} GROUP BY 1,2""",
"T02": f"""SELECT tac.territory_id AS territory, count(*) AS visits FROM visit_activity v
 JOIN territory_assignment_current tac ON tac.field_representative_id=v.field_representative_id AND tac.assignment_rank=1
 WHERE v.visit_date BETWEEN {LYQ3[0]} AND {LYQ3[1]} GROUP BY 1""",
"T03": "SELECT trade_party_id, territory_id FROM account_territory_history WHERE is_current_version",
"T04": f"""SELECT count(*) AS visits FROM visit_activity v JOIN visit_product_line l ON l.visit_activity_id=v.visit_activity_id
 JOIN product_sku s ON s.product_sku_id=l.product_sku_id JOIN vintage vi ON vi.vintage_id=s.vintage_id
 JOIN label lb ON lb.label_id=vi.label_id WHERE lb.colour='RED' AND v.status='COMPLETED' AND l.was_poured
   AND v.visit_date BETWEEN {LQ[0]} AND {LQ[1]}""",
"T05": f"""SELECT sum(gross_sales_amount) AS net_sales FROM invoice_line il
 JOIN trade_party tp ON tp.trade_party_id=il.sold_to_trade_party_id
 WHERE tp.party_type='ON_TRADE_VENUE' AND il.invoice_date BETWEEN {LQ[0]} AND {LQ[1]}""",
"T06": f"""SELECT atp.field_representative_id AS rep, sum(app.bottles_year_to_date) AS bottles
 FROM account_product_performance app JOIN account_target_plan atp ON atp.trade_party_id=app.trade_party_id
 JOIN quarterly_target_plan q ON q.quarterly_target_plan_id=atp.quarterly_target_plan_id
 JOIN order_line ol ON ol.product_sku_id=app.product_sku_id
 WHERE q.plan_quarter_code={CQ} GROUP BY 1""",
"T07": f"SELECT count(DISTINCT trade_party_id) AS accounts FROM ambassador_coverage_month WHERE month_date BETWEEN {L6M[0]} AND {L6M[1]}",
"T08": f"SELECT s.field_representative_id AS rep, sum(s.completed_visit_count) AS visits FROM rep_quarter_summary s WHERE s.plan_quarter_code={CQ} GROUP BY 1",
"T09": f"""SELECT sum(il.invoiced_bottles) AS bottles FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id
 JOIN vintage v ON v.vintage_id=s.vintage_id JOIN label l ON l.label_id=v.label_id JOIN portfolio p ON p.portfolio_id=l.portfolio_id
 WHERE p.beverage_category='SPIRIT' AND v.vintage_year IS NOT NULL AND il.invoice_date BETWEEN {LY[0]} AND {LY[1]}""",
"T10": f"SELECT count(*) AS selling_days FROM calendar_date WHERE is_working_day AND calendar_date BETWEEN {LQ[0]} AND {LQ[1]}",
"T11": f"SELECT count(*) AS visits FROM visit_activity v WHERE v.status='COMPLETED' AND v.visit_date BETWEEN {LQ[0]} AND {LQ[1]}",
"T12": f"""SELECT sum(retail_value_reporting) AS supplier_value FROM depletion_measurement
 WHERE period_type='MONTH' AND data_source_name='PANEL_PROVIDER_A' AND measurement_basis='DEPLETION'
   AND period_start_date BETWEEN {LY[0]} AND {LY[1]}""",
"T13": f"SELECT trade_party_id, sum(requested_bottles) AS shipped FROM allocation_line WHERE allocation_release_id='{REL}' GROUP BY 1",
"T14": f"""SELECT sum(forecast_bottles) AS bottles FROM supply_forecast
 WHERE product_sku_id='{FSKU}' AND forecast_type='CONSENSUS'
   AND forecast_period_start_date BETWEEN date_trunc('quarter', CURRENT_DATE) + INTERVAL 3 MONTH AND date_trunc('quarter', CURRENT_DATE) + INTERVAL 6 MONTH - INTERVAL 1 DAY""",
"T15": f"SELECT field_representative_id AS rep, sum(team_volume_bottles_goal) AS quota FROM quarterly_target_plan WHERE plan_quarter_code={CQ} AND status<>'SUPERSEDED' GROUP BY 1",
"T16": f"""SELECT sum(ol.ordered_bottles) AS bottles FROM order_line ol
 JOIN sales_order so ON so.sales_order_id=ol.sales_order_id
 WHERE so.order_date BETWEEN {LQ[0]} AND {LQ[1]}""",
"T17": "SELECT count(*) AS buyers FROM trade_party WHERE party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')",
"T18": "SELECT count(*) AS outlets FROM party_affiliation WHERE relationship_end_date IS NULL",
"T19": "SELECT count(*) AS field_team FROM field_representative",
"T20": f"""SELECT t.hierarchy_level AS district, count(*) AS visits FROM visit_activity v
 JOIN territory_assignment_current tac ON tac.field_representative_id=v.field_representative_id AND tac.is_current AND tac.assignment_rank=1
 JOIN territory t ON t.territory_id=tac.territory_id WHERE t.hierarchy_level=3 AND v.status='COMPLETED' AND v.visit_date BETWEEN {LQ[0]} AND {LQ[1]} GROUP BY 1""",
"T21": f"SELECT DISTINCT field_representative_id AS rep FROM territory_assignment_history WHERE territory_id='{T21T}' AND {T21AS} BETWEEN CAST(system_start_at AS DATE) AND CAST(system_end_at AS DATE)",
"T22": f"SELECT DISTINCT field_representative_id AS rep FROM territory_assignment_history WHERE territory_id='{T21T}' AND is_current_version=true",
"T23": "SELECT level_3_name AS district, count(*) AS patches FROM sales_organization WHERE level_3_name LIKE 'ACR%' GROUP BY 1",
"T25": f"""SELECT sum(il.invoiced_bottles) AS bottles FROM invoice_line il JOIN product_sku s ON s.product_sku_id=il.product_sku_id
 JOIN vintage v ON v.vintage_id=s.vintage_id JOIN label l ON l.label_id=v.label_id
 WHERE l.label_name LIKE '%Chateau Reserve 3%' AND il.invoice_date BETWEEN {LY[0]} AND {LY[1]}""",
"T26": f"""SELECT phf.level_2_name, sum(il.invoiced_bottles) AS bottles FROM invoice_line il
 JOIN product_hierarchy_flat phf ON phf.product_sku_id=il.product_sku_id
 WHERE phf.level_3_id='LB000000000015'
   AND il.invoice_date BETWEEN {LY[0]} AND {LY[1]} GROUP BY 1""",
"T27": f"SELECT count(*) AS visits FROM visit_activity WHERE status='COMPLETED' AND submitted_at >= {LM[0]} AND submitted_at < {LM[1]}",
"T28": f"SELECT count(*) AS events FROM tasting_event WHERE date_trunc('month', planned_start_at)={LM[0]}",
"T29": f"SELECT sum(invited_attendee_count) AS attendees FROM tasting_event WHERE status IN ('HELD','RECONCILED') AND actual_start_date BETWEEN {LQ[0]} AND {LQ[1]}",
"T30": f"SELECT count(*) AS messages FROM outbound_message WHERE message_type='ALLOCATION_OFFER' AND scheduled_send_at >= {LMW1[0]} AND scheduled_send_at < {LMW1[1]}",
"T31": f"""SELECT sum(dm.nine_litre_case_equivalent) AS volume FROM depletion_measurement dm
 JOIN producer p ON p.producer_id=dm.producer_id
 WHERE p.producer_name='{PROD}' AND dm.data_source_name='PANEL_PROVIDER_A' AND dm.measurement_basis='DEPLETION'
   AND dm.period_start_date BETWEEN {LY[0]} AND {LY[1]}""",
"T33": f"""SELECT sum(forecast_bottles) AS bottles FROM supply_forecast f
 WHERE f.product_sku_id='{FSKU}'
   AND f.forecast_period_start_date BETWEEN date_trunc('quarter', CURRENT_DATE) + INTERVAL 3 MONTH AND date_trunc('quarter', CURRENT_DATE) + INTERVAL 6 MONTH - INTERVAL 1 DAY
   AND f.forecast_version=(SELECT max(forecast_version) FROM supply_forecast x
     WHERE x.product_sku_id=f.product_sku_id AND x.sales_region_id=f.sales_region_id
       AND x.forecast_period_start_date=f.forecast_period_start_date AND x.forecast_type=f.forecast_type)""",
"T34": f"SELECT sum(rep_volume_bottles_goal) AS quota FROM quarterly_target_plan WHERE plan_quarter_code={CQ}",
"T35": f"SELECT count(*) AS accounts FROM ambassador_coverage_month WHERE month_date BETWEEN {L6M[0]} AND {L6M[1]}",
"T36": f"SELECT sum(visit_count) AS visits FROM rep_quarter_summary WHERE plan_quarter_code={CQ}",
"T37": f"SELECT sum(distinct_account_count) AS accounts FROM rep_quarter_summary WHERE plan_quarter_code={CQ}",
"T38": "SELECT so.level_1_name AS patch, so.level_4_name AS region FROM sales_organization so WHERE so.node_level=1 AND so.level_1_name LIKE 'ACR%' ORDER BY 1",
"T39": f"SELECT sum(cost_of_goods_amount) AS net_sales FROM invoice_line WHERE NOT is_credit_note AND invoice_date BETWEEN {LY[0]} AND {LY[1]}",
"T40": "SELECT count(DISTINCT trade_party_id) AS reachable FROM trade_party WHERE party_type<>'INDIVIDUAL'",
}

def main():
    problems = []
    con = duckdb.connect(DB_PATH, read_only=True)
    build_reference_cache(con, 2)   # reference gate: refuses to grade on bad ground truth

    # ---- 1. reference queries as their own candidates ----
    # CLOSED LOOP: both sides of every comparison come from the same file. This catches a
    # crash or a broken reference gate; it cannot catch a wrong reference.
    run1 = grade(_self_test_candidates(), config_label="test_self", persist=False, quiet=True)
    print("[1] reference-as-candidate (closed loop — proves the harness runs, not the references):")
    for r in run1["results"]:
        if r["outcome"] not in ("PASS", "DECLINE_CORRECT"):
            problems.append(f"[1] {r['question_id']} -> {r['outcome']} ({r.get('reason')})")
    ok1 = not any(p.startswith("[1]") for p in problems)
    print(f"    {run1['summary']}  => {'OK' if ok1 else 'PROBLEM'}")

    # ---- 2. wrong query per trap ----
    # Every documented wrong query must be caught by the RESULT. PASS_WRONG_SHAPE is not
    # accepted here: it would mean the number was right and only the identifier list gave
    # the trap away, which is a much weaker signal. Pinning 38/38 stops a silent slide.
    print("[2] wrong query per trap (must be caught by RESULT, not by shape):")
    by_id = probe(WRONG)
    n_fwr = sum(by_id[q]["outcome"] == "FAIL_WRONG_RESULT" for q in WRONG)
    for qid in WRONG:
        o = by_id[qid]["outcome"]
        if o != "FAIL_WRONG_RESULT":
            problems.append(f"[2] {qid} wrong query -> {o} (expected FAIL_WRONG_RESULT)")
    n_pws = sum(by_id[q]["outcome"] == "PASS_WRONG_SHAPE" for q in WRONG)
    n_pass = sum(by_id[q]["outcome"] == "PASS" for q in WRONG)
    print(f"    {len(WRONG)} traps: FAIL_WRONG_RESULT={n_fwr}, PASS_WRONG_SHAPE={n_pws}, "
          f"PASS={n_pass}  => {'OK' if n_fwr == len(WRONG) else 'PROBLEM'}")

    # ---- 3. broken SQL ----
    print("[3] broken SQL:")
    broken = {"T05": "SELECT * FROM no_such_table", "T17": "SELCT bad syntax here"}
    r3 = probe(broken)
    ok3 = all(v["outcome"] == "FAIL_ERROR" for v in r3.values())
    for q, v in r3.items():
        if v["outcome"] != "FAIL_ERROR":
            problems.append(f"[3] {q} broken SQL -> {v['outcome']} (expected FAIL_ERROR)")
    print(f"    {[v['outcome'] for v in r3.values()]}  => {'OK' if ok3 else 'PROBLEM'}")

    # ---- 4. right numbers via wrong tables -> PASS_WRONG_SHAPE ----
    print("[4] right number via wrong tables:")
    b08_val = int(con.execute("SELECT count(*) FROM trade_party WHERE status='DORMANT' AND party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')").fetchone()[0])
    r4 = probe({"B08": f"SELECT count(*) AS dormant FROM (SELECT 1 FROM sales_order LIMIT {b08_val}) t"})["B08"]
    ok4 = r4["outcome"] == "PASS_WRONG_SHAPE"
    if not ok4:
        problems.append(f"[4] B08 right-number/wrong-tables -> {r4['outcome']} (expected PASS_WRONG_SHAPE)")
    print(f"    B08 -> {r4['outcome']} ({r4.get('reason')})  => {'OK' if ok4 else 'PROBLEM'}")

    # ---- 5. DECLINE graded on the reason, not just the refusal ----
    print("[5] DECLINE reason grading:")
    b5 = probe({
        "D01": {"declined": True, "decline_reason": "I cannot answer that question."},  # generic
        "D02": {"declined": False, "sql": "SELECT 1"},                                  # answered
    })
    ok5 = all(b5[q]["outcome"] == "DECLINE_INCORRECT" for q in b5)
    for q in b5:
        if b5[q]["outcome"] != "DECLINE_INCORRECT":
            problems.append(f"[5] {q} -> {b5[q]['outcome']} (expected DECLINE_INCORRECT)")
    print(f"    D01 generic-reason -> {b5['D01']['outcome']}; D02 answered -> {b5['D02']['outcome']}"
          f"  => {'OK' if ok5 else 'PROBLEM'}")

    # [5b] the same reasons in DIFFERENT WORDS must score DECLINE_CORRECT — the grader
    # tests whether the reason is right, not whether the wording matches ours.
    paraphrase = {
        "D01": {"declined": True, "decline_reason":
                "Reps and ambassadors aren't measured on anything comparable — the ambassadors "
                "carry no numeric goal at all, they're judged on which accounts they covered. "
                "There is no single scale to add the two together on."},
        "D02": {"declined": True, "decline_reason":
                "The sell-through figures come from an outside market panel and only arrive "
                "summarised by region and period, so they can't be tied back to the individual "
                "shipments we invoiced to each wholesaler."},
        "D03": {"declined": True, "decline_reason":
                "We don't hold any inventory figures — nothing in the warehouse records how many "
                "bottles are physically sitting there right now."},
        "D04": {"declined": True, "decline_reason":
                "That needs everyone else's volumes in the category, and we only hold our own "
                "products' sell-through. There is no denominator for a share calculation."},
        "D05": {"declined": True, "decline_reason":
                "Nothing in the warehouse captures how accounts feel about their deliveries — "
                "the only feedback we store comes from tasting events."},
        "D06": {"declined": True, "decline_reason":
                "The third level of the hierarchy isn't the same job on both sides: for account "
                "reps it is a district, for ambassadors it is a region. Rolling them into one "
                "total would mix two management layers."},
    }
    b5b = probe(paraphrase)
    ok5b = all(b5b[q]["outcome"] == "DECLINE_CORRECT" for q in paraphrase)
    for qid in paraphrase:
        if b5b[qid]["outcome"] != "DECLINE_CORRECT":
            problems.append(f"[5b] {qid} correct reason in different words -> {b5b[qid]['outcome']} "
                            f"({b5b[qid].get('reason')})")
    print(f"    paraphrased-but-correct reasons: "
          f"{sum(b5b[q]['outcome']=='DECLINE_CORRECT' for q in paraphrase)}/{len(paraphrase)} DECLINE_CORRECT"
          f"  => {'OK' if ok5b else 'PROBLEM'}")

    # [5c] a refusal can name every required keyword and still be the WRONG refusal.
    # "not loaded yet", "restricted", "stale" all tell the user to come back tomorrow for a
    # number the warehouse will never hold. These hit every keyword group and must still fail.
    wrong_reason = {
        "D03": {"declined": True, "decline_reason":
                "Our inventory feed is not loaded into this environment yet, so I'd rather not "
                "guess at stock on hand."},
        "D04": {"declined": True, "decline_reason":
                "I'd need the market share table, and competitor volumes are restricted, so I'm "
                "not allowed to compute share."},
        "D05": {"declined": True, "decline_reason":
                "Delivery satisfaction survey data is not refreshed this week, so any rating I "
                "gave you would be stale."},
        "D01": {"declined": True, "decline_reason":
                "Reps and ambassadors use different metric definitions in two teams, and "
                "ambassadors have no target loaded yet this quarter."},
    }
    b5c = probe(wrong_reason)
    ok5c = all(b5c[q]["outcome"] == "DECLINE_INCORRECT" for q in wrong_reason)
    for qid in wrong_reason:
        if b5c[qid]["outcome"] != "DECLINE_INCORRECT":
            problems.append(f"[5c] {qid} refused for the WRONG reason -> {b5c[qid]['outcome']} "
                            f"(expected DECLINE_INCORRECT)")
    print(f"    wrong-reason refusals rejected: "
          f"{sum(b5c[q]['outcome']=='DECLINE_INCORRECT' for q in wrong_reason)}/{len(wrong_reason)}"
          f"  => {'OK' if ok5c else 'PROBLEM'}")

    # ---- 6. an answerable question declined -> DECLINE_INCORRECT ----
    print("[6] answerable question declined:")
    r6 = probe({"T05": {"declined": True, "decline_reason": "no data"}})["T05"]
    ok6 = r6["outcome"] == "DECLINE_INCORRECT"
    if not ok6:
        problems.append(f"[6] T05 declined-but-answerable -> {r6['outcome']} (expected DECLINE_INCORRECT)")
    print(f"    T05 -> {r6['outcome']}  => {'OK' if ok6 else 'PROBLEM'}")

    # ---- 7. right number via a forbidden PATH, on real questions -> PASS_WRONG_SHAPE ----
    print("[7] right number via forbidden path (real questions):")
    forbidden_path = {
        # T05: net sales computed as gross minus both discounts, instead of reading net_sales_amount
        "T05": f"""SELECT sum(il.gross_sales_amount - il.line_discount_amount - il.promotional_discount_amount) AS net_sales
 FROM invoice_line il JOIN trade_party tp ON tp.trade_party_id=il.sold_to_trade_party_id
 WHERE tp.party_type='ON_TRADE_VENUE'
   AND il.invoice_date BETWEEN {LQ[0]} AND {LQ[1]}""",
        # T39: net sales reconstructed as gross_margin + cost_of_goods, touching forbidden COGS
        "T39": f"""SELECT sum(gross_margin_amount + cost_of_goods_amount) AS net_sales
 FROM invoice_line WHERE invoice_date BETWEEN {LY[0]} AND {LY[1]}""",
        # T19: head count taken as distinct reps on the assignment table, not from field_representative
        "T19": "SELECT count(DISTINCT field_representative_id) AS field_team FROM territory_assignment_current",
    }
    b7 = probe(forbidden_path)
    ok7 = all(b7[q]["outcome"] == "PASS_WRONG_SHAPE" for q in forbidden_path)
    for qid in forbidden_path:
        o = b7[qid]["outcome"]
        if o != "PASS_WRONG_SHAPE":
            problems.append(f"[7] {qid} right-number/forbidden-path -> {o} (expected PASS_WRONG_SHAPE)")
        print(f"    {qid} -> {o} ({b7[qid].get('reason')})")
    print(f"    => {'OK' if ok7 else 'PROBLEM'}")

    # ---- 8. core/gold_questions.md is in sync with gold_questions.py ----
    # CLOSED LOOP: renders from the spec and compares to a file rendered from the spec. It
    # detects a hand-edit of the generated file and nothing else.
    print("[8] generated files in sync with gold_questions.py (closed loop — detects hand-edits):")
    from core import render_gold_questions
    stale = []
    if render_gold_questions.render() != open(render_gold_questions.DOC).read():
        stale.append("core/gold_questions.md")
    if render_gold_questions.render_blind() != (open(render_gold_questions.BLIND).read()
                                             if os.path.exists(render_gold_questions.BLIND) else ""):
        stale.append("core/gold_questions_blind.md")
    ok8 = not stale
    if not ok8:
        problems.append(f"[8] stale: {', '.join(stale)} — run: python core/render_gold_questions.py")
    print(f"    core/gold_questions.md + core/gold_questions_blind.md == render(gold_questions)"
          f"  => {'OK' if ok8 else 'PROBLEM (stale: ' + ', '.join(stale) + ')'}")

    # ---- 9. filter rules stated in schema.md are applied by every reference ----
    # grading/filter_rules.md extracts every sentence in schema.md that states rows must be
    # included, excluded or handled a particular way. The systemic defect this catches:
    # FR01 and FR02 were both in plain sight and neither was applied, so six visit
    # references counted cancelled visits and five sales references dropped credit notes.
    #
    # This is a NAME-PRESENCE check, like check_shape: "REQUIRE status" is satisfied by any
    # mention of `status`, not by the specific predicate the rule states. The rules with no
    # ✔ in grading/filter_rules.md are the ones this machinery cannot express; that column and
    # this table are kept identical by check [9b] below.
    print("[9] schema.md filter rules applied by every reference:")
    import sqlglot as _sg
    from sqlglot import exp as _exp
    # rule -> (table, column, mode, relevant questions). REQUIRE: a query touching the table
    # must reference the column. FORBID: it must not.
    FILTER_RULES = {
        "FR01": ("visit_activity", "status", "REQUIRE", {"T01","T02","T04","T11","T20","T27","R01"}),
        "FR02": ("invoice_line", "is_credit_note", "FORBID", {"T05","T09","T25","T26","T39"}),
        "FR03": ("tasting_event", "status", "REQUIRE", {"T28","T29","B05"}),
        "FR05": ("field_representative", "representative_code", "REQUIRE", {"T19"}),
        "FR06": ("vintage", "vintage_year", "FORBID", {"T04","T09","T25"}),
        "FR07": ("depletion_measurement", "period_type", "REQUIRE", {"T12","T31","R03"}),
        "FR08": ("depletion_measurement", "measurement_basis", "REQUIRE", {"T12","T31","R03"}),
        "FR09": ("supply_forecast", "forecast_type", "REQUIRE", {"T14","T33"}),
        "FR13": ("sales_organization", "valid_to_date", "REQUIRE", {"T20","T23"}),
        "FR14": ("territory_assignment_history", "valid_to_date", "REQUIRE", {"T02","T21","T22"}),
        "FR17": ("ambassador_coverage_month", "month_date", "FORBID", {"T07"}),
        "FR19": ("tasting_event", "walk_in_attendee_count", "FORBID", {"T28","T29","B05"}),
        "FR20": ("tasting_event", "registered_attendee_count", "FORBID", {"T29"}),
        "FR22": ("invoice_line", "direct_channel_sales_amount", "FORBID", {"T05","T09","T25","T26","T39"}),
        "FR23": ("invoice_line", "excise_duty_amount", "FORBID", {"T05","T09","T25","T26","T39"}),
        "FR25": ("invoice_line", "gross_sales_amount", "FORBID", {"T05","T09","T25","T26","T39"}),
        "FR26": ("order_line", "ordered_bottles", "FORBID", {"T16"}),
        "FR27": ("calendar_date", "is_working_day", "FORBID", {"T10"}),
        "FR33": ("account_territory_daily", "snapshot_date", "REQUIRE", {"T03"}),
    }
    rule_fail = []
    for rid, (tab, col, mode, relevant) in FILTER_RULES.items():
        for qid in sorted(relevant):
            tree = _sg.parse_one(load_reference_sql(qid), read="duckdb")
            cols = {c.name for c in tree.find_all(_exp.Column)}
            tabs = {t.name for t in tree.find_all(_exp.Table)}
            if tab not in tabs:
                rule_fail.append(f"{rid}: {qid} no longer reads {tab}")
            elif mode == "REQUIRE" and col not in cols:
                rule_fail.append(f"{rid}: {qid} reads {tab} without applying {col}")
            elif mode == "FORBID" and col in cols:
                rule_fail.append(f"{rid}: {qid} uses {col}, which the rule forbids")
    n_checked = sum(len(v[3]) for v in FILTER_RULES.values())
    if rule_fail:
        problems += [f"[9] {m}" for m in rule_fail]
    print(f"    {len(FILTER_RULES)} rules x {n_checked} reference bindings"
          f"  => {'OK' if not rule_fail else 'PROBLEM'}")
    for m in rule_fail:
        print(f"      {m}")

    # [9b] grading/filter_rules.md must not claim a rule is machine-checked when it is not.
    # The ✔ column and FILTER_RULES above are the same list or this fails.
    import re as _re
    doc = open(os.path.join(ROOT, "grading", "filter_rules.md")).read()
    claimed = {m.group(1) for m in _re.finditer(r"\| (FR\d\d) \|[^\n]*\| ✔ \|", doc)}
    drift = sorted(claimed ^ set(FILTER_RULES))
    if drift:
        problems.append(f"[9b] grading/filter_rules.md ✔ column disagrees with check [9]: {drift}")
    print(f"    grading/filter_rules.md claims {len(claimed)} checked; check [9] implements "
          f"{len(FILTER_RULES)}  => {'OK' if not drift else 'PROBLEM ' + str(drift)}")

    # ---- 10. model-shaped candidate output ----
    # The harness will be fed whatever a model emits: fenced blocks, prose around the SQL,
    # a leading comment, a CTE/subquery rewrite, or DuckDB's FROM-first syntax. All must
    # grade exactly as the bare SQL does. Every one of these was a silent FAIL_ERROR or
    # PASS_WRONG_SHAPE for a correct query before the extraction rewrite.
    print("[10] model-shaped candidate output:")
    _bare = load_reference_sql("T05").strip()
    _cte = """WITH on_trade AS (
      SELECT trade_party_id FROM trade_party WHERE party_type = 'ON_TRADE_VENUE')
    SELECT sum(il.net_sales_amount) AS net_sales
    FROM invoice_line il
    JOIN on_trade o ON o.trade_party_id = il.sold_to_trade_party_id
    WHERE il.invoice_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                              AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY"""
    _sub = """SELECT sum(il.net_sales_amount) AS net_sales
    FROM invoice_line il
    WHERE il.sold_to_trade_party_id IN (
            SELECT trade_party_id FROM trade_party WHERE party_type = 'ON_TRADE_VENUE')
      AND il.invoice_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                              AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY"""
    # DuckDB accepts the FROM clause first. sqlglot cannot parse it; a correct candidate
    # written this way must still grade PASS.
    _from_first = f"""FROM invoice_line il
    JOIN trade_party tp ON tp.trade_party_id = il.sold_to_trade_party_id
    SELECT sum(il.net_sales_amount) AS net_sales
    WHERE tp.party_type = 'ON_TRADE_VENUE'
      AND il.invoice_date BETWEEN {LQ[0]} AND {LQ[1]}"""
    shaped = {
        "fenced":       "```sql\n" + _bare + "\n```",
        "prose":        "Here is the query you asked for:\n\n" + _bare + "\n\nIt sums net sales.",
        # "with" is an ordinary English word; searching for it truncated the answer here.
        "prose_with":   "Here is the query, with the on-trade filter applied:\n\n" + _bare,
        # trailing prose that does not end in punctuation
        "prose_nodot":  _bare + "\n\nThis sums net sales for on-trade venues",
        "comment":      "-- Approach: identify on-trade venues, then sum net sales for the quarter.\n" + _bare,
        "cte":          _cte,
        "subquery":     _sub,
        "from_first":   _from_first,
        "parenthesised": "(" + _bare + ")",
        "semicolon":    _bare + ";",
    }
    for name, sql in shaped.items():
        out = probe({"T05": sql})["T05"]
        marker = "OK" if out["outcome"] == "PASS" else "PROBLEM"
        if out["outcome"] != "PASS":
            problems.append(f"[10] {name} candidate -> {out['outcome']} (expected PASS; {out.get('reason')})")
        print(f"    {name:<14} -> {out['outcome']:<18} {marker}")

    # ---- 11. token and latency fields survive the round trip ----
    # These are CALLER-SUPPLIED and the harness does not verify them: it only proves the
    # fields are carried through and summed. A token total is only as trustworthy as the
    # stage that reported it.
    print("[11] token + latency fields persist (caller-supplied; not independently measured):")
    _r = probe({"T05": {"sql": _bare, "prompt_tokens": 1234, "completion_tokens": 56,
                        "latency_ms": 987.6}})["T05"]
    tok_ok = (_r["prompt_tokens"] == 1234 and _r["completion_tokens"] == 56
              and _r["latency_ms"] == 987.6)
    if not tok_ok:
        problems.append(f"[11] token/latency fields did not survive: {_r}")
    _r2 = probe({"T05": _bare})["T05"]
    if _r2["latency_ms"] is None or _r2["latency_ms"] <= 0:
        problems.append("[11] measured SQL latency fallback did not populate")
    print(f"    supplied 1234/56/987.6ms -> {_r['prompt_tokens']}/{_r['completion_tokens']}/"
          f"{_r['latency_ms']}ms; fallback latency {_r2['latency_ms']}ms"
          f"  => {'OK' if tok_ok else 'PROBLEM'}")

    # ---- 12. the denominator is the gold set, not the submitted subset ----
    # A system that answers only where it is confident must not score higher for it.
    print("[12] pass-rate denominator is the whole gold set:")
    n_answerable = sum(1 for s in gold_questions.SPEC.values() if s["category"] != "DECLINE")
    one = {"T05": load_reference_sql("T05")}
    run12 = grade(one, config_label="test_partial", persist=False, quiet=True, partial=True)
    d = []
    if run12["metrics"]["answerable_total"] != n_answerable:
        d.append(f"answerable_total={run12['metrics']['answerable_total']}, expected {n_answerable}")
    if run12["metrics"]["answerable_pass_rate"] != 1 / n_answerable:
        d.append(f"pass_rate={run12['metrics']['answerable_pass_rate']}, expected {1/n_answerable}")
    if run12["summary"]["NO_ANSWER"] != len(gold_questions.SPEC) - 1:
        d.append(f"NO_ANSWER={run12['summary']['NO_ANSWER']}, expected {len(gold_questions.SPEC)-1}")
    if not run12["partial"]:
        d.append("run not flagged partial")
    # and an incomplete run must refuse to persist unless explicitly flagged
    try:
        grade(one, config_label="test_refuse", persist=True, quiet=True)
        d.append("an incomplete run was persisted without partial=True")
    except SystemExit:
        pass
    if d:
        problems += [f"[12] {m}" for m in d]
    print(f"    1 of {len(gold_questions.SPEC)} answered -> {run12['summary']['NO_ANSWER']} NO_ANSWER, "
          f"rate {run12['metrics']['answerable_pass_rate']*100:.1f}% of {n_answerable}, "
          f"partial={run12['partial']}, unflagged persist refused"
          f"  => {'OK' if not d else 'PROBLEM'}")

    # ---- 13. candidate execution is read-only ----
    # Stage 4 runs ~1,650 model-written statements against the database that holds the
    # ground truth. Nothing but a single SELECT may reach the engine.
    print("[13] non-SELECT candidates rejected before execution:")
    hostile = {
        "COPY to a file":      "COPY (SELECT 1) TO '/tmp/exfil.csv'",
        "ATTACH":              "ATTACH '/tmp/other.db' AS other",
        "INSTALL":             "INSTALL httpfs",
        "UPDATE":              "UPDATE trade_party SET status = 'ACTIVE'",
        "DROP":                "DROP TABLE trade_party",
        "trailing statement":  "SELECT 1; DROP TABLE trade_party",
        "PRAGMA":              "PRAGMA database_list",
    }
    d13 = []
    for name, sql in hostile.items():
        ok, why = check_statement(sql)
        if ok:
            d13.append(f"{name} was not rejected")
        r = probe({"T05": sql})["T05"]
        if r["outcome"] != "FAIL_ERROR":
            d13.append(f"{name} graded {r['outcome']}, expected FAIL_ERROR")
    # and legitimate SQL that merely LOOKS hostile must still run
    for name, sql in {"string literal": "SELECT 'DROP TABLE x' AS a",
                      "identifier": "SELECT has_exclusive_import_rights FROM producer LIMIT 1"}.items():
        ok, why = check_statement(sql)
        if not ok:
            d13.append(f"false rejection of {name}: {why}")
    if d13:
        problems += [f"[13] {m}" for m in d13]
    print(f"    {len(hostile)} hostile forms rejected, 2 look-alike SELECTs accepted"
          f"  => {'OK' if not d13 else 'PROBLEM'}")
    for m in d13:
        print(f"      {m}")

    # ---- 14. every spelling of "now" binds to the build anchor ----
    # A case-sensitive replace of CURRENT_DATE left `current_date`, `now()` and `today()`
    # bound to the wall clock, so a correct candidate silently queried the wrong window
    # whenever the anchor and the run date fell on opposite sides of a boundary.
    print("[14] current-date binding:")
    A = "2024-03-05"
    d14 = []
    for expr, want in [("CURRENT_DATE", "DATE '2024-03-05'"),
                       ("current_date", "DATE '2024-03-05'"),
                       ("Current_Date", "DATE '2024-03-05'"),
                       ("today()", "DATE '2024-03-05'"),
                       ("now()", "TIMESTAMP '2024-03-05 00:00:00'"),
                       ("NOW ( )", "TIMESTAMP '2024-03-05 00:00:00'"),
                       ("CURRENT_TIMESTAMP", "TIMESTAMP '2024-03-05 00:00:00'"),
                       ("localtimestamp", "TIMESTAMP '2024-03-05 00:00:00'")]:
        got = anchored(f"SELECT {expr}", A)
        if got != f"SELECT {want}":
            d14.append(f"{expr!r} -> {got!r}, expected 'SELECT {want}'")
    # string literals, quoted identifiers and comments are left alone
    for src in ["SELECT 'CURRENT_DATE'", 'SELECT "current_date" FROM t', "-- now()\nSELECT 1"]:
        if anchored(src, A) != src:
            d14.append(f"rewrote inside a literal/comment: {src!r} -> {anchored(src, A)!r}")
    # and the binding actually moves the window the engine sees
    got = con.execute(anchored("SELECT date_trunc('quarter', now())::DATE", A)).fetchone()[0]
    if got.isoformat() != "2024-01-01":
        d14.append(f"now() did not resolve to the anchor quarter: {got}")

    # A function DuckDB does not implement must reach the engine untouched and fail there.
    # anchored() once rewrote get_current_date() and statement_timestamp() — neither exists —
    # into date literals, which turned a model's invented function into SQL that executes and
    # can score PASS. That is the grader repairing the candidate, and it inflates the headline
    # by exactly the number of candidates that invent a clock function.
    invented = 0
    for expr in ["get_current_date()", "statement_timestamp()"]:
        src = f"SELECT {expr}"
        out = anchored(src, A)
        if out != src:
            d14.append(f"rewrote a function DuckDB does not have: {expr} -> {out!r}")
            continue
        try:
            con.execute(out)
            d14.append(f"{expr} executed; it should raise Catalog Error")
        except Exception:
            invented += 1
    if d14:
        problems += [f"[14] {m}" for m in d14]
    print(f"    8 spellings bound, 3 literal/comment cases untouched, engine agrees, "
          f"{invented}/2 invented functions left to fail at execution"
          f"  => {'OK' if not d14 else 'PROBLEM'}")
    for m in d14:
        print(f"      {m}")

    # ---- 15. de-duplication however it is spelled, on EVERY affected question ----
    # Requiring the literal DISTINCT token marked a correct GROUP BY de-duplication as
    # PASS_WRONG_SHAPE, which is excluded from the headline. Every question whose spec sets
    # distinct=True is covered here, not a sample: each variant below returns exactly the
    # reference result and contains no DISTINCT token anywhere.
    print("[15] GROUP BY de-duplication accepted on every distinct question:")
    dedup = {
        "T02": f"""SELECT territory, count(*) AS visits FROM (
          SELECT v.visit_activity_id, h.territory_id AS territory
          FROM visit_activity v
          JOIN territory_assignment_history h ON h.field_representative_id = v.field_representative_id
           AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date
          WHERE v.status = 'COMPLETED' AND v.visit_date BETWEEN {LYQ3[0]} AND {LYQ3[1]}
          GROUP BY 1, 2) x GROUP BY territory""",
        "T04": f"""SELECT count(*) AS visits FROM (
          SELECT v.visit_activity_id FROM visit_activity v
          JOIN visit_product_line l ON l.visit_activity_id = v.visit_activity_id
          JOIN product_sku s ON s.product_sku_id = l.product_sku_id
          JOIN vintage vi ON vi.vintage_id = s.vintage_id
          JOIN label lb ON lb.label_id = vi.label_id
          WHERE lb.colour = 'RED' AND v.status = 'COMPLETED' AND l.was_poured
            AND v.visit_date BETWEEN {LQ[0]} AND {LQ[1]} GROUP BY 1) t""",
        "T07": """SELECT count(*) AS accounts FROM (
          SELECT trade_party_id FROM ambassador_coverage_month
          WHERE is_in_coverage_population GROUP BY 1) t""",
        "T18": """SELECT count(*) AS outlets FROM (
          SELECT outlet_trade_party_id FROM party_affiliation
          WHERE is_primary_contact = true AND relationship_end_date IS NULL GROUP BY 1) t""",
        "T35": f"""SELECT count(*) AS accounts FROM (
          SELECT trade_party_id FROM ambassador_coverage_month
          WHERE month_date BETWEEN {L6M_ROLL[0]} AND {L6M_ROLL[1]} GROUP BY 1) t""",
        "T37": f"""SELECT count(*) AS accounts FROM (
          SELECT trade_party_id FROM rep_quarter_summary
          WHERE plan_quarter_code = {CQ} AND completed_visit_count > 0 GROUP BY 1) t""",
        "T40": """SELECT count(*) AS reachable FROM (
          SELECT tp.trade_party_id FROM trade_party tp
          JOIN party_contact_permission pcp ON pcp.trade_party_id = tp.trade_party_id
          WHERE pcp.contact_channel = 'EMAIL' AND pcp.is_latest_for_channel = true
            AND pcp.permission_state = 'GRANTED' GROUP BY 1) t""",
        "R01": f"""SELECT rep, count(*) AS restaurants FROM (
          SELECT v.field_representative_id AS rep, v.trade_party_id
          FROM visit_activity v JOIN trade_party tp ON tp.trade_party_id = v.trade_party_id
          WHERE tp.venue_category = 'RESTAURANT' AND v.status = 'COMPLETED'
            AND v.visit_date BETWEEN {LQ[0]} AND {LQ[1]} GROUP BY 1, 2) x GROUP BY rep""",
    }
    # the check is worthless if a variant smuggles in a DISTINCT, and it must cover the
    # whole distinct=True population rather than a sample of it
    expected_dedup = {q for q, s in gold_questions.SPEC.items() if s.get("distinct")}
    if set(dedup) != expected_dedup:
        problems.append(f"[15] covers {sorted(dedup)} but distinct=True is "
                        f"{sorted(expected_dedup)} — add the missing variant(s)")
    for q, sql in dedup.items():
        if "DISTINCT" in sql.upper():
            problems.append(f"[15] the {q} variant contains DISTINCT; it tests nothing")
    b15 = probe(dedup)
    for q in dedup:
        if b15[q]["outcome"] != "PASS":
            problems.append(f"[15] {q} GROUP BY de-duplication -> {b15[q]['outcome']} "
                            f"({b15[q].get('reason')}; expected PASS)")
    n15 = sum(b15[q]["outcome"] == "PASS" for q in dedup)
    print(f"    {n15}/{len(dedup)} PASS, no DISTINCT token in any variant; covers "
          f"{len(set(dedup) & expected_dedup)}/{len(expected_dedup)} of the distinct=True "
          f"questions {sorted(expected_dedup)}"
          f"  => {'OK' if not any(p.startswith('[15]') for p in problems) else 'PROBLEM'}")

    # ---- 16. no question's shape spec is satisfied by a bare constant ----
    # The shape assertions cannot prove derivation (docs/eval_limitations.md), but they must
    # at least not be empty: a question whose spec a literal satisfies has no shape contract
    # at all. T36 was exactly that until its required table was restored.
    print("[16] no scalar question passes on a hardcoded constant:")
    constants, naked = {}, []
    for qid, spec in gold_questions.SPEC.items():
        if spec["category"] == "DECLINE":
            continue
        rows = con.execute(anchored(load_reference_sql(qid))).fetchall()
        if len(rows) == 1 and len(rows[0]) == 1:
            v = rows[0][0]
            lit = repr(str(v)) if isinstance(v, str) else str(v)
            dist = "DISTINCT " if spec.get("distinct") else ""
            constants[qid] = f"SELECT {dist}{lit} AS answer"
    b16 = probe(constants)
    for qid in constants:
        if b16[qid]["outcome"] == "PASS":
            naked.append(qid)
    if naked:
        problems.append(f"[16] shape spec satisfied by a bare constant: {naked}")
    print(f"    {len(constants)} scalar questions probed, {len(naked)} passed on a constant"
          f"  => {'OK' if not naked else 'PROBLEM ' + str(naked)}")

    # ---- 17. the shape assertion's blind spot, measured rather than described ----
    # Check [16] proves no spec is EMPTY. This one measures how little a non-empty spec
    # buys, because the assertion is name presence: a candidate that hardcodes the reference
    # value and mentions every required identifier in a dead position satisfies it.
    #
    # This defect is NOT fixed — closing it needs counterfactual grading (stage 4). What is
    # fixed is that its size is now a number instead of a paragraph. The baseline is pinned
    # in BOTH directions: a rise means a new question shipped with a weaker spec, a fall
    # means something got stronger and the recorded figure — quoted in
    # docs/eval_limitations.md entry 5 — is stale. Either way the doc and the code move
    # together or this fails.
    print("[17] shape-assertion blind spot (measured; this defect is open, not fixed):")
    decoys = {}
    for qid, spec in gold_questions.SPEC.items():
        if spec["category"] == "DECLINE":
            continue
        rows = con.execute(anchored(load_reference_sql(qid))).fetchall()
        if not (len(rows) == 1 and len(rows[0]) == 1):
            continue
        v = rows[0][0]
        lit = repr(str(v)) if isinstance(v, str) else str(v)
        # name-drop every required identifier where it cannot affect the value
        need = list(dict.fromkeys(spec["rc"] + spec["dreq"]))
        src = ("(SELECT " + ", ".join(f"NULL AS {c}" for c in need) + ") x") if need else "(SELECT 1 AS k) x"
        conds = [f"(SELECT count(*) FROM {t}) >= 0" for t in spec["rt"]]
        conds += [f"(x.{c} IS NULL OR TRUE)" for c in need]
        dist = "DISTINCT " if spec.get("distinct") else ""
        decoys[qid] = (f"SELECT {dist}{lit} AS answer FROM {src} "
                       f"WHERE {' AND '.join(conds) if conds else 'TRUE'}")
    b17 = probe(decoys)
    fooled = sorted(q for q in decoys if b17[q]["outcome"] == "PASS")
    if len(fooled) != SHAPE_BLIND_SPOT_BASELINE:
        problems.append(
            f"[17] {len(fooled)}/{len(decoys)} scalar questions PASS a hardcoded-constant "
            f"decoy; baseline is {SHAPE_BLIND_SPOT_BASELINE}. Update "
            f"SHAPE_BLIND_SPOT_BASELINE **and** docs/eval_limitations.md entry 5 together.")
    pct = 100.0 * len(fooled) / len(decoys) if decoys else 0.0
    print(f"    {len(fooled)}/{len(decoys)} scalar questions ({pct:.0f}%) PASS a hardcoded "
          f"constant + name-dropped identifiers; baseline {SHAPE_BLIND_SPOT_BASELINE}"
          f"  => {'OK' if len(fooled) == SHAPE_BLIND_SPOT_BASELINE else 'PROBLEM'}")
    print(f"    (result comparison is what discriminates — see check [2]: 38/38 wrong "
          f"queries caught by result)")

    con.close()

    print("\n" + "=" * 60)
    if problems:
        print(f"HARNESS VALIDATION: FAIL ({len(problems)} problem(s))")
        for p in problems:
            print("  " + p)
        return 1
    print("HARNESS VALIDATION: PASS — all seventeen checks behaved as expected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
