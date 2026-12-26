"""The checks made on forecasts after they are published."""
from datetime import date, datetime

import pandas as pd
import pytest

from forecasting import monitoring as mon
from forecasting import tables

REGIONS = [f"35{n:02d}" for n in range(10, 21)]  # eleven made-up region codes


def month(text):
    return pd.Timestamp(text + "-01")


def make_actuals(first, last, rate=6.0):
    months = pd.date_range(month(first), month(last), freq="MS")
    return pd.DataFrame(
        [
            {"geo_code": g, "ref_month": m, "unemployment_rate": rate, "unemployment_rate_standard_error": 0.5}
            for m in months
            for g in REGIONS
        ]
    )


def make_forecasts(first_origin, last_origin, forecast=6.2, baseline=6.9, half_range=0.5, version=1, scored="2026-01-01"):
    origins = pd.date_range(month(first_origin), month(last_origin), freq="MS")
    return pd.DataFrame(
        [
            {
                "geo_code": g, "geo_name": f"Region {g}", "origin_month": o, "target_month": o + pd.DateOffset(months=3),
                "rate_at_origin": baseline, "forecast_change": forecast - baseline, "forecast_rate": forecast,
                "forecast_low": forecast - half_range, "forecast_high": forecast + half_range,
                "forecast_persistence": baseline, "model_version": version, "scored_at": pd.Timestamp(scored),
            }
            for o in origins
            for g in REGIONS
        ]
    )


# ---------------------------------------------------------------- one forecast against one actual

def test_a_forecast_is_checked_only_once_its_target_month_is_published():
    actuals = make_actuals("2026-01", "2026-06", rate=6.0)
    forecasts = make_forecasts("2026-03", "2026-04", forecast=6.2, baseline=6.9)  # targets June and July
    rows = mon.accuracy(forecasts, actuals)
    assert len(rows) == 11 and set(rows["target_month"]) == {month("2026-06")}
    row = rows.iloc[0]
    assert row["error"] == pytest.approx(0.2) and row["absolute_error"] == pytest.approx(0.2)  # forecast too high
    assert row["persistence_error"] == pytest.approx(0.9)
    assert row["inside_range"] and row["within_2_standard_errors"] and row["beat_persistence"]
    assert list(rows.columns) == mon.ACCURACY_COLUMNS == list(tables.TYPES[tables.ACCURACY])


def test_an_actual_outside_the_range_and_a_worse_forecast_are_both_recorded():
    actuals = make_actuals("2026-01", "2026-06", rate=6.0)
    forecasts = make_forecasts("2026-03", "2026-03", forecast=7.5, baseline=6.1, half_range=0.4)
    row = mon.accuracy(forecasts, actuals).iloc[0]
    assert not row["inside_range"] and not row["beat_persistence"] and not row["within_2_standard_errors"]
    assert row["error"] == pytest.approx(1.5)


def test_the_forecast_scored_last_is_the_published_one():
    old = make_forecasts("2026-03", "2026-03", forecast=6.2, version=1, scored="2026-04-10")
    new = make_forecasts("2026-03", "2026-03", forecast=6.6, version=2, scored="2026-05-02")
    seen = mon.published(pd.concat([new, old], ignore_index=True))
    assert len(seen) == 11 and set(seen["model_version"]) == {2} and set(seen["forecast_rate"]) == {6.6}
    # both versions stay in the accuracy table; only the summary uses the published one
    assert len(mon.accuracy(pd.concat([new, old]), make_actuals("2026-01", "2026-06"))) == 22


@pytest.mark.parametrize(
    "today, expected",
    [
        (date(2026, 12, 26), "2026-11"),  # November came out in early December
        (date(2026, 12, 10), "2026-10"),  # before the 15th, November is not demanded yet
        (date(2027, 1, 15), "2026-12"),
        (date(2027, 1, 3), "2026-11"),
    ],
)
def test_which_month_should_be_loaded_by_a_given_day(today, expected):
    assert mon.expected_data_month(today) == month(expected)


# ---------------------------------------------------------------- the status of a run

def run(forecasts, actuals, today=date(2026, 12, 26), **settings):
    rows, summary = mon.check(forecasts, actuals, today=today, **settings)
    return summary


def test_waiting_when_no_forecast_has_matured():
    actuals = make_actuals("2025-01", "2026-11")
    forecasts = make_forecasts("2026-09", "2026-11")
    s = run(forecasts, actuals, champion_version=1)
    assert s["status"] == mon.WAITING
    assert s["forecasts_awaiting_actuals"] == 33 and s["forecasts_checked"] == 0
    assert s["next_target_month"] == month("2026-12") and "December 2026" in s["status_reason"]
    assert s["mae_model"] is None and s["window_forecasts"] == 0
    assert s["latest_data_month"] == month("2026-11") == s["expected_data_month"]


def test_not_scored_when_the_newest_month_has_no_forecast():
    actuals = make_actuals("2025-01", "2026-11")
    assert run(make_forecasts("2026-09", "2026-10"), actuals)["status"] == mon.NOT_SCORED
    empty = pd.DataFrame(columns=list(tables.COLUMNS[tables.FORECAST]))
    s = run(empty, actuals)
    assert s["status"] == mon.NOT_SCORED and "0 of 11" in s["status_reason"]


def test_not_scored_when_a_new_champion_has_not_scored_yet():
    s = run(make_forecasts("2026-09", "2026-11", version=1), make_actuals("2025-01", "2026-11"), champion_version=2)
    assert s["status"] == mon.NOT_SCORED and "Version 2" in s["status_reason"]


def test_stale_when_a_month_that_should_be_out_is_not_loaded():
    actuals = make_actuals("2025-01", "2026-11")
    forecasts = make_forecasts("2026-09", "2026-11")
    s = run(forecasts, actuals, today=date(2027, 1, 20))
    assert s["status"] == mon.STALE_DATA and "December 2026" in s["status_reason"]
    assert run(forecasts, actuals, today=date(2027, 1, 9))["status"] == mon.WAITING  # not due until the 15th


def test_too_early_until_enough_forecasts_have_been_checked():
    actuals = make_actuals("2025-01", "2026-11")
    forecasts = make_forecasts("2026-06", "2026-11")  # targets September 2026 on: three months matured
    s = run(forecasts, actuals)
    assert s["status"] == mon.TOO_EARLY and s["forecasts_checked"] == 33 and "needs 66" in s["status_reason"]
    assert s["mae_model"] == pytest.approx(0.2) and s["mae_persistence"] == pytest.approx(0.9)


def test_ok_when_the_model_beats_no_change_and_the_ranges_hold():
    actuals = make_actuals("2024-01", "2026-11")
    forecasts = make_forecasts("2025-03", "2026-11", forecast=6.2, baseline=6.9)
    s = run(forecasts, actuals)
    assert s["status"] == mon.OK
    assert s["window_forecasts"] == 132  # twelve target months, eleven regions
    assert s["window_first_target_month"] == month("2025-12") and s["window_last_target_month"] == month("2026-11")
    assert s["forecasts_checked"] == 18 * 11  # every matured forecast, not only the window
    assert s["improvement_over_persistence"] == pytest.approx(1 - 0.2 / 0.9)
    assert s["share_inside_range"] == 1.0 and s["bias"] == pytest.approx(0.2)


def test_review_when_the_model_is_no_better_than_no_change():
    actuals = make_actuals("2024-01", "2026-11")
    forecasts = make_forecasts("2025-03", "2026-11", forecast=6.9, baseline=6.3, half_range=2.0)
    s = run(forecasts, actuals)
    assert s["status"] == mon.REVIEW and "no better than assuming no change" in s["status_reason"]


def test_review_when_the_ranges_are_too_narrow():
    actuals = make_actuals("2024-01", "2026-11")
    forecasts = make_forecasts("2025-03", "2026-11", forecast=6.3, baseline=6.9, half_range=0.1)
    s = run(forecasts, actuals)
    assert s["status"] == mon.REVIEW and "inside the published range" in s["status_reason"]


def test_an_old_bad_stretch_outside_the_window_does_not_raise_a_review():
    actuals = make_actuals("2023-01", "2026-11")
    bad = make_forecasts("2024-03", "2025-08", forecast=7.5, baseline=6.1)   # targets to November 2025
    good = make_forecasts("2025-09", "2026-11", forecast=6.2, baseline=6.9)  # targets December 2025 on
    assert run(pd.concat([bad, good], ignore_index=True), actuals)["status"] == mon.OK


def test_every_status_that_needs_someone_is_listed():
    assert set(mon.ACTION_NEEDED) == {mon.REVIEW, mon.STALE_DATA, mon.NOT_SCORED}


# ---------------------------------------------------------------- rows ready for Spark

def test_rows_are_converted_to_plain_python_values():
    actuals = make_actuals("2026-01", "2026-06")
    rows = tables.rows_for(tables.ACCURACY, mon.accuracy(make_forecasts("2026-03", "2026-03"), actuals))
    first = rows[0]
    kinds = [type(v) for v in first]
    assert kinds[:6] == [str, str, date, date, int, datetime]
    assert all(k is float for k in kinds[6:16]) and all(k is bool for k in kinds[16:])

    _rows, summary = mon.check(make_forecasts("2026-09", "2026-11"), make_actuals("2025-01", "2026-11"), today=date(2026, 12, 26))
    summary["checked_at"] = datetime(2026, 12, 26, 17, 0)
    (row,) = tables.rows_for(tables.RUNS, [summary])
    by_name = dict(zip(tables.TYPES[tables.RUNS], row))
    assert by_name["mae_model"] is None and by_name["champion_version"] is None  # nothing to report yet
    assert by_name["latest_data_month"] == date(2026, 11, 1) and by_name["forecasts_awaiting_actuals"] == 33


def test_comments_can_be_written_as_sql_strings():
    for table, columns in tables.COLUMNS.items():
        assert "'" not in tables.TABLES[table]
        assert all("'" not in text for text in columns.values()), table


# ---------------------------------------------------------------- the rules, replayed over the real backtest

def test_the_review_rules_replayed_over_the_backtest(results):
    replayed = mon.replay(results, "ridge")
    assert len(replayed) == 105  # 116 target months, less the first eleven
    assert replayed["target_month"].min() == month("2018-03") and replayed["target_month"].max() == month("2026-11")

    # Rule 1 would have asked for a review in 12 of 105 windows: 2022-23 and early 2024.
    flagged = replayed[replayed["no_better_than_no_change"]]
    assert len(flagged) == 12
    assert flagged["target_month"].min() == month("2022-04") and flagged["target_month"].max() == month("2024-03")

    # Rule 2 would have fired only while the pandemic was inside the window.
    narrow = replayed[replayed["ranges_too_narrow"]]
    assert len(narrow) == 20
    assert narrow["target_month"].min() == month("2020-07") and narrow["target_month"].max() == month("2022-04")

    # A six-month window would have asked almost twice as often, which is why a year is used.
    six = mon.replay(results, "ridge", window_months=6)
    assert (len(six), int(six["no_better_than_no_change"].sum())) == (111, 21)

    # Today neither rule fires.
    now = replayed.iloc[-1]
    assert not now["no_better_than_no_change"] and not now["ranges_too_narrow"]
    assert now["mae_model"] == pytest.approx(0.667, abs=0.005) and now["mae_persistence"] == pytest.approx(0.759, abs=0.005)
