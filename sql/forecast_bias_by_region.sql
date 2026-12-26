-- Where the forecast model runs high or low, by economic region.
--
-- Run in the Databricks SQL editor on 26 December 2026 against the backtest the
-- training notebook wrote. The error is forecast minus actual, so a positive
-- number means the model forecast a higher rate than was published. Only
-- forecasts made from 2023 on are used: 44 per region.
--
-- Result: 11 rows. The model ran high in Muskoka-Kawarthas (0.68), Northwest
-- (0.67), Northeast (0.40) and Kingston-Pembroke (0.30), and low in
-- Kitchener-Waterloo-Barrie (-0.30). The other six regions are within 0.13 of
-- zero. See "Known limits" in docs/model.md.
SELECT
  geo_name,
  AVG(forecast_ridge - actual_rate) AS avg_forecast_error,
  COUNT(*) AS row_count
FROM employment_lakehouse.ml.forecast_backtest
WHERE fold_year >= 2023
GROUP BY geo_name
ORDER BY avg_forecast_error
