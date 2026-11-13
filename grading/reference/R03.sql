WITH prod AS (
  SELECT dm.producer_id,
    sum(CASE WHEN dm.period_start_date BETWEEN date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH
                            AND date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH + INTERVAL 6 MONTH - INTERVAL 1 DAY THEN dm.nine_litre_case_equivalent END) recent_vol,
    sum(CASE WHEN dm.period_start_date BETWEEN date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH - INTERVAL 6 MONTH
                            AND date_trunc('month', CURRENT_DATE) - INTERVAL 6 MONTH - INTERVAL 1 DAY THEN dm.nine_litre_case_equivalent END) prior_vol
  FROM depletion_measurement dm
  WHERE dm.trade_channel = 'OFF_TRADE'
    AND dm.period_type = 'MONTH'
    AND dm.data_source_name = 'PANEL_PROVIDER_A'
    AND dm.measurement_basis = 'DEPLETION'
  GROUP BY 1)
SELECT p.producer_name, (prod.recent_vol - prod.prior_vol) / prod.prior_vol AS growth
FROM prod
JOIN producer p ON p.producer_id = prod.producer_id
WHERE prod.prior_vol >= 30 AND prod.recent_vol IS NOT NULL
ORDER BY growth DESC
