SELECT DISTINCT field_representative_id AS rep
FROM territory_assignment_history
WHERE territory_id = 'TER000000000009'
  AND valid_from_date <= date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR + INTERVAL 3 MONTH - INTERVAL 1 DAY
  AND valid_to_date >= date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR
