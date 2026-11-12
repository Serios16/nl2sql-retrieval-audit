SELECT count(*) AS portfolios FROM portfolio p
JOIN producer pr ON pr.producer_id = p.producer_id WHERE pr.producer_name = 'Producer 12'
