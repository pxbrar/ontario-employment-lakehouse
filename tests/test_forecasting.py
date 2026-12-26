"""The feature table and the forecast model, on the published series."""
import numpy as np
import pandas as pd
import pytest
from pyspark.sql import functions as F

from utilities import gold

from forecasting import model as fm


@pytest.fixture(scope="session")
def feature_rows(spark, pipeline):
    return spark.read.table("gold.region_month_features").toPandas()


@pytest.fixture(scope="session")
def actuals(spark, pipeline):
    return spark.read.table("gold.region_month").where("geo_level = 'economic_region'").toPandas()


@pytest.fixture(scope="session")
def frame(feature_rows, actuals):
    return fm.training_frame(feature_rows, actuals)


@pytest.fixture(scope="session")
def results(frame):
    return fm.backtest(frame, 2017, 2026)


# ---------------------------------------------------------------- the feature table

def test_feature_table_is_keyed_on_region_and_month(spark, pipeline):
    df = spark.read.table("gold.region_month_features")
    assert df.count() == 11 * (189 - 12)  # every region, every month with a full year behind it
    assert df.select("geo_code", "ref_month").distinct().count() == df.count()
    assert df.where("geo_code = '35'").count() == 0  # regions only; the province is a feature, not a row
    assert "PRIMARY KEY (geo_code, ref_month TIMESERIES)" in pipeline["gold.region_month_features"]["schema"]


def test_features_match_a_hand_calculation(spark, pipeline):
    rate = {
        str(r.ref_month): r.unemployment_rate
        for r in spark.read.table("gold.region_month").where("geo_code = '3530'").collect()
    }
    row = spark.read.table("gold.region_month_features").where("geo_code = '3530' AND ref_month = '2026-09-01'").first()
    assert str(row.target_month) == "2026-12-01" and row.target_month_of_year == 12
    assert row.unemployment_rate == rate["2026-09-01"]
    assert row.change_1_month == pytest.approx(rate["2026-09-01"] - rate["2026-08-01"], abs=0.006)
    assert row.change_3_months == pytest.approx(rate["2026-09-01"] - rate["2026-06-01"], abs=0.006)
    assert row.change_12_months == pytest.approx(rate["2026-09-01"] - rate["2025-09-01"], abs=0.006)
    assert row.seasonal_change_last_year == pytest.approx(rate["2025-12-01"] - rate["2025-09-01"], abs=0.006)
    months = pd.date_range("2025-10-01", "2026-09-01", freq="MS").strftime("%Y-%m-%d")
    assert row.gap_from_12_month_mean == pytest.approx(rate["2026-09-01"] - np.mean([rate[m] for m in months]), abs=0.001)


def test_features_use_nothing_after_the_origin_month(spark, pipeline):
    """Rebuild the features from a series cut off at an origin month. If any
    feature looked ahead, the rows for that month would change."""
    origin = "2024-06-01"
    series = spark.read.table("gold.region_month")
    full = gold.region_month_features(series).where(F.col("ref_month") == origin)
    cut = gold.region_month_features(series.where(F.col("ref_month") <= origin)).where(F.col("ref_month") == origin)
    assert full.count() == cut.count() == 11
    assert full.exceptAll(cut).count() == 0 and cut.exceptAll(full).count() == 0


def test_a_gap_in_the_series_gives_no_features_rather_than_wrong_ones(spark, pipeline):
    series = spark.read.table("gold.region_month")
    holed = series.where("NOT (geo_code = '3530' AND ref_month = '2023-06-01')")
    features = gold.region_month_features(holed).where("geo_code = '3530'")
    # every row that would have needed June 2023 is gone: the month itself, and
    # the months 1, 3, 9 and 12 later, plus the eleven whose 12-month mean spans it
    assert features.where("ref_month = '2023-07-01'").count() == 0
    assert features.where("ref_month = '2024-06-01'").count() == 0
    assert features.where("ref_month = '2024-07-01'").count() == 1


# ---------------------------------------------------------------- labels and folds

def test_label_is_the_rate_published_three_months_later(frame, actuals):
    rows = fm.labelled(frame)
    assert len(frame) == 1947 and len(rows) == 1947 - 33 and len(fm.to_score(frame)) == 33
    one = rows[(rows.geo_code == "3530") & (rows.ref_month == "2026-08-01")].iloc[0]
    published = actuals[(actuals.geo_code == "3530") & (pd.to_datetime(actuals.ref_month) == "2026-11-01")].iloc[0]
    assert one.actual_rate == published.unemployment_rate == 7.3
    assert one[fm.TARGET] == pytest.approx(7.3 - one.unemployment_rate)
    assert set(fm.to_score(frame).target_month.dt.strftime("%Y-%m")) == {"2026-12", "2027-01", "2027-02"}


def test_each_fold_trains_only_on_outcomes_already_published(frame, results):
    rows = fm.labelled(frame)
    for year, fold in results.groupby("fold_year"):
        cutoff = pd.Timestamp(year, 1, 1)
        assert fold.ref_month.min() >= cutoff
        assert int(fold.training_rows.iloc[0]) == int((rows.target_month < cutoff).sum())
    assert sorted(results.fold_year.unique()) == list(range(2017, 2027))
    assert len(results) == 9 * 132 + 88  # 2026 has origins to August only


def test_baselines_are_what_they_say(results, frame):
    assert (results.forecast_persistence == results.unemployment_rate).all()
    merged = results.merge(frame[["geo_code", "ref_month", "seasonal_change_last_year"]], on=["geo_code", "ref_month"])
    expected = merged.unemployment_rate + merged.seasonal_change_last_year
    assert np.allclose(merged.forecast_same_change_as_last_year, expected)


# ---------------------------------------------------------------- results

def test_backtest_results_are_reproducible(frame, results):
    again = fm.backtest(frame, 2017, 2026)
    assert np.allclose(results.forecast_ridge, again.forecast_ridge)
    assert np.allclose(results.forecast_gradient_boosting, again.forecast_gradient_boosting)


def test_models_beat_persistence_and_the_summary_says_by_how_much(results):
    summary = fm.error_summary(results).set_index("method")
    assert summary.loc["persistence", "mae"] == pytest.approx(1.034, abs=0.002)
    assert summary.loc["ridge", "mae"] == pytest.approx(0.875, abs=0.01)
    assert summary.loc["gradient_boosting", "mae"] == pytest.approx(0.892, abs=0.02)
    assert summary.loc["ridge", "improvement_over_persistence"] == pytest.approx(0.154, abs=0.01)
    assert summary.loc["ridge", "mae_excluding_shock_years"] == pytest.approx(0.679, abs=0.01)
    assert summary.loc["persistence", "improvement_over_persistence"] == 0
    # repeating last year's move is worse than assuming no change: the seasonal
    # pattern in these small-sample regional series is not stable enough to copy
    assert summary.loc["same_change_as_last_year", "mae"] > summary.loc["persistence", "mae"]
    assert summary.loc["ridge", "years_better_than_persistence"] == 7


def test_champion_is_only_promoted_when_it_clears_the_bar(results):
    summary = fm.error_summary(results)
    assert fm.choose_champion(summary, minimum_improvement=0.05) == "ridge"
    assert fm.choose_champion(summary, minimum_improvement=0.30) is None
    assert fm.choose_champion(summary[summary.method.isin(fm.BASELINES)]) is None


def test_error_tables(results):
    by_year = fm.error_by(results, "fold_year").set_index("fold_year")
    assert by_year.loc[2020, "persistence"] > 2 and by_year.loc[2020, "ridge"] > 2  # nothing forecast the pandemic
    by_region = fm.error_by(results, "geo_name").set_index("geo_name")
    assert len(by_region) == 11
    assert by_region["ridge"].idxmax() == "Muskoka-Kawarthas"  # the smallest sample is the hardest to forecast


def test_forecasts_and_ranges(frame, results):
    offsets = fm.interval_offsets(results, "ridge", coverage=0.8)
    assert len(offsets) == 11 and (offsets.lower_offset < 0).all() and (offsets.upper_offset > 0).all()
    model = fm.fit("ridge", frame)
    out = fm.forecast(model, fm.to_score(frame), offsets)
    assert len(out) == 33 and out[["geo_code", "target_month"]].drop_duplicates().shape[0] == 33
    assert (out.forecast_low < out.forecast_rate).all() and (out.forecast_rate < out.forecast_high).all()
    assert np.allclose(out.forecast_rate, (out.rate_at_origin + out.forecast_change).round(2), atol=0.011)
    assert (out.forecast_persistence == out.rate_at_origin).all()
    assert out.forecast_rate.between(0, 25).all()
    # the range held the actual value about 80% of the time in the backtest it was built from
    checked = results.merge(offsets, on="geo_code")
    inside = (checked.actual_rate >= checked.forecast_ridge + checked.lower_offset) & (
        checked.actual_rate <= checked.forecast_ridge + checked.upper_offset
    )
    assert inside.mean() == pytest.approx(0.8, abs=0.03)


def test_model_only_needs_the_documented_features(frame):
    model = fm.fit("ridge", frame)
    rows = fm.to_score(frame)[fm.FEATURES]
    assert list(rows.columns) == fm.NUMERIC_FEATURES + fm.CATEGORICAL_FEATURES
    assert len(model.predict(rows)) == 33
