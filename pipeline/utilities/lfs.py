"""Labour Force Survey transforms.

Source: Statistics Canada, table 14-10-0462-01, 'Labour force characteristics by
economic region, three-month moving average, unadjusted for seasonality'.
"""
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from utilities.common import clean_text, latest_file_per, number

KEY = ["ref_date", "geo", "labour_force_characteristics", "statistics"]


def region_month(lfs: DataFrame, province: str = "Ontario") -> DataFrame:
    """One row per month, geography and characteristic for one province and its
    economic regions, with the estimate and its standard errors side by side.

    Each monthly extract repeats the whole history and can revise it, so the
    newest file wins for every key.
    """
    geo = F.trim("geo")
    d = lfs.where((geo == province) | geo.endswith(f", {province}"))
    d = latest_file_per(d, KEY)

    statistic = F.trim("statistics")
    value = number("value")
    month_text = F.trim("ref_date")
    d = d.groupBy("ref_date", "geo", "dguid", "labour_force_characteristics", "uom").agg(
        F.max(F.when(statistic == "Estimate", value)).alias("estimate"),
        F.max(F.when(statistic == "Standard error of estimate", value)).alias("standard_error"),
        F.max(F.when(statistic == "Standard error of year-over-year change", value)).alias("standard_error_yoy_change"),
        F.max("_source_file").alias("_source_file"),
        F.max("_source_file_modified_at").alias("_source_file_modified_at"),
    )

    is_province = F.trim("geo") == province
    ref_month = F.when(month_text.rlike(r"^[0-9]{4}-(0[1-9]|1[0-2])$"), F.concat(month_text, F.lit("-01"))).cast("date")
    return d.select(
        ref_month.alias("ref_month"),
        # The published figure is a three-month moving average ending in ref_month.
        F.add_months(ref_month, -2).alias("window_start_month"),
        F.when(is_province, F.lit("province")).otherwise(F.lit("economic_region")).alias("geo_level"),
        F.when(is_province, F.substring("dguid", -2, 2)).otherwise(F.substring("dguid", -4, 4)).alias("geo_code"),
        F.regexp_replace(clean_text("geo"), f", {province}$", "").alias("geo_name"),
        F.lower(F.regexp_replace(clean_text("labour_force_characteristics"), r"[^A-Za-z0-9]+", "_")).alias("characteristic"),
        F.when(F.trim("uom") == "Percent", F.lit("percent"))
        .when(F.trim("uom") == "Persons in thousands", F.lit("persons_thousands"))
        .alias("unit"),
        "estimate",
        "standard_error",
        "standard_error_yoy_change",
        "_source_file",
        "_source_file_modified_at",
    )
