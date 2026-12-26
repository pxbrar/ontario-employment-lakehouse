# Gold: tables shaped for analysis, models and dashboards.
#
# Each one is built only from silver, so every figure here has already passed
# the silver rules. The gold rules check the things that only show up once the
# tables are joined: that outcomes add up, that rates are possible, and that
# every site found its region.
from pyspark import pipelines as dp

from utilities import dictionary, gold, rules

GOLD = {"quality": "gold"}


@dp.materialized_view(
    name="gold.site_performance",
    comment=dictionary.TABLES["gold.site_performance"],
    schema=dictionary.ddl("gold.site_performance"),
    table_properties=GOLD,
)
@dp.expect_all_or_fail(rules.SITE_PERFORMANCE["fail"])
@dp.expect_all(rules.SITE_PERFORMANCE["warn"])
def site_performance():
    df = gold.site_performance(
        spark.read.table("silver.es_site"),
        spark.read.table("silver.es_outcome_count"),
        spark.read.table("silver.es_funding"),
        spark.read.table("silver.lfs_region_month"),
    )
    return dictionary.ordered(df, "gold.site_performance")


@dp.materialized_view(
    name="gold.region_month",
    comment=dictionary.TABLES["gold.region_month"],
    schema=dictionary.ddl("gold.region_month"),
    table_properties=GOLD,
)
@dp.expect_all_or_fail(rules.REGION_MONTH["fail"])
@dp.expect_all(rules.REGION_MONTH["warn"])
def region_month():
    df = gold.region_month(spark.read.table("silver.lfs_region_month"))
    return dictionary.ordered(df, "gold.region_month")


@dp.materialized_view(
    name="gold.region_fiscal_year",
    comment=dictionary.TABLES["gold.region_fiscal_year"],
    schema=dictionary.ddl("gold.region_fiscal_year"),
    table_properties=GOLD,
)
@dp.expect_all_or_fail(rules.REGION_FISCAL_YEAR["fail"])
@dp.expect_all(rules.REGION_FISCAL_YEAR["warn"])
def region_fiscal_year():
    df = gold.region_fiscal_year(spark.read.table("gold.site_performance"))
    return dictionary.ordered(df, "gold.region_fiscal_year")


@dp.materialized_view(
    name="gold.region_month_features",
    comment=dictionary.TABLES["gold.region_month_features"],
    schema=dictionary.ddl("gold.region_month_features"),
    table_properties=GOLD,
)
@dp.expect_all_or_fail(rules.REGION_MONTH_FEATURES["fail"])
@dp.expect_all(rules.REGION_MONTH_FEATURES["warn"])
def region_month_features():
    df = gold.region_month_features(spark.read.table("gold.region_month"))
    return dictionary.ordered(df, "gold.region_month_features")


@dp.materialized_view(
    name="gold.data_dictionary",
    comment=dictionary.TABLES["gold.data_dictionary"],
    schema=dictionary.ddl("gold.data_dictionary"),
    table_properties=GOLD,
)
@dp.expect_all_or_fail(rules.DATA_DICTIONARY["fail"])
def data_dictionary():
    return dictionary.ordered(dictionary.dictionary_frame(spark), "gold.data_dictionary")
