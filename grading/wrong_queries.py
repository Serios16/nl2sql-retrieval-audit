"""
grading/wrong_queries.py — the wrong query for every trap question.

Each entry of WRONG is the natural mistake grading/known_traps.md describes for that trap,
written as SQL. Two scripts read it: tests/grader_checks.py (check [2]: every wrong query
must be caught by its result) and grading/check_traps_fire.py (each wrong query must miss
in the direction and by the size the traps document predicts).
"""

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
