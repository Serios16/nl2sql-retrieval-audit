SELECT phf.level_2_type, sum(il.net_sales_amount) AS net_sales
FROM invoice_line il
JOIN product_hierarchy_flat phf ON phf.product_sku_id = il.product_sku_id
WHERE phf.level_3_id = 'LB000000000015'
  AND il.invoice_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR
                            AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY
GROUP BY 1
