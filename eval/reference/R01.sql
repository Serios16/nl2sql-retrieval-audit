SELECT v.field_representative_id AS rep, count(DISTINCT v.trade_party_id) AS restaurants
FROM visit_activity v
JOIN trade_party tp ON tp.trade_party_id = v.trade_party_id
WHERE tp.venue_category = 'RESTAURANT'
  AND v.status = 'COMPLETED'
  AND v.visit_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
GROUP BY 1
