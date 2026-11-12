SELECT sum(completed_visit_count) AS visits
FROM rep_quarter_summary WHERE plan_quarter_code = year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR
