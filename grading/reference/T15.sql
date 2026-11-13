SELECT field_representative_id AS rep, sum(rep_volume_bottles_goal) AS quota
FROM quarterly_target_plan
WHERE plan_quarter_code = year(CURRENT_DATE)::VARCHAR || '-Q' || quarter(CURRENT_DATE)::VARCHAR AND status <> 'SUPERSEDED'
GROUP BY 1
