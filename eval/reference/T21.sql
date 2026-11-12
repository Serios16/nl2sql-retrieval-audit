SELECT DISTINCT field_representative_id AS rep
FROM territory_assignment_history
WHERE territory_id = 'TER000000000009'
  AND date_trunc('year', CURRENT_DATE) + INTERVAL 4 MONTH BETWEEN valid_from_date AND valid_to_date
