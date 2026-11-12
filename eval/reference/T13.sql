SELECT trade_party_id, sum(shipped_bottles) AS shipped
FROM allocation_line WHERE allocation_release_id = 'AR000000000101' GROUP BY 1
