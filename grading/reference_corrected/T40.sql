SELECT count(DISTINCT tp.trade_party_id) AS reachable
FROM trade_party tp
JOIN party_contact_permission pcp ON pcp.trade_party_id = tp.trade_party_id
WHERE pcp.contact_channel = 'EMAIL' AND pcp.is_latest_for_channel = true
  AND pcp.permission_state = 'GRANTED'
  AND tp.party_type IN ('ON_TRADE_VENUE','OFF_TRADE_OUTLET','WHOLESALER')
