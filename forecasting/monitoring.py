"""Checks on the forecasts after they are published.

Plain pandas, like model.py, so the same functions run in the monitoring
notebook and in the local tests.

Two questions are asked on every run:

1. Is everything in place? The newest month of data has been forecast by the
   current champion, and the data is not behind the publication calendar.
2. Is the model still earning its place? Every forecast whose target month has
   since been published is compared with the actual figure, with the no-change
   baseline, and with the range that was published alongside it.

The answer is one status and one sentence saying why, so a scheduled job or a
dashboard can show it without anyone reading a chart.
"""
import pandas as pd

OK = "ok"                  # checked, and the model is doing its job
WAITING = "waiting"        # nothing can be checked yet: no forecast has reached its target month
TOO_EARLY = "too_early"    # some forecasts have been checked, too few to judge
REVIEW = "review"          # the model is no better than no change, or its ranges are too narrow
STALE_DATA = "stale_data"  # a month that should have been published is not loaded
NOT_SCORED = "not_scored"  # the newest data has no forecast from the current champion
ACTION_NEEDED = (REVIEW, STALE_DATA, NOT_SCORED)

# Defaults, chosen by replaying the rules over the backtest (see replay below and
# docs/model.md). A year of target months keeps a single bad season from raising
# a review; half a year is the least that is judged at all.
WINDOW_MONTHS = 12
MINIMUM_FORECASTS = 66
MINIMUM_INSIDE_RANGE = 0.6  # the ranges are built to hold the actual figure about 80% of the time
RELEASE_DAY = 15            # by this day, last month's Labour Force Survey has been published

ACCURACY_COLUMNS = [
    "geo_code", "geo_name", "origin_month", "target_month", "model_version", "scored_at",
    "forecast_rate", "forecast_low", "forecast_high", "forecast_persistence",
    "actual_rate", "actual_standard_error",
    "error", "absolute_error", "persistence_error", "persistence_absolute_error",
    "inside_range", "within_2_standard_errors", "beat_persistence",
]


def published(forecasts: pd.DataFrame) -> pd.DataFrame:
    """The forecast a reader would have seen: for each region and origin month,
    the row that was scored last. A newly promoted model scores the open months
    again, and its forecast replaces the earlier one."""
    if forecasts.empty:
        return forecasts.copy()
    newest = forecasts.sort_values("scored_at").drop_duplicates(["geo_code", "origin_month"], keep="last")
    return newest.sort_values(["target_month", "geo_code"]).reset_index(drop=True)


def accuracy(forecasts: pd.DataFrame, actuals: pd.DataFrame) -> pd.DataFrame:
    """One row per forecast whose target month has since been published, with how
    far off it was and how the no-change baseline would have done."""
    f = forecasts.copy()
    for column in ("origin_month", "target_month"):
        f[column] = pd.to_datetime(f[column])
    f["geo_code"] = f["geo_code"].astype(str)
    a = actuals[["geo_code", "ref_month", "unemployment_rate", "unemployment_rate_standard_error"]].rename(
        columns={
            "ref_month": "target_month",
            "unemployment_rate": "actual_rate",
            "unemployment_rate_standard_error": "actual_standard_error",
        }
    )
    a["target_month"] = pd.to_datetime(a["target_month"])
    a["geo_code"] = a["geo_code"].astype(str)
    out = f.merge(a[a["actual_rate"].notna()], on=["geo_code", "target_month"], how="inner", validate="many_to_one")
    out["error"] = (out["forecast_rate"] - out["actual_rate"]).round(2)
    out["absolute_error"] = out["error"].abs()
    out["persistence_error"] = (out["forecast_persistence"] - out["actual_rate"]).round(2)
    out["persistence_absolute_error"] = out["persistence_error"].abs()
    out["inside_range"] = (out["actual_rate"] >= out["forecast_low"]) & (out["actual_rate"] <= out["forecast_high"])
    out["within_2_standard_errors"] = out["absolute_error"] <= 2 * out["actual_standard_error"]
    out["beat_persistence"] = out["absolute_error"] < out["persistence_absolute_error"]
    return out[ACCURACY_COLUMNS].sort_values(["target_month", "geo_code", "model_version"]).reset_index(drop=True)


def expected_data_month(today, release_day: int = RELEASE_DAY) -> pd.Timestamp:
    """The newest month that should be loaded by now. Statistics Canada releases a
    month's Labour Force Survey early in the following month, so from the 15th
    the previous month is expected; before that, the month before it."""
    first_of_month = pd.Timestamp(today.year, today.month, 1)
    return first_of_month - pd.DateOffset(months=1 if today.day >= release_day else 2)


def _window(rows: pd.DataFrame, window_months: int) -> pd.DataFrame:
    """The checked forecasts for the most recent target months."""
    months = sorted(rows["target_month"].unique())[-window_months:]
    return rows[rows["target_month"].isin(months)]


def _verdict(window: pd.DataFrame, minimum_forecasts: int, minimum_inside_range: float):
    months = window["target_month"].nunique()
    model, baseline = window["absolute_error"].mean(), window["persistence_absolute_error"].mean()
    inside = window["inside_range"].mean()
    if len(window) < minimum_forecasts:
        return TOO_EARLY, (
            f"{len(window)} forecasts have been checked so far; a verdict needs {minimum_forecasts}. "
            f"So far the model is off by {model:.2f} points on average and no change by {baseline:.2f}."
        )
    if model >= baseline:
        return REVIEW, (
            f"Over the last {months} target months the model was off by {model:.2f} points on average, no better "
            f"than assuming no change ({baseline:.2f}). Retrain; if the new model is not promoted, stop publishing."
        )
    if inside < minimum_inside_range:
        return REVIEW, (
            f"Only {inside:.0%} of actual figures fell inside the published range over the last {months} target "
            "months. The range is built to hold about 80%. Retrain so the ranges are rebuilt from recent misses."
        )
    return OK, (
        f"Over the last {months} target months the model was off by {model:.2f} points on average against "
        f"{baseline:.2f} for no change ({1 - model / baseline:.0%} better), and {inside:.0%} of actual figures "
        "fell inside the published range."
    )


def check(
    forecasts: pd.DataFrame,
    actuals: pd.DataFrame,
    today,
    champion_version=None,
    window_months: int = WINDOW_MONTHS,
    minimum_forecasts: int = MINIMUM_FORECASTS,
    minimum_inside_range: float = MINIMUM_INSIDE_RANGE,
    release_day: int = RELEASE_DAY,
):
    """Check the published forecasts against what has since been published.

    Returns the accuracy rows (every forecast that can be checked, all model
    versions) and a one-row summary of the run as a dict.
    """
    known = actuals[actuals["unemployment_rate"].notna()].copy()
    known["ref_month"] = pd.to_datetime(known["ref_month"])
    latest = known["ref_month"].max()
    regions = int(known.loc[known["ref_month"] == latest, "geo_code"].nunique())
    expected = expected_data_month(today, release_day)

    rows = accuracy(forecasts, actuals)
    seen = published(forecasts)
    for column in ("origin_month", "target_month"):
        if not seen.empty:
            seen[column] = pd.to_datetime(seen[column])
    checked = accuracy(seen, actuals)
    waiting = seen[seen["target_month"] > latest] if not seen.empty else seen
    from_latest = seen[seen["origin_month"] == latest] if not seen.empty else seen
    window = _window(checked, window_months) if not checked.empty else checked

    summary = {
        "latest_data_month": latest,
        "expected_data_month": expected,
        "champion_version": None if champion_version is None else int(champion_version),
        "forecasts_awaiting_actuals": int(len(waiting)),
        "next_target_month": waiting["target_month"].min() if len(waiting) else None,
        "forecasts_checked": int(len(checked)),
        "window_first_target_month": window["target_month"].min() if len(window) else None,
        "window_last_target_month": window["target_month"].max() if len(window) else None,
        "window_forecasts": int(len(window)),
        "mae_model": float(window["absolute_error"].mean()) if len(window) else None,
        "mae_persistence": float(window["persistence_absolute_error"].mean()) if len(window) else None,
        "improvement_over_persistence": None,
        "bias": float(window["error"].mean()) if len(window) else None,
        "share_inside_range": float(window["inside_range"].mean()) if len(window) else None,
        "share_within_2_standard_errors": float(window["within_2_standard_errors"].mean()) if len(window) else None,
    }
    if len(window) and summary["mae_persistence"] > 0:
        summary["improvement_over_persistence"] = 1 - summary["mae_model"] / summary["mae_persistence"]

    stale_version = (
        champion_version is not None
        and len(from_latest) > 0
        and (from_latest["model_version"].astype(int) != int(champion_version)).any()
    )
    if len(from_latest) < regions:
        status, reason = NOT_SCORED, (
            f"The data runs to {latest:%B %Y}, but {len(from_latest)} of {regions} regions have a forecast made "
            "from that month. Run the scoring notebook."
        )
    elif stale_version:
        status, reason = NOT_SCORED, (
            f"Version {int(champion_version)} is now the champion, but the newest forecasts were made by an "
            "earlier version. Run the scoring notebook."
        )
    elif latest < expected:
        status, reason = STALE_DATA, (
            f"The newest month loaded is {latest:%B %Y}; {expected:%B %Y} should have been published by now. "
            "Load the new file and run the job."
        )
    elif not len(window):
        status, reason = WAITING, (
            f"No forecast has reached its target month yet. {len(waiting)} are waiting; the first, for "
            f"{summary['next_target_month']:%B %Y}, can be checked once that month is published."
        )
    else:
        status, reason = _verdict(window, minimum_forecasts, minimum_inside_range)
    summary["status"], summary["status_reason"] = status, reason
    return rows, summary


def replay(results: pd.DataFrame, method: str, window_months: int = WINDOW_MONTHS,
           minimum_inside_range: float = MINIMUM_INSIDE_RANGE, coverage: float = 0.8) -> pd.DataFrame:
    """What the two review rules would have said at every point in the backtest.

    One row per target month that has a full window behind it, with the model's
    and the baseline's average miss over the window, the share of actual figures
    inside the range, and whether each rule would have raised a review.

    The ranges here are built from the whole backtest, so the range rule is
    flattered a little: at the time, only earlier misses would have been known.
    """
    tail = (1 - coverage) / 2
    miss = results["actual_rate"] - results[f"forecast_{method}"]
    by_region = miss.groupby(results["geo_code"])
    inside = (miss >= by_region.transform(lambda s: s.quantile(tail))) & (
        miss <= by_region.transform(lambda s: s.quantile(1 - tail))
    )
    monthly = pd.DataFrame(
        {
            "target_month": results["target_month"],
            "mae_model": miss.abs(),
            "mae_persistence": (results["actual_rate"] - results["forecast_persistence"]).abs(),
            "share_inside_range": inside.astype(float),
        }
    ).groupby("target_month").mean()
    # every month has the same number of regions, so the mean of monthly means is the window mean
    out = monthly.rolling(window_months).mean().dropna().reset_index()
    out["no_better_than_no_change"] = out["mae_model"] >= out["mae_persistence"]
    out["ranges_too_narrow"] = out["share_inside_range"] < minimum_inside_range
    return out
