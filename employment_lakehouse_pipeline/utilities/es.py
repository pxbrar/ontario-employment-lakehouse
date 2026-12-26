"""Employment Service (ES) transforms: bronze text tables to silver.

Sources: 'Employment Service (ES) Client Outcomes with Social Assistance Client
Subsets (2022-23)' and 'Employment Service program financials, 2022-23', both
published by the Ministry of Labour, Immigration, Training and Skills Development
on the Ontario Data Catalogue.
"""
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from utilities import reference as ref
from utilities.common import clean_text, dollars, fiscal_year_label, latest_file_per, lookup, whole_number


def _outcomes_long(df: DataFrame) -> DataFrame:
    """One row per site, client group, timepoint and outcome."""
    df = latest_file_per(df.withColumn("fiscal_year", fiscal_year_label("fiscal_year")), ["fiscal_year"])
    ids = ["fiscal_year", "eo_program", "sds_id", "client_group", "_source_file", "_source_file_modified_at"]
    long = df.unpivot(ids, list(ref.OUTCOME_COLUMNS), "source_column", "published_value")

    published = F.trim("published_value")
    is_number = published.rlike(r"^[0-9]{1,9}$")
    timepoint = lookup({k: v[0] for k, v in ref.OUTCOME_COLUMNS.items()}, "source_column")
    outcome = lookup({k: v[1] for k, v in ref.OUTCOME_COLUMNS.items()}, "source_column")
    suppression = (
        F.when(is_number, F.lit("none"))
        .when(F.coalesce(published, F.lit("")) == "", F.lit("missing"))
        .otherwise(F.coalesce(lookup(ref.SUPPRESSION_MARKERS, published), F.lit("unrecognised")))
    )
    return long.select(
        "fiscal_year",
        F.upper(F.trim("eo_program")).alias("program"),
        F.upper(F.trim("sds_id")).alias("sds_id"),
        "client_group",
        timepoint.alias("timepoint"),
        outcome.alias("outcome"),
        # NULL when the cell is suppressed. A suppressed cell is never treated as zero.
        whole_number("published_value").alias("client_count"),
        suppression.alias("suppression"),
        published.alias("published_value"),
        "source_column",
        "_source_file",
        "_source_file_modified_at",
    )


def outcome_counts(table1: DataFrame, table2: DataFrame) -> DataFrame:
    """Table 1 (all assisted clients) and Table 2 (clients who reported Ontario
    Works or ODSP as their income source) in one long table.

    A 'client' here is a closed service plan: the documentation says someone with
    two plans closed in the year is counted twice.
    """
    everyone = _outcomes_long(table1.withColumn("client_group", F.lit("ALL")))
    social_assistance = _outcomes_long(table2.withColumn("client_group", F.upper(F.trim("soi_ow_odsp"))))
    return everyone.unionByName(social_assistance)


def _catchment_area(col):
    """'Northeast / Nord-est' -> 'Northeast'; 'Windsor--Sarnia' -> 'Windsor-Sarnia'."""
    english = F.element_at(F.split(clean_text(col), " / "), 1)
    return F.regexp_replace(english, "-{2,}", "-")


def sites(table1: DataFrame, financials: DataFrame) -> DataFrame:
    """One row per fiscal year and service delivery site, with the attributes the
    two datasets hold between them and the Statistics Canada economic region."""
    o = latest_file_per(table1.withColumn("fiscal_year", fiscal_year_label("fiscal_year")), ["fiscal_year"])
    o = o.groupBy("fiscal_year", F.upper(F.trim("sds_id")).alias("sds_id")).agg(
        F.max("sds_name").alias("o_name"),
        F.max("sds_sec").alias("o_sector"),
        F.max("est_region").alias("o_region"),
        F.lit(True).alias("o_present"),
    )
    f = latest_file_per(financials.withColumn("fiscal_year", fiscal_year_label("fiscal_year_code")), ["fiscal_year"])
    f = f.groupBy("fiscal_year", F.upper(F.trim("sds_id")).alias("sds_id")).agg(
        F.max("sp_id").alias("f_sp_id"),
        F.max("sp_name").alias("f_sp_name"),
        F.max("sds_name").alias("f_name"),
        F.max("est_region").alias("f_region"),
        F.max("eo_region").alias("f_eo_region"),
        F.max("local_office_name").alias("f_office"),
        F.max("address").alias("f_address"),
        F.max("city").alias("f_city"),
        F.max("postal_code").alias("f_postal"),
        F.lit(True).alias("f_present"),
    )
    j = o.join(f, ["fiscal_year", "sds_id"], "full_outer")

    provider_id = F.coalesce(F.trim("f_sp_id"), F.substring("sds_id", 1, 4))
    city = F.upper(clean_text("f_city"))
    catchment = _catchment_area(F.coalesce("o_region", "f_region"))
    region_from_city = lookup(ref.CITY_ECONOMIC_REGION_OVERRIDES, city)
    region_code = F.coalesce(region_from_city, lookup(ref.CATCHMENT_TO_ECONOMIC_REGION, catchment))
    postal = F.upper(F.regexp_replace(F.coalesce("f_postal", F.lit("")), r"\s", ""))

    return j.select(
        "fiscal_year",
        "sds_id",
        provider_id.alias("sp_id"),
        F.coalesce(lookup(ref.SITE_NAME_CORRECTIONS, "sds_id"), clean_text("o_name"), clean_text("f_name")).alias("site_name"),
        F.coalesce(lookup(ref.PROVIDER_NAME_CORRECTIONS, provider_id), clean_text("f_sp_name")).alias("provider_name"),
        clean_text("o_sector").alias("sector"),
        catchment.alias("catchment_area"),
        lookup(ref.EST_PHASE, catchment).alias("est_phase"),
        region_code.alias("economic_region_code"),
        lookup(ref.ECONOMIC_REGIONS, region_code).alias("economic_region"),
        F.when(region_code.isNull(), None)
        .when(region_from_city.isNotNull(), F.lit("city"))
        .otherwise(F.lit("catchment_area"))
        .alias("economic_region_basis"),
        clean_text("f_eo_region").alias("eo_region"),
        F.regexp_replace(clean_text("f_office"), r" Office$", "").alias("local_office"),
        clean_text("f_address").alias("address"),
        city.alias("city"),
        # Ontario postal codes start with K, L, M, N or P. Twelve sites were
        # published without the first letter; those become NULL here, not a guess.
        F.when(postal.rlike(r"^[KLMNP][0-9][A-Z][0-9][A-Z][0-9]$"), postal).alias("postal_code"),
        F.coalesce("o_present", F.lit(False)).alias("in_outcomes"),
        F.coalesce("f_present", F.lit(False)).alias("in_financials"),
    )


def funding(financials: DataFrame) -> DataFrame:
    """One row per site and budget line that has money on it. The source has five
    lines for every site and leaves unused ones blank; blank lines are dropped."""
    f = latest_file_per(financials.withColumn("fiscal_year", fiscal_year_label("fiscal_year_code")), ["fiscal_year"])
    line = clean_text("budget_line")
    out = f.select(
        "fiscal_year",
        F.upper(F.trim("eo_program")).alias("program"),
        F.upper(F.trim("sds_id")).alias("sds_id"),
        lookup(ref.BUDGET_LINES, line).alias("budget_line_code"),
        line.alias("budget_line"),
        dollars("original_allocation_dollars").alias("allocation"),
        # The source column is spelled MINSTRY_APPROVED_EXPENDITURES_DOLLARS.
        dollars("minstry_approved_expenditures_dollars").alias("approved_expenditure"),
        "_source_file",
        "_source_file_modified_at",
    )
    return out.where(F.col("allocation").isNotNull() | F.col("approved_expenditure").isNotNull())
