SELECT sum(actual_attendee_count) AS attendees FROM tasting_event
WHERE status IN ('HELD','RECONCILED')
  AND actual_start_date BETWEEN date_trunc('quarter', CURRENT_DATE) - INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) - INTERVAL 1 DAY
