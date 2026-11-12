SELECT sum(il.invoiced_bottles) AS bottles
FROM invoice_line il
JOIN product_sku s ON s.product_sku_id = il.product_sku_id
JOIN vintage v ON v.vintage_id = s.vintage_id
JOIN label l ON l.label_id = v.label_id
JOIN portfolio p ON p.portfolio_id = l.portfolio_id
WHERE p.beverage_category = 'SPIRIT'
  AND il.invoice_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR
                            AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY
