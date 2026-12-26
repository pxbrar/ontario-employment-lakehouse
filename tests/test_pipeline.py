"""The pipeline run end to end on the published files, checked against figures
worked out independently when the data was profiled (docs/data-profile.md)."""
from pyspark.sql import functions as F

NO_FINANCIALS = ["3001E", "4014A", "4042D", "4273C"]


def table(spark, name):
    return spark.read.table(name)


# ---------------------------------------------------------------- bronze

def test_bronze_keeps_every_published_row(spark, pipeline):
    assert pipeline["bronze.es_outcomes_site"]["rows"] == 258
    assert pipeline["bronze.es_outcomes_site_sa"]["rows"] == 504
    assert pipeline["bronze.es_financials"]["rows"] == 1270
    # sample extract: 74,088 rows; full Statistics Canada file: 402,192
    assert pipeline["bronze.lfs_economic_region"]["rows"] in (74088, 402192)


def test_bronze_is_text_with_lineage(spark, pipeline):
    for name in [n for n in pipeline if n.startswith("bronze.")]:
        df = table(spark, name)
        business = [f for f in df.schema.fields if not f.name.startswith("_")]
        assert all(f.dataType.simpleString() == "string" for f in business), name
        assert {"_source_file", "_source_file_modified_at", "_ingested_at"} <= set(df.columns), name
        assert all(c == c.lower() and " " not in c for c in df.columns), name


def test_bronze_keeps_suppression_markers_as_published(spark, pipeline):
    df = table(spark, "bronze.es_outcomes_site")
    assert df.where("num_assist = 'x'").count() == 4
    assert df.where("out_3_sum_te = 'SP'").count() == 54


# ---------------------------------------------------------------- silver.es_site

def test_site_is_one_row_per_year_and_site(spark, pipeline):
    df = table(spark, "silver.es_site")
    assert df.count() == 258
    assert df.select("fiscal_year", "sds_id").distinct().count() == 258
    assert [r.fiscal_year for r in df.select("fiscal_year").distinct().collect()] == ["2022-23"]


def test_sites_missing_from_financials_are_kept_and_flagged(spark, pipeline):
    df = table(spark, "silver.es_site")
    missing = sorted(r.sds_id for r in df.where("NOT in_financials").collect())
    assert missing == NO_FINANCIALS
    assert df.where("NOT in_outcomes").count() == 0


def test_catchment_areas_are_conformed(spark, pipeline):
    areas = {r.catchment_area for r in table(spark, "silver.es_site").select("catchment_area").distinct().collect()}
    assert len(areas) == 15
    assert {"Northeast", "Northwest", "Windsor-Sarnia", "Kitchener-Waterloo-Barrie"} <= areas
    assert not any("--" in a or "/" in a for a in areas)


def test_economic_region_mapping_and_burlington_override(spark, pipeline):
    df = table(spark, "silver.es_site")
    assert df.where("economic_region_code IS NULL").count() == 0
    burlington = df.where("city = 'BURLINGTON'").collect()
    assert sorted(r.sds_id for r in burlington) == ["3086A", "4150C", "4159B"]
    assert {(r.catchment_area, r.economic_region, r.economic_region_basis) for r in burlington} == {
        ("Halton", "Hamilton-Niagara Peninsula", "city")
    }
    # the other five Halton sites stay in the Toronto economic region
    assert df.where("catchment_area = 'Halton' AND economic_region = 'Toronto'").count() == 5
    assert df.where("catchment_area IN ('Durham', 'York', 'Peel') AND economic_region <> 'Toronto'").count() == 0


def test_text_is_cleaned(spark, pipeline):
    df = table(spark, "silver.es_site")
    text = [f.name for f in df.schema.fields if f.dataType.simpleString() == "string"]
    for column in text:
        dirty = df.where(F.col(column).rlike("\u00a0|  |^ | $")).count()
        assert dirty == 0, column
    names = {r.sds_id: r.site_name for r in df.select("sds_id", "site_name").collect()}
    assert names["3779A"] == "La Cité - Orleans - Centrum Blvd"
    assert names["3007I"] == "YMCA of Greater Toronto - Pickering"
    assert names["3000K"] == "VPI - Richmond Hill"
    providers = {r.sp_id: r.provider_name for r in df.select("sp_id", "provider_name").distinct().collect()}
    assert providers["4118"] == "Collège Boréal d'arts appliqués et de technologie"
    assert df.where("address RLIKE 'a$' AND address RLIKE '(ST|RD|AVE|DR)a$'").count() == 0


def test_postal_codes_are_valid_or_null(spark, pipeline):
    df = table(spark, "silver.es_site")
    assert df.where("in_financials AND postal_code IS NULL").count() == 12
    assert df.where("postal_code IS NOT NULL AND NOT postal_code RLIKE '^[KLMNP][0-9][A-Z][0-9][A-Z][0-9]$'").count() == 0


def test_local_office_names_are_conformed(spark, pipeline):
    offices = {r.local_office for r in table(spark, "silver.es_site").where("in_financials").select("local_office").distinct().collect()}
    assert len(offices) == 25  # 'Toronto South' and 'Toronto South Office' are one office
    assert not any(o.endswith(" Office") for o in offices)


# ---------------------------------------------------------------- silver.es_outcome_count

def test_outcome_counts_shape(spark, pipeline):
    df = table(spark, "silver.es_outcome_count")
    assert df.count() == (258 + 504) * 13
    assert df.select("fiscal_year", "sds_id", "client_group", "timepoint", "outcome").distinct().count() == df.count()
    assert {r.client_group for r in df.select("client_group").distinct().collect()} == {"ALL", "OW", "ODSP"}


def test_outcome_totals_match_the_published_file(spark, pipeline):
    df = table(spark, "silver.es_outcome_count").where("client_group = 'ALL'")
    totals = {(r.timepoint, r.outcome): r.n for r in df.groupBy("timepoint", "outcome").agg(F.sum("client_count").alias("n")).collect()}
    assert totals[("service", "assisted")] == 104030
    assert totals[("exit", "employed")] == 70940


def test_suppressed_cells_are_null_never_zero(spark, pipeline):
    df = table(spark, "silver.es_outcome_count")
    everyone = df.where("client_group = 'ALL'")
    assert everyone.where("suppression = 'primary'").count() == 357
    assert everyone.where("suppression = 'secondary'").count() == 158
    assert df.where("suppression <> 'none' AND client_count IS NOT NULL").count() == 0
    assert df.where("suppression = 'none' AND client_count IS NULL").count() == 0
    assert df.where("client_count BETWEEN 1 AND 5").count() == 0


def test_exit_outcomes_add_up_to_assisted_clients_where_all_are_published(spark, pipeline):
    df = table(spark, "silver.es_outcome_count").where("client_group = 'ALL'")
    assisted = df.where("outcome = 'assisted'").select("sds_id", F.col("client_count").alias("assisted"))
    exits = (
        df.where("timepoint = 'exit'")
        .groupBy("sds_id")
        .agg(F.sum("client_count").alias("total"), F.count("client_count").alias("published"))
        .where("published = 6")
    )
    checked = exits.join(assisted, "sds_id").where("assisted IS NOT NULL")
    assert checked.count() == 165
    assert checked.where("total <> assisted").count() == 0


# ---------------------------------------------------------------- silver.es_funding

def test_funding_totals_and_blank_lines(spark, pipeline):
    df = table(spark, "silver.es_funding")
    assert df.count() == 1270 - 505  # 505 site-lines have no money on them
    total = df.agg(F.sum("allocation").alias("a"), F.sum("approved_expenditure").alias("e")).first()
    assert int(total.a) == 214511987
    assert int(total.e) == 206937378
    assert df.select("fiscal_year", "sds_id", "budget_line_code").distinct().count() == df.count()
    assert {r.budget_line_code for r in df.select("budget_line_code").distinct().collect()} == {
        "operating", "employer_incentives", "client_supports", "field_support", "other",
    }


def test_every_funded_site_exists_in_the_site_table(spark, pipeline):
    funded = table(spark, "silver.es_funding").select("fiscal_year", "sds_id").distinct()
    assert funded.count() == 254
    assert funded.join(table(spark, "silver.es_site"), ["fiscal_year", "sds_id"], "left_anti").count() == 0


# ---------------------------------------------------------------- silver.lfs_region_month

def test_lfs_is_ontario_only_and_complete(spark, pipeline):
    df = table(spark, "silver.lfs_region_month")
    assert df.count() == 12 * 189 * 10
    assert df.select("ref_month", "geo_code", "characteristic").distinct().count() == df.count()
    geos = {r.geo_code: r.geo_name for r in df.select("geo_code", "geo_name").distinct().collect()}
    assert len(geos) == 12 and geos["35"] == "Ontario" and geos["3530"] == "Toronto"
    assert not any("Quebec" in n or n == "Canada" for n in geos.values())
    span = df.agg(F.min("ref_month").alias("lo"), F.max("ref_month").alias("hi")).first()
    assert (str(span.lo), str(span.hi)) == ("2011-03-01", "2026-11-01")


def test_lfs_values_and_standard_errors(spark, pipeline):
    df = table(spark, "silver.lfs_region_month")
    toronto = df.where("geo_code = '3530' AND characteristic = 'unemployment_rate' AND ref_month = '2026-11-01'").first()
    assert toronto.estimate == 7.3 and toronto.unit == "percent"
    assert toronto.standard_error is not None and str(toronto.window_start_month) == "2026-09-01"
    assert df.where("estimate IS NULL").count() == 0
    rates = df.where("characteristic = 'unemployment_rate'")
    assert rates.where("standard_error IS NULL").count() == 0
    assert df.where("characteristic = 'population' AND standard_error IS NOT NULL").count() == 0


def test_site_regions_join_to_the_labour_force_table(spark, pipeline):
    sites = table(spark, "silver.es_site").select("economic_region_code").distinct()
    regions = table(spark, "silver.lfs_region_month").where("geo_level = 'economic_region'").select(F.col("geo_code").alias("economic_region_code")).distinct()
    assert sites.join(regions, "economic_region_code", "left_anti").count() == 0


# ---------------------------------------------------------------- rules

EXPECTED_WARNINGS = {
    ("silver.es_site", "has_financials"): 4,
    ("silver.es_site", "valid_postal_code"): 12,
    ("silver.es_funding", "expenditure_recorded"): 12,
}


def test_rules_find_exactly_the_known_defects(pipeline):
    found = {
        (name, rule): result["violations"]
        for name, info in pipeline.items()
        for rule, result in info["rules"].items()
        if result["violations"]
    }
    assert found == EXPECTED_WARNINGS


def test_no_rule_can_evaluate_to_null(pipeline):
    nulls = {(name, rule): r["nulls"] for name, info in pipeline.items() for rule, r in info["rules"].items() if r["nulls"]}
    assert nulls == {}


def test_every_table_has_rules_and_a_description(pipeline):
    assert len(pipeline) == 12
    for name, info in pipeline.items():
        assert info["rules"], name
        assert len(info["comment"]) > 40, name
