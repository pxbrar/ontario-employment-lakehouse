# Bronze: the files exactly as published, one streaming table per feed.
#
# Nothing is cleaned or typed here. Each row keeps the path and modification time
# of the file it came from, which is what lets silver pick the newest publication
# and lets anyone trace a number back to a file.
from pyspark import pipelines as dp

from utilities import ingest, rules
from utilities.common import to_bronze

# Set 'landing_root' in the pipeline's Configuration to use a different catalog.
LANDING = spark.conf.get("landing_root", "/Volumes/employment_lakehouse/landing/raw")


@dp.table(
    name="bronze.es_outcomes_site",
    comment="ES client outcomes by service delivery site (Table 1), as published. Text columns, append-only.",
    table_properties={"quality": "bronze"},
)
@dp.expect_all(rules.BRONZE["warn"])
def es_outcomes_site():
    return to_bronze(ingest.read_landing(spark, f"{LANDING}/es_outcomes_table1"))


@dp.table(
    name="bronze.es_outcomes_site_sa",
    comment="ES client outcomes by site for clients reporting Ontario Works or ODSP (Table 2), as published.",
    table_properties={"quality": "bronze"},
)
@dp.expect_all(rules.BRONZE["warn"])
def es_outcomes_site_sa():
    return to_bronze(ingest.read_landing(spark, f"{LANDING}/es_outcomes_table2"))


@dp.table(
    name="bronze.es_financials",
    comment="ES allocations and ministry-approved expenditure by site and budget line, as published.",
    table_properties={"quality": "bronze"},
)
@dp.expect_all(rules.BRONZE["warn"])
def es_financials():
    return to_bronze(ingest.read_landing(spark, f"{LANDING}/es_financials"))


@dp.table(
    name="bronze.lfs_economic_region",
    comment="Statistics Canada table 14-10-0462-01, every monthly extract as published (all of Canada).",
    table_properties={"quality": "bronze"},
)
@dp.expect_all(rules.BRONZE["warn"])
def lfs_economic_region():
    return to_bronze(ingest.read_landing(spark, f"{LANDING}/lfs_economic_region"))
