-- Unemployment rate by economic region for the last five years of published months.
-- Three-month moving average, not seasonally adjusted.
SELECT
  ref_month,
  geo_name AS region,
  unemployment_rate
FROM employment_lakehouse.gold.region_month
WHERE geo_level = 'economic_region'
  AND ref_month > add_months((SELECT MAX(ref_month) FROM employment_lakehouse.gold.region_month), -60)
ORDER BY ref_month, region
