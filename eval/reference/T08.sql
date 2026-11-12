SELECT q.field_representative_id AS rep, coalesce(sum(s.completed_visit_count), 0) AS visits
FROM (SELECT DISTINCT field_representative_id FROM quarterly_target_plan WHERE plan_quarter_code = year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR) q
LEFT JOIN rep_quarter_summary s
  ON s.field_representative_id = q.field_representative_id AND s.plan_quarter_code = year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR
GROUP BY 1
