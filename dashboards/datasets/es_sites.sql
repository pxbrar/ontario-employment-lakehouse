-- One row per service delivery site. The implied target is worked back from the
-- funding allocation; it is not the contracted target (see docs/decisions.md).
SELECT
  site_name,
  provider_name,
  catchment_area,
  est_phase,
  assisted_clients,
  ROUND(100 * employment_rate_at_exit, 1) AS employed_at_exit_percent,
  ROUND(100 * employment_rate_at_3_months, 1) AS employed_at_3_months_percent,
  CAST(ROUND(cost_per_assisted_client) AS INT) AS cost_per_assisted_client,
  implied_client_target,
  CAST(ROUND(100 * implied_target_attainment) AS INT) AS implied_target_attainment_percent
FROM employment_lakehouse.gold.site_performance
ORDER BY assisted_clients DESC NULLS LAST, site_name
