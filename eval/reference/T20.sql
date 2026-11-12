SELECT so.level_3_name AS district, count(*) AS visits
FROM visit_activity v
JOIN territory_assignment_current tac
  ON tac.field_representative_id = v.field_representative_id AND tac.is_current AND tac.assignment_rank = 1
JOIN territory t ON t.territory_id = tac.territory_id
JOIN sales_organization so
  ON so.sales_organization_id = t.sales_organization_id
 AND so.valid_to_date = DATE '9999-12-31'
WHERE v.status = 'COMPLETED'
  AND t.territory_code LIKE 'ACR%' AND so.node_level = 3
  AND v.visit_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
GROUP BY 1
