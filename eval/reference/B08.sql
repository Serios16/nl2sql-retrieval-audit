SELECT count(*) AS dormant
FROM trade_party
WHERE status = 'DORMANT'
  AND party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')
