# Silver: typed, cleaned and conformed tables, one row per real-world thing.
#
# The logic lives in utilities/ so it can be tested outside Databricks. This file
# only says which bronze tables feed which silver table and which rules apply.
# Each table declares its schema from utilities/dictionary.py, which is how the
# column descriptions reach Unity Catalog.
from pyspark import pipelines as dp

from utilities import dictionary, es, lfs, rules

SILVER = {"quality": "silver"}


@dp.materialized_view(
    name="silver.es_site",
    comment=dictionary.TABLES["silver.es_site"],
    schema=dictionary.ddl("silver.es_site"),
    table_properties=SILVER,
)
@dp.expect_all_or_fail(rules.ES_SITE["fail"])
@dp.expect_all(rules.ES_SITE["warn"])
def es_site():
    df = es.sites(
        spark.read.table("bronze.es_outcomes_site"),
        spark.read.table("bronze.es_financials"),
    )
    return dictionary.ordered(df, "silver.es_site")


@dp.materialized_view(
    name="silver.es_outcome_count",
    comment=dictionary.TABLES["silver.es_outcome_count"],
    schema=dictionary.ddl("silver.es_outcome_count"),
    table_properties=SILVER,
)
@dp.expect_all_or_fail(rules.ES_OUTCOME_COUNT["fail"])
@dp.expect_all_or_drop(rules.ES_OUTCOME_COUNT["drop"])
@dp.expect_all(rules.ES_OUTCOME_COUNT["warn"])
def es_outcome_count():
    df = es.outcome_counts(
        spark.read.table("bronze.es_outcomes_site"),
        spark.read.table("bronze.es_outcomes_site_sa"),
    )
    return dictionary.ordered(df, "silver.es_outcome_count")


@dp.materialized_view(
    name="silver.es_funding",
    comment=dictionary.TABLES["silver.es_funding"],
    schema=dictionary.ddl("silver.es_funding"),
    table_properties=SILVER,
)
@dp.expect_all_or_fail(rules.ES_FUNDING["fail"])
@dp.expect_all(rules.ES_FUNDING["warn"])
def es_funding():
    df = es.funding(spark.read.table("bronze.es_financials"))
    return dictionary.ordered(df, "silver.es_funding")


@dp.materialized_view(
    name="silver.lfs_region_month",
    comment=dictionary.TABLES["silver.lfs_region_month"],
    schema=dictionary.ddl("silver.lfs_region_month"),
    table_properties=SILVER,
)
@dp.expect_all_or_fail(rules.LFS_REGION_MONTH["fail"])
@dp.expect_all(rules.LFS_REGION_MONTH["warn"])
def lfs_region_month():
    df = lfs.region_month(spark.read.table("bronze.lfs_economic_region"))
    return dictionary.ordered(df, "silver.lfs_region_month")
