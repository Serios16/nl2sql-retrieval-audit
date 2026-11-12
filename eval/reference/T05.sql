SELECT sum(net_sales_amount) AS net_sales
FROM invoice_line il
JOIN trade_party tp ON tp.trade_party_id = il.sold_to_trade_party_id
WHERE tp.party_type = 'ON_TRADE_VENUE'
  AND il.invoice_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
