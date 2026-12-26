-- Published forecasts that have been checked against the actual figure, by region.
-- Empty until the first target month is published.
WITH published AS (
  SELECT
    *,
    ROW_NUMBER() OVER (PARTITION BY geo_code, origin_month ORDER BY scored_at DESC) AS newest
  FROM employment_lakehouse.ml.forecast_accuracy
)
SELECT
  geo_name AS region,
  COUNT(*) AS forecasts_checked,
  ROUND(AVG(absolute_error), 2) AS mae_model,
  ROUND(AVG(persistence_absolute_error), 2) AS mae_no_change,
  ROUND(AVG(error), 2) AS bias,
  ROUND(AVG(CAST(inside_range AS INT)), 2) AS share_inside_range
FROM published
WHERE newest = 1
GROUP BY geo_name
ORDER BY region
