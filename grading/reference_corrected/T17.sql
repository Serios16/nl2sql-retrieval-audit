SELECT count(*) AS buyers FROM trade_party WHERE places_orders = true
  AND party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')
