SELECT count(*) AS messages FROM outbound_message
WHERE message_type = 'ALLOCATION_OFFER'
  AND dispatched_at >= date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH
  AND dispatched_at < date_trunc('month', CURRENT_DATE) - INTERVAL 1 MONTH + INTERVAL 7 DAY
