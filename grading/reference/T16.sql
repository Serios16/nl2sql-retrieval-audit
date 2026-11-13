SELECT sum(ol.dispatched_bottles) AS bottles
FROM order_line ol
JOIN sales_order so ON so.sales_order_id = ol.sales_order_id
WHERE so.order_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
