SELECT count(*) AS visits
FROM visit_activity v
JOIN territory_assignment_current tac
  ON tac.field_representative_id = v.field_representative_id AND tac.is_current AND tac.assignment_rank = 1
JOIN territory t ON t.territory_id = tac.territory_id
WHERE v.status = 'COMPLETED'
  AND t.territory_code LIKE 'ACR%'
  AND v.visit_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
