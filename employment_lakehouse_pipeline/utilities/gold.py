"""Gold transforms: silver tables shaped for analysis, models and dashboards.

Two rules hold everywhere in this module:

  * A figure is only calculated when every number it needs was published. If the
    ministry suppressed a count, the rate built on it is NULL. Nothing is imputed.
  * Division goes through try_divide, so a zero denominator gives NULL instead of
    an error under ANSI mode.
"""
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

# Flow-through funding rates from the ministry's contextual documentation for the
# financial dataset: dollars per target assisted-services client.
EMPLOYER_INCENTIVE_RATE = 190
CLIENT_SUPPORT_RATE = 10

RATE_CHARACTERISTICS = ["unemployment_rate", "employment_rate", "participation_rate"]
COUNT_CHARACTERISTICS = [
    "population",
    "labour_force",
    "employment",
    "full_time_employment",
    "part_time_employment",
    "unemployment",
    "not_in_labour_force",
]


def _ratio(numerator, denominator, digits: int = 4):
    return F.round(F.try_divide(numerator.cast("double"), denominator.cast("double")), digits)


def _fiscal_year_of(month):
    """The Ontario fiscal year (April to March) a month falls in, as '2022-23'."""
    start = F.when(F.month(month) >= 4, F.year(month)).otherwise(F.year(month) - 1)
    return F.concat(start.cast("string"), F.lit("-"), F.lpad(((start + 1) % 100).cast("string"), 2, "0"))


def _count(timepoint: str, outcome: str, group: str = "ALL"):
    match = (F.col("client_group") == group) & (F.col("timepoint") == timepoint) & (F.col("outcome") == outcome)
    return F.max(F.when(match, F.col("client_count")))


def region_fiscal_year_context(lfs_region_month: DataFrame) -> DataFrame:
    """Labour market conditions in each economic region for each fiscal year.

    The source figures are three-month moving averages, so the four windows ending
    in June, September, December and March cover a fiscal year exactly once. The
    annual figure is their mean, and is only given when all four are present.
    """
    quarters = lfs_region_month.where(
        (F.col("geo_level") == "economic_region")
        & F.col("characteristic").isin(RATE_CHARACTERISTICS)
        & F.month("ref_month").isin(3, 6, 9, 12)
    ).withColumn("fiscal_year", _fiscal_year_of(F.col("ref_month")))

    def annual(characteristic):
        value = F.when(F.col("characteristic") == characteristic, F.col("estimate"))
        return F.when(F.count(value) == 4, F.round(F.avg(value), 2))

    return quarters.groupBy("fiscal_year", F.col("geo_code").alias("economic_region_code")).agg(
        annual("unemployment_rate").alias("region_unemployment_rate"),
        annual("employment_rate").alias("region_employment_rate"),
        annual("participation_rate").alias("region_participation_rate"),
    )


def site_performance(sites: DataFrame, outcome_counts: DataFrame, funding: DataFrame, lfs_region_month: DataFrame) -> DataFrame:
    """One row per fiscal year and site: who was served, what happened to them,
    what it cost, and the labour market the site was working in."""
    everyone = F.col("client_group") == "ALL"
    at_exit = everyone & (F.col("timepoint") == "exit")
    outcomes = outcome_counts.groupBy("fiscal_year", "sds_id").agg(
        _count("service", "assisted").alias("assisted_clients"),
        _count("exit", "employed").alias("employed_at_exit"),
        _count("exit", "training_education").alias("in_training_or_education_at_exit"),
        _count("exit", "unemployed").alias("unemployed_at_exit"),
        F.sum(F.when(at_exit & F.col("client_count").isNotNull(), 1).otherwise(0)).cast("int").alias("exit_cells_published"),
        F.sum(F.when(at_exit, F.col("client_count"))).cast("int").alias("exit_total_published"),
        _count("three_month", "employed").alias("employed_at_3_months"),
        _count("three_month", "unknown").alias("unknown_at_3_months"),
        _count("three_month", "not_recorded").alias("not_recorded_at_3_months"),
        _count("service", "assisted", "OW").alias("ontario_works_clients"),
        _count("service", "assisted", "ODSP").alias("odsp_clients"),
        F.sum(F.when(everyone & (F.col("suppression") != "none"), 1).otherwise(0)).cast("int").alias("suppressed_cells"),
    )

    def line(code, column):
        return F.sum(F.when(F.col("budget_line_code") == code, F.col(column))).cast("decimal(16,2)")

    money = funding.groupBy("fiscal_year", "sds_id").agg(
        F.sum("allocation").cast("decimal(16,2)").alias("allocation"),
        F.sum("approved_expenditure").cast("decimal(16,2)").alias("approved_expenditure"),
        line("operating", "allocation").alias("operating_allocation"),
        line("employer_incentives", "allocation").alias("employer_incentives_allocation"),
        line("client_supports", "allocation").alias("client_supports_allocation"),
    )

    j = (
        sites.join(outcomes, ["fiscal_year", "sds_id"], "left")
        .join(money, ["fiscal_year", "sds_id"], "left")
        .join(region_fiscal_year_context(lfs_region_month), ["fiscal_year", "economic_region_code"], "left")
    )

    known_at_3_months = F.col("assisted_clients") - F.col("not_recorded_at_3_months") - F.col("unknown_at_3_months")
    target_from_incentives = F.try_divide(F.col("employer_incentives_allocation").cast("double"), F.lit(float(EMPLOYER_INCENTIVE_RATE)))
    target_from_supports = F.try_divide(F.col("client_supports_allocation").cast("double"), F.lit(float(CLIENT_SUPPORT_RATE)))
    lines_agree = F.abs(target_from_incentives - target_from_supports) <= 0.5
    implied_target = F.when(lines_agree, F.round(target_from_incentives)).cast("int")

    return (
        j.withColumn("with_known_outcome_at_3_months", known_at_3_months)
        .withColumn("implied_client_target", implied_target)
        .select(
            "fiscal_year",
            "sds_id",
            "site_name",
            "sp_id",
            "provider_name",
            "sector",
            "catchment_area",
            "est_phase",
            "economic_region_code",
            "economic_region",
            "eo_region",
            "local_office",
            "city",
            "assisted_clients",
            "employed_at_exit",
            "in_training_or_education_at_exit",
            "unemployed_at_exit",
            _ratio(F.col("employed_at_exit"), F.col("assisted_clients")).alias("employment_rate_at_exit"),
            _ratio(F.col("employed_at_exit") + F.col("in_training_or_education_at_exit"), F.col("assisted_clients")).alias(
                "employed_or_training_rate_at_exit"
            ),
            "employed_at_3_months",
            "with_known_outcome_at_3_months",
            _ratio(F.col("with_known_outcome_at_3_months"), F.col("assisted_clients")).alias("follow_up_rate_at_3_months"),
            _ratio(F.col("employed_at_3_months"), F.col("with_known_outcome_at_3_months")).alias("employment_rate_at_3_months"),
            "ontario_works_clients",
            "odsp_clients",
            _ratio(F.col("ontario_works_clients") + F.col("odsp_clients"), F.col("assisted_clients")).alias("social_assistance_share"),
            "allocation",
            "approved_expenditure",
            "operating_allocation",
            "employer_incentives_allocation",
            "client_supports_allocation",
            _ratio(F.col("approved_expenditure"), F.col("allocation")).alias("spend_rate"),
            F.try_divide(F.col("approved_expenditure"), F.col("assisted_clients")).cast("decimal(14,2)").alias("cost_per_assisted_client"),
            F.try_divide(F.col("approved_expenditure"), F.col("employed_at_exit")).cast("decimal(14,2)").alias("cost_per_client_employed_at_exit"),
            "implied_client_target",
            F.when(~F.col("in_financials"), F.lit("no_financial_record"))
            .when(F.col("implied_client_target").isNotNull(), F.lit("flow_through_lines_agree"))
            .otherwise(F.lit("flow_through_lines_disagree"))
            .alias("implied_target_basis"),
            _ratio(F.col("assisted_clients"), F.col("implied_client_target")).alias("implied_target_attainment"),
            "region_unemployment_rate",
            "region_employment_rate",
            "region_participation_rate",
            F.coalesce("suppressed_cells", F.lit(0)).alias("suppressed_cells"),
            F.coalesce("exit_cells_published", F.lit(0)).alias("exit_cells_published"),
            "exit_total_published",
            "in_outcomes",
            "in_financials",
        )
    )


def region_month(lfs_region_month: DataFrame) -> DataFrame:
    """One row per month and geography with each labour force characteristic in
    its own column, plus the unemployment rate twelve months earlier."""

    def estimate(characteristic):
        return F.max(F.when(F.col("characteristic") == characteristic, F.col("estimate")))

    def error(characteristic):
        return F.max(F.when(F.col("characteristic") == characteristic, F.col("standard_error")))

    wide = lfs_region_month.groupBy("ref_month", "window_start_month", "geo_level", "geo_code", "geo_name").agg(
        estimate("unemployment_rate").alias("unemployment_rate"),
        error("unemployment_rate").alias("unemployment_rate_standard_error"),
        estimate("employment_rate").alias("employment_rate"),
        error("employment_rate").alias("employment_rate_standard_error"),
        estimate("participation_rate").alias("participation_rate"),
        error("participation_rate").alias("participation_rate_standard_error"),
        *[estimate(c).alias(f"{c}_thousands") for c in COUNT_CHARACTERISTICS],
    )
    # A join, not lag(12): a missing month then gives NULL instead of the wrong month.
    year_ago = wide.select(
        F.add_months("ref_month", 12).alias("ref_month"),
        "geo_code",
        F.col("unemployment_rate").alias("unemployment_rate_year_ago"),
    )
    out = wide.join(year_ago, ["ref_month", "geo_code"], "left")
    return out.select(
        "ref_month",
        "window_start_month",
        _fiscal_year_of(F.col("ref_month")).alias("fiscal_year"),
        "geo_level",
        "geo_code",
        "geo_name",
        "unemployment_rate",
        "unemployment_rate_standard_error",
        "unemployment_rate_year_ago",
        F.round(F.col("unemployment_rate") - F.col("unemployment_rate_year_ago"), 1).alias("unemployment_rate_change_from_year_ago"),
        "employment_rate",
        "employment_rate_standard_error",
        "participation_rate",
        "participation_rate_standard_error",
        *[f"{c}_thousands" for c in COUNT_CHARACTERISTICS],
    )


def region_fiscal_year(site_performance: DataFrame) -> DataFrame:
    """Sites rolled up to economic region and fiscal year.

    A regional rate uses only the sites where both of its parts were published,
    and the table says how many sites that was, so a reader can see the coverage.
    """
    both = F.col("assisted_clients").isNotNull() & F.col("employed_at_exit").isNotNull()
    costed = F.col("assisted_clients").isNotNull() & F.col("approved_expenditure").isNotNull()
    g = site_performance.groupBy("fiscal_year", "economic_region_code", "economic_region").agg(
        F.count(F.lit(1)).cast("int").alias("sites"),
        F.count("assisted_clients").cast("int").alias("sites_with_published_clients"),
        F.sum(F.when(F.col("in_financials"), 1).otherwise(0)).cast("int").alias("sites_with_financials"),
        F.sum("assisted_clients").cast("int").alias("assisted_clients"),
        F.sum(F.when(both, F.col("employed_at_exit"))).cast("int").alias("employed_at_exit"),
        F.sum(F.when(both, F.col("assisted_clients"))).cast("int").alias("_assisted_for_rate"),
        F.sum("allocation").cast("decimal(16,2)").alias("allocation"),
        F.sum("approved_expenditure").cast("decimal(16,2)").alias("approved_expenditure"),
        F.sum(F.when(costed, F.col("approved_expenditure"))).alias("_expenditure_for_cost"),
        F.sum(F.when(costed, F.col("assisted_clients"))).alias("_assisted_for_cost"),
        F.max("region_unemployment_rate").alias("region_unemployment_rate"),
        F.max("region_employment_rate").alias("region_employment_rate"),
        F.max("region_participation_rate").alias("region_participation_rate"),
    )
    return g.select(
        "fiscal_year",
        "economic_region_code",
        "economic_region",
        "sites",
        "sites_with_published_clients",
        "sites_with_financials",
        "assisted_clients",
        "employed_at_exit",
        _ratio(F.col("employed_at_exit"), F.col("_assisted_for_rate")).alias("employment_rate_at_exit"),
        "allocation",
        "approved_expenditure",
        F.try_divide(F.col("_expenditure_for_cost"), F.col("_assisted_for_cost")).cast("decimal(14,2)").alias("cost_per_assisted_client"),
        "region_unemployment_rate",
        "region_employment_rate",
        "region_participation_rate",
    )


FORECAST_HORIZON_MONTHS = 3


def _lag(column: str, months: int, alias: str, source: DataFrame, keys=("geo_code",)) -> DataFrame:
    """The value of `column` `months` earlier, as a frame to join on. A join on the
    shifted month is used instead of lag() so that a gap in the series gives NULL
    and not the value from the wrong month."""
    return source.select(*keys, F.add_months("ref_month", months).alias("ref_month"), F.col(column).alias(alias))


def region_month_features(region_month: DataFrame) -> DataFrame:
    """Model features for each economic region and month: what is known at the end
    of ref_month about where the unemployment rate has been.

    The table is a feature table: one row per region and month, keyed on both, and
    every value comes from ref_month or earlier, so a model trained on it cannot
    see the future. The forecast target is the rate three months later, the first
    published figure that shares no months with the current one.
    """
    regions = region_month.where(F.col("geo_level") == "economic_region")
    province = region_month.where(F.col("geo_level") == "province")

    base = regions.select(
        "geo_code",
        "ref_month",
        "geo_name",
        "unemployment_rate",
        "unemployment_rate_standard_error",
        "participation_rate",
        "employment_rate",
    )
    for months, alias in [(1, "_ur_1"), (3, "_ur_3"), (9, "_ur_9"), (12, "_ur_12")]:
        base = base.join(_lag("unemployment_rate", months, alias, regions), ["geo_code", "ref_month"], "left")
    base = base.join(_lag("participation_rate", 12, "_pr_12", regions), ["geo_code", "ref_month"], "left")
    base = base.join(_lag("employment_rate", 3, "_er_3", regions), ["geo_code", "ref_month"], "left")

    prov = province.select("ref_month", F.col("unemployment_rate").alias("_prov_ur"))
    for months, alias in [(3, "_prov_3"), (9, "_prov_9"), (12, "_prov_12")]:
        prov = prov.join(_lag("unemployment_rate", months, alias, province, keys=()), "ref_month", "left")
    base = base.join(prov, "ref_month", "left")

    # mean of the last twelve published values, to measure how far the rate sits
    # from its own recent level
    recent = (
        regions.alias("now")
        .join(
            regions.alias("past"),
            (F.col("now.geo_code") == F.col("past.geo_code"))
            & (F.col("past.ref_month") <= F.col("now.ref_month"))
            & (F.col("past.ref_month") > F.add_months(F.col("now.ref_month"), -12)),
        )
        .groupBy(F.col("now.geo_code").alias("geo_code"), F.col("now.ref_month").alias("ref_month"))
        .agg(F.avg("past.unemployment_rate").alias("_mean_12"), F.count("past.unemployment_rate").alias("_n_12"))
    )
    base = base.join(recent, ["geo_code", "ref_month"], "left")

    def r(column, digits=2):
        return F.round(column, digits)

    target_month = F.add_months("ref_month", FORECAST_HORIZON_MONTHS)
    out = base.select(
        "geo_code",
        "ref_month",
        "geo_name",
        target_month.alias("target_month"),
        F.month(target_month).alias("target_month_of_year"),
        "unemployment_rate",
        r(F.col("unemployment_rate") - F.col("_ur_1")).alias("change_1_month"),
        r(F.col("unemployment_rate") - F.col("_ur_3")).alias("change_3_months"),
        r(F.col("unemployment_rate") - F.col("_ur_12")).alias("change_12_months"),
        # what the rate did over the same three calendar months one year ago
        r(F.col("_ur_9") - F.col("_ur_12")).alias("seasonal_change_last_year"),
        r(F.col("unemployment_rate") - F.when(F.col("_n_12") == 12, F.col("_mean_12")), 3).alias("gap_from_12_month_mean"),
        r(F.col("unemployment_rate") - F.col("_prov_ur")).alias("gap_from_province"),
        r(F.col("_prov_ur") - F.col("_prov_3")).alias("province_change_3_months"),
        r(F.col("_prov_9") - F.col("_prov_12")).alias("province_seasonal_change_last_year"),
        "participation_rate",
        r(F.col("participation_rate") - F.col("_pr_12")).alias("participation_change_12_months"),
        r(F.col("employment_rate") - F.col("_er_3")).alias("employment_rate_change_3_months"),
        "unemployment_rate_standard_error",
    )
    # A row is only a usable feature vector once a full year of history is behind it.
    return out.where(F.col("change_12_months").isNotNull() & F.col("gap_from_12_month_mean").isNotNull())
