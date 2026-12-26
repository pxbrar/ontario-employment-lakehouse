-- One row per catchment area: share of assisted clients employed when their plan
-- closed. Only sites where both counts were published are used, so a suppressed
-- cell never drags a rate down.
SELECT
  catchment_area,
  est_phase,
  COUNT(*) AS sites,
  SUM(assisted_clients) AS assisted_clients,
  ROUND(
    100 * try_divide(
      SUM(CASE WHEN assisted_clients IS NOT NULL THEN employed_at_exit END),
      SUM(CASE WHEN employed_at_exit IS NOT NULL THEN assisted_clients END)
    ),
    1
  ) AS employed_at_exit_percent
FROM employment_lakehouse.gold.site_performance
GROUP BY catchment_area, est_phase
ORDER BY catchment_area
