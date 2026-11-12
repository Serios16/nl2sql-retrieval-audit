SELECT so.level_3_name AS district, count(*) AS patches
FROM territory t
JOIN sales_organization so
  ON so.sales_organization_id = t.sales_organization_id AND so.node_level = 3
 AND so.valid_to_date = DATE '9999-12-31'
WHERE t.territory_code LIKE 'ACR%'
GROUP BY 1
ORDER BY 1
