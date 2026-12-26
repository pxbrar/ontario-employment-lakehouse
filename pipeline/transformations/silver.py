# Silver: typed, cleaned and conformed tables, one row per real-world thing.
#
# The logic lives in utilities/ so it can be tested outside Databricks. This file
# only says which bronze tables feed which silver table and which rules apply.
from pyspark import pipelines as dp

from utilities import es, lfs, rules


@dp.materialized_view(
    name="silver.es_site",
    comment=(
        "One row per fiscal year and Employment Service delivery site: provider, sector, ministry "
        "catchment area and the Statistics Canada economic region it maps to."
    ),
    table_properties={"quality": "silver"},
)
@dp.expect_all_or_fail(rules.ES_SITE["fail"])
@dp.expect_all(rules.ES_SITE["warn"])
def es_site():
    return es.sites(
        spark.read.table("bronze.es_outcomes_site"),
        spark.read.table("bronze.es_financials"),
    )


@dp.materialized_view(
    name="silver.es_outcome_count",
    comment=(
        "Client counts by site, client group (ALL, OW, ODSP), timepoint and outcome. client_count is NULL "
        "where the ministry suppressed the cell; suppression says why. Counts are closed service plans."
    ),
    table_properties={"quality": "silver"},
)
@dp.expect_all_or_fail(rules.ES_OUTCOME_COUNT["fail"])
@dp.expect_all_or_drop(rules.ES_OUTCOME_COUNT["drop"])
@dp.expect_all(rules.ES_OUTCOME_COUNT["warn"])
def es_outcome_count():
    return es.outcome_counts(
        spark.read.table("bronze.es_outcomes_site"),
        spark.read.table("bronze.es_outcomes_site_sa"),
    )


@dp.materialized_view(
    name="silver.es_funding",
    comment="Allocation and ministry-approved expenditure in dollars by site and budget line. Unused lines are left out.",
    table_properties={"quality": "silver"},
)
@dp.expect_all_or_fail(rules.ES_FUNDING["fail"])
@dp.expect_all(rules.ES_FUNDING["warn"])
def es_funding():
    return es.funding(spark.read.table("bronze.es_financials"))


@dp.materialized_view(
    name="silver.lfs_region_month",
    comment=(
        "Labour force characteristics for Ontario and its 11 economic regions by month: estimate and standard "
        "errors. Three-month moving average ending in ref_month, not seasonally adjusted. Latest revision only."
    ),
    table_properties={"quality": "silver"},
)
@dp.expect_all_or_fail(rules.LFS_REGION_MONTH["fail"])
@dp.expect_all(rules.LFS_REGION_MONTH["warn"])
def lfs_region_month():
    return lfs.region_month(spark.read.table("bronze.lfs_economic_region"))
