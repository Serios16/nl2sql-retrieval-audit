WITH map AS (
  SELECT DISTINCT atp.field_representative_id AS rep, atp.trade_party_id
  FROM account_target_plan atp
  JOIN quarterly_target_plan q ON q.quarterly_target_plan_id = atp.quarterly_target_plan_id
  WHERE q.plan_quarter_code = year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR AND q.status <> 'SUPERSEDED')
SELECT m.rep, sum(app.bottles_year_to_date) AS bottles
FROM account_product_performance app
JOIN map m ON m.trade_party_id = app.trade_party_id
GROUP BY 1
