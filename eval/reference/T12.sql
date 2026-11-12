SELECT sum(supplier_value_reporting) AS supplier_value
FROM depletion_measurement
WHERE period_type = 'MONTH'
  AND data_source_name = 'PANEL_PROVIDER_A'
  AND measurement_basis = 'DEPLETION'
  AND period_start_date BETWEEN date_trunc('year', CURRENT_DATE) - INTERVAL 1 YEAR
                            AND date_trunc('year', CURRENT_DATE) - INTERVAL 1 DAY
