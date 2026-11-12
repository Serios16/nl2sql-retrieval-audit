SELECT sum(dm.nine_litre_case_equivalent) AS volume
FROM depletion_measurement dm
JOIN producer p ON p.producer_id = dm.producer_id
WHERE p.producer_name = 'Producer 12'
  AND dm.period_type = 'MONTH'
  AND dm.data_source_name = 'PANEL_PROVIDER_A'
  AND dm.measurement_basis = 'DEPLETION'
  AND dm.period_start_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR
                            AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY
