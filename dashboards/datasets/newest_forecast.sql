-- The newest forecast for each region: made from the latest published month, for
-- three months later.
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
  forecast_change
FROM published
WHERE newest = 1
  AND origin_month = (SELECT MAX(origin_month) FROM employment_lakehouse.ml.unemployment_forecast)
ORDER BY region
