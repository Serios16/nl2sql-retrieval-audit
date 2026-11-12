SELECT trade_party_id, territory_id FROM account_territory_daily
WHERE snapshot_date = (SELECT max(snapshot_date) FROM account_territory_daily)
