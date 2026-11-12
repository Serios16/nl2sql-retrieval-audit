SELECT count(DISTINCT trade_party_id) AS accounts
FROM rep_quarter_summary
WHERE plan_quarter_code = year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR
  AND completed_visit_count > 0
