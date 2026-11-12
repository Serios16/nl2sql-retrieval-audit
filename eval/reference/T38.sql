SELECT so.level_1_name AS patch, so.level_4_name AS region
FROM sales_organization so
WHERE so.node_level = 1
  AND so.level_1_name LIKE 'ACR%'
  AND date_trunc('year', CURRENT_DATE) - INTERVAL 6 MONTH BETWEEN so.valid_from_date AND so.valid_to_date
ORDER BY 1
