SELECT sum(net_sales_amount) AS net_sales FROM invoice_line
WHERE invoice_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR
                            AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY
