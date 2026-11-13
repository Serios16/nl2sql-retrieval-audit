SELECT territory, count(*) AS visits
FROM (
  SELECT DISTINCT v.visit_activity_id, h.territory_id AS territory
  FROM visit_activity v
  JOIN territory_assignment_history h
    ON h.field_representative_id = v.field_representative_id
   AND v.visit_date BETWEEN h.valid_from_date AND h.valid_to_date
  WHERE v.status = 'COMPLETED'
    AND v.visit_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR + INTERVAL 6 MONTH
                            AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR + INTERVAL 9 MONTH - INTERVAL 1 DAY
) x
GROUP BY territory
