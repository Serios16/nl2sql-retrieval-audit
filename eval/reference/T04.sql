SELECT count(DISTINCT v.visit_activity_id) AS visits
FROM visit_activity v
JOIN visit_product_line l ON l.visit_activity_id = v.visit_activity_id
JOIN product_sku s ON s.product_sku_id = l.product_sku_id
JOIN vintage vi ON vi.vintage_id = s.vintage_id
JOIN label lb ON lb.label_id = vi.label_id
WHERE lb.colour = 'RED'
  AND v.status = 'COMPLETED'
  AND l.was_poured
  AND v.visit_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
