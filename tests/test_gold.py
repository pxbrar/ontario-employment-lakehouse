"""Gold tables, checked against figures worked out by hand from the published
files and against independent queries on silver."""
import pytest
from pyspark.sql import functions as F

from utilities import gold, reference


def table(spark, name):
    return spark.read.table(name)


def site(spark, sds_id):
    return table(spark, "gold.site_performance").where(F.col("sds_id") == sds_id).first()


# ---------------------------------------------------------------- gold.site_performance

def test_one_row_per_site(spark, pipeline):
    df = table(spark, "gold.site_performance")
    assert df.count() == 258
    assert df.select("fiscal_year", "sds_id").distinct().count() == 258


def test_a_site_matches_a_hand_calculation(spark, pipeline):
    # VPI Scarborough, from the published rows: 1,490 assisted, 1,044 employed at
    # exit; 536 employed, 200 unknown and 467 not recorded at three months;
    # allocations 1,585,942 + 284,810 + 14,990; expenditure 1,585,942 + 278,958 + 14,990.
    r = site(spark, "3000C")
    assert (r.assisted_clients, r.employed_at_exit, r.employed_at_3_months) == (1490, 1044, 536)
    assert r.employment_rate_at_exit == pytest.approx(1044 / 1490, abs=5e-5)
    assert r.with_known_outcome_at_3_months == 1490 - 467 - 200
    assert r.follow_up_rate_at_3_months == pytest.approx(823 / 1490, abs=5e-5)
    assert r.employment_rate_at_3_months == pytest.approx(536 / 823, abs=5e-5)
    assert (int(r.allocation), int(r.approved_expenditure)) == (1885742, 1879890)
    assert float(r.cost_per_assisted_client) == pytest.approx(1879890 / 1490, abs=0.005)
    assert float(r.cost_per_client_employed_at_exit) == pytest.approx(1879890 / 1044, abs=0.005)
    assert r.spend_rate == pytest.approx(1879890 / 1885742, abs=5e-5)
    assert r.social_assistance_share == pytest.approx((173 + 41) / 1490, abs=5e-5)
    assert (r.suppressed_cells, r.exit_cells_published, r.exit_total_published) == (0, 6, 1490)


def test_a_rate_is_null_when_a_count_it_needs_was_suppressed(spark, pipeline):
    df = table(spark, "gold.site_performance")
    assert df.where("employment_rate_at_exit IS NOT NULL").count() == 253
    assert df.where("employment_rate_at_exit IS NOT NULL AND (assisted_clients IS NULL OR employed_at_exit IS NULL)").count() == 0
    # Burlington Fast Track: training/education at exit was published as SP
    r = site(spark, "3086A")
    assert r.in_training_or_education_at_exit is None and r.employed_or_training_rate_at_exit is None
    assert r.employment_rate_at_exit == pytest.approx(261 / 386, abs=5e-5)
    # a fully suppressed Peel site has no rates and no costs, and nothing is zero-filled
    peel = site(spark, "3001E")
    assert peel.assisted_clients is None and peel.employment_rate_at_exit is None and peel.cost_per_assisted_client is None


def test_implied_target_is_only_given_where_both_funding_lines_agree(spark, pipeline):
    df = table(spark, "gold.site_performance")
    basis = {r.implied_target_basis: r["count"] for r in df.groupBy("implied_target_basis").count().collect()}
    assert basis == {"flow_through_lines_agree": 228, "flow_through_lines_disagree": 26, "no_financial_record": 4}
    assert df.where("implied_target_basis <> 'flow_through_lines_agree' AND implied_client_target IS NOT NULL").count() == 0
    r = site(spark, "3000C")  # 284,810 / 190 = 14,990 / 10 = 1,499
    assert r.implied_client_target == 1499 and r.implied_target_attainment == pytest.approx(1490 / 1499, abs=5e-5)
    assert site(spark, "3011A").implied_client_target is None  # 163,750 / 190 is 862; 11,250 / 10 is 1,125


def test_sites_with_no_recorded_expenditure_have_no_cost(spark, pipeline):
    df = table(spark, "gold.site_performance").where("in_financials AND approved_expenditure IS NULL")
    assert sorted(r.sds_id for r in df.collect()) == ["4110A", "4332A"]
    assert df.where("cost_per_assisted_client IS NOT NULL OR spend_rate IS NOT NULL").count() == 0


def test_regional_context_is_the_mean_of_the_four_fiscal_year_windows(spark, pipeline):
    lfs = table(spark, "silver.lfs_region_month").where(
        "geo_code = '3530' AND characteristic = 'unemployment_rate' "
        "AND ref_month IN ('2022-06-01', '2022-09-01', '2022-12-01', '2023-03-01')"
    )
    values = [r.estimate for r in lfs.collect()]
    assert len(values) == 4
    assert site(spark, "3000C").region_unemployment_rate == pytest.approx(sum(values) / 4, abs=0.006)
    assert table(spark, "gold.site_performance").where("region_unemployment_rate IS NULL").count() == 0
    # Burlington sites get Hamilton-Niagara's labour market, not Toronto's
    assert site(spark, "3086A").region_unemployment_rate != site(spark, "3000C").region_unemployment_rate


def test_an_incomplete_fiscal_year_gets_no_annual_figure(spark, pipeline):
    context = gold.region_fiscal_year_context(table(spark, "silver.lfs_region_month"))
    by_year = {r.fiscal_year: r.region_unemployment_rate for r in context.where("economic_region_code = '3530'").collect()}
    assert by_year["2022-23"] is not None
    assert by_year["2026-27"] is None  # data runs to November 2026: two of four windows
    assert by_year["2010-11"] is None  # data starts in March 2011: one window


def test_rollout_phase_is_set_for_every_site(spark, pipeline):
    df = table(spark, "gold.site_performance")
    assert df.where("est_phase IS NULL").count() == 0
    phase_1 = {r.catchment_area for r in df.where("est_phase = 'phase_1'").select("catchment_area").distinct().collect()}
    assert phase_1 == {"York", "Halton", "Stratford-Bruce Peninsula", "Kingston-Pembroke"}
    assert set(reference.EST_PHASE) == set(reference.CATCHMENT_TO_ECONOMIC_REGION)


def test_three_phase_1_areas_show_part_year_funding(spark, pipeline):
    """A property of the 2022-23 data that every cost comparison has to respect:
    in York, Halton and Stratford-Bruce the ministry's financial records come to
    a fraction of the cost per client seen everywhere else."""
    df = table(spark, "gold.site_performance").where("assisted_clients IS NOT NULL AND approved_expenditure IS NOT NULL")
    cost = {
        r.catchment_area: float(r.c)
        for r in df.groupBy("catchment_area").agg((F.sum("approved_expenditure") / F.sum("assisted_clients")).alias("c")).collect()
    }
    early = {"York", "Halton", "Stratford-Bruce Peninsula"}
    assert all(cost[a] < 600 for a in early)
    assert all(c > 1500 for a, c in cost.items() if a not in early)


# ---------------------------------------------------------------- gold.region_month

def test_region_month_is_one_row_per_month_and_geography(spark, pipeline):
    df = table(spark, "gold.region_month")
    assert df.count() == 12 * 189
    assert df.select("ref_month", "geo_code").distinct().count() == df.count()


def test_region_month_values_and_year_ago(spark, pipeline):
    df = table(spark, "gold.region_month").where("geo_code = '3530'")
    now = df.where("ref_month = '2026-11-01'").first()
    before = df.where("ref_month = '2025-11-01'").first()
    assert now.unemployment_rate == 7.3 and now.fiscal_year == "2026-27"
    assert now.unemployment_rate_year_ago == before.unemployment_rate
    assert now.unemployment_rate_change_from_year_ago == pytest.approx(7.3 - before.unemployment_rate, abs=0.051)
    assert now.unemployment_rate_standard_error is not None and now.population_thousands is not None
    # the first twelve months have no year-ago value
    assert table(spark, "gold.region_month").where("unemployment_rate_year_ago IS NULL").count() == 12 * 12


@pytest.mark.parametrize("month, expected", [("2022-04-01", "2022-23"), ("2023-03-01", "2022-23"), ("2023-04-01", "2023-24"), ("1999-12-01", "1999-00"), ("2000-01-01", "1999-00")])
def test_fiscal_year_of(spark, month, expected):
    row = spark.createDataFrame([(month,)], "m string").select(gold._fiscal_year_of(F.to_date("m")).alias("fy")).first()
    assert row.fy == expected


# ---------------------------------------------------------------- gold.region_fiscal_year

def test_region_roll_up_accounts_for_every_site(spark, pipeline):
    df = table(spark, "gold.region_fiscal_year")
    assert df.count() == 11
    total = df.agg(F.sum("sites").alias("s"), F.sum("assisted_clients").alias("a"), F.sum("allocation").alias("al")).first()
    assert (total.s, total.a, int(total.al)) == (258, 104030, 214511987)
    toronto = df.where("economic_region_code = '3530'").first()
    assert (toronto.sites, toronto.sites_with_published_clients, toronto.sites_with_financials) == (97, 94, 94)


def test_region_rate_uses_only_sites_with_both_counts(spark, pipeline):
    sites = table(spark, "gold.site_performance").where(
        "economic_region_code = '3540' AND assisted_clients IS NOT NULL AND employed_at_exit IS NOT NULL"
    )
    expected = sites.agg((F.sum("employed_at_exit") / F.sum("assisted_clients")).alias("r")).first().r
    got = table(spark, "gold.region_fiscal_year").where("economic_region_code = '3540'").first()
    assert got.employment_rate_at_exit == pytest.approx(expected, abs=5e-5)
