-- Validation queries for the silver layer.
--
-- Run in the Databricks SQL editor on 26 December 2026, after the first full
-- pipeline run. Each query lists the rows behind one data-quality rule that the
-- pipeline reports as unmet, so the count in the pipeline's Tables panel can be
-- checked against the actual sites.

-- 1. Sites with outcomes but no financial record.
--    Rule: silver.es_site / has_financials
--    Returned 4 rows: 3001E, 4014A, 4042D (Peel) and 4273C (Kitchener-Waterloo-Barrie).
SELECT
  sds_id,
  site_name,
  catchment_area
FROM employment_lakehouse.silver.es_site
WHERE NOT COALESCE(in_financials, FALSE)
ORDER BY sds_id;

-- 2. Sites with a financial record but no valid postal code.
--    Rule: silver.es_site / valid_postal_code
--    Returned 12 rows: 3086D, 3138C, 3492D, 3738A, 3738B, 3775A, 3834A, 4083A,
--    4321D, 4343F, 4344A, 5185A.
--    The in_financials condition matters: postal_code IS NULL on its own returns
--    16, because the four sites from query 1 have no address at all.
SELECT sds_id, site_name, city
FROM employment_lakehouse.silver.es_site
WHERE in_financials = TRUE
  AND postal_code IS NULL
ORDER BY sds_id;
