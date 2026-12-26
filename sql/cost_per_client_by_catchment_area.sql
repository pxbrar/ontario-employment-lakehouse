-- Cost per assisted client by catchment area and rollout phase.
--
-- Run in the Databricks SQL editor on 26 December 2026 against the gold layer.
-- Only sites with both an approved expenditure and a published client count are
-- used, so the site and client totals here are for those sites.
--
-- Result: 14 rows. York (398), Halton (468) and Stratford-Bruce Peninsula (473)
-- come out at about a fifth of every other area (1,593 to 3,198). All three are
-- phase_1 areas. Kingston-Pembroke, also phase_1, is at 2,250 with the rest.
-- See docs/data-profile.md for what explains it.
SELECT
  catchment_area,
  est_phase,
  COUNT(*) AS num_sites,
  SUM(assisted_clients) AS total_assisted_clients,
  SUM(approved_expenditure) / SUM(assisted_clients) AS cost_per_assisted_client
FROM employment_lakehouse.gold.site_performance
WHERE approved_expenditure IS NOT NULL
  AND assisted_clients IS NOT NULL
GROUP BY catchment_area, est_phase
ORDER BY cost_per_assisted_client
