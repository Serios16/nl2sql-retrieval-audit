SELECT count(DISTINCT trade_party_id) AS accounts
FROM ambassador_coverage_month
WHERE month_date BETWEEN date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH
                            AND date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH + INTERVAL 6 MONTH - INTERVAL 1 DAY
