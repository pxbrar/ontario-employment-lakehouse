-- Employment Service outcomes beside the regional labour market, by economic region.
--
-- Run in the Databricks SQL editor on 26 December 2026 against the gold layer.
-- It is the cross-check for the R analysis in docs/site-analysis.md: the regional
-- table R builds from the site file has to match these eleven rows.
--
-- Result: 11 rows, from Ottawa (unemployment 4.05, employed at exit 0.6692) to
-- Windsor-Sarnia (6.23 and 0.6795). The employment rate at exit stays between
-- 0.6564 and 0.7121 whatever the regional unemployment rate.
SELECT
  economic_region,
  sites_with_published_clients,
  assisted_clients,
  employed_at_exit,
  employment_rate_at_exit,
  region_unemployment_rate
FROM employment_lakehouse.gold.region_fiscal_year
ORDER BY region_unemployment_rate
