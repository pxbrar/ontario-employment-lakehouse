-- One row: provincial totals for the Employment Service in 2022-23.
-- Counts are closed service plans. Suppressed site counts are left out, so the
-- totals are sums of what was published.
SELECT
  COUNT(*) AS sites,
  SUM(assisted_clients) AS assisted_clients,
  SUM(employed_at_exit) AS employed_at_exit,
  ROUND(SUM(approved_expenditure) / 1000000, 1) AS approved_expenditure_millions
FROM employment_lakehouse.gold.site_performance
