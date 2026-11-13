SELECT count(*) AS events FROM tasting_event
WHERE status IN ('HELD','RECONCILED')
  AND actual_start_date BETWEEN date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH
                            AND date_trunc('month', CURRENT_DATE) - INTERVAL 1 DAY
