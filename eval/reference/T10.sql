SELECT count(*) AS selling_days FROM calendar_date
WHERE is_trading_day AND calendar_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
