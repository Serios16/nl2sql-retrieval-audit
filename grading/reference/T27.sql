SELECT count(*) AS visits FROM visit_activity
WHERE status = 'COMPLETED'
  AND visit_date BETWEEN date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH
                            AND date_trunc('month', CURRENT_DATE) - INTERVAL 1 DAY
