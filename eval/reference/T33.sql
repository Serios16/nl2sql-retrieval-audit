SELECT sum(forecast_bottles) AS bottles
FROM supply_forecast f
WHERE f.product_sku_id = 'SKU000000003115'
  AND f.forecast_type = 'CONSTRAINED'
  AND f.forecast_period_start_date BETWEEN date_trunc('quarter', CURRENT_DATE) + INTERVAL 3 MONTH
                            AND date_trunc('quarter', CURRENT_DATE) + INTERVAL 6 MONTH - INTERVAL 1 DAY
  AND f.forecast_version = (
    SELECT max(forecast_version) FROM supply_forecast x
    WHERE x.product_sku_id = f.product_sku_id AND x.sales_region_id = f.sales_region_id
      AND x.forecast_period_start_date = f.forecast_period_start_date AND x.forecast_type = f.forecast_type)
