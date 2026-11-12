SELECT count(DISTINCT outlet_trade_party_id) AS outlets
FROM party_affiliation WHERE is_primary_contact = true AND relationship_end_date IS NULL
