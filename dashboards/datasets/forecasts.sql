-- Forecasts whose target month has not been published yet. Where a month has been
-- scored more than once, the forecast scored last is the one shown.
WITH published AS (
  SELECT
    *,
    ROW_NUMBER() OVER (PARTITION BY geo_code, origin_month ORDER BY scored_at DESC) AS newest
  FROM employment_lakehouse.ml.unemployment_forecast
)
SELECT
  geo_name AS region,
  date_format(origin_month, 'yyyy-MM') AS made_from,
  date_format(target_month, 'yyyy-MM') AS forecast_for,
  rate_at_origin,
  forecast_rate,
  forecast_low,
  forecast_high,
  forecast_change,
  model_version
FROM published
WHERE newest = 1
  AND target_month > (SELECT MAX(ref_month) FROM employment_lakehouse.gold.region_month)
ORDER BY forecast_for, region
