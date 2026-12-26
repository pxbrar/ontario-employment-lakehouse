"""The tables the notebooks write, outside the pipeline: what each one is and
what every column means. The notebooks apply these as table and column comments,
so the model outputs are documented in Unity Catalog the same way the pipeline
tables are."""
import pandas as pd

BACKTEST = "forecast_backtest"
OFFSETS = "forecast_interval_offsets"
FORECAST = "unemployment_forecast"
ACCURACY = "forecast_accuracy"
RUNS = "monitoring_runs"

TABLES = {
    BACKTEST: (
        "Backtest behind the registered model: one row per region and origin month, with the rate that was "
        "later published and what each method would have forecast at the time. Replaced by each training run."
    ),
    OFFSETS: (
        "How far actual rates landed from the forecast in the backtest, per region and model version. Added to "
        "a forecast to give a range that held the actual value about 80 percent of the time."
    ),
    FORECAST: (
        "Published forecasts of the unemployment rate three months ahead, one row per region, origin month and "
        "model version. Rows are kept after the actual figure arrives so accuracy can be measured."
    ),
    ACCURACY: (
        "Every published forecast whose target month has since been published, with the actual rate, how far off "
        "the forecast was and how the no-change baseline would have done. Rebuilt by each monitoring run."
    ),
    RUNS: (
        "One row per monitoring run: whether the data and forecasts are up to date, how the model has done "
        "against the no-change baseline over the most recent target months, and a status with the reason for it."
    ),
}

COLUMNS = {
    BACKTEST: {
        "fold_year": "Year the forecast was made. The model for a year was trained only on outcomes published before it.",
        "geo_code": "Four-digit economic region code.",
        "geo_name": "Economic region name.",
        "ref_month": "Origin month: the latest month known when the forecast was made.",
        "target_month": "The month forecast: three months after the origin.",
        "unemployment_rate": "Rate at the origin month, percent.",
        "actual_rate": "Rate later published for the target month, percent.",
        "actual_standard_error": "Standard error of the published rate for the target month.",
        "training_rows": "Number of rows the model for this year was trained on.",
        "forecast_persistence": "Baseline: the rate stays where it is.",
        "forecast_same_change_as_last_year": "Baseline: the rate moves as it did over the same months a year earlier.",
        "forecast_ridge": "Forecast from the ridge regression candidate.",
        "forecast_gradient_boosting": "Forecast from the gradient boosting candidate.",
        "model_version": "Version of the registered model this backtest was run for.",
        "run_id": "MLflow run that produced this backtest.",
    },
    OFFSETS: {
        "model_version": "Version of the registered model.",
        "geo_code": "Four-digit economic region code.",
        "lower_offset": "10th percentile of actual minus forecast in the backtest, percentage points.",
        "upper_offset": "90th percentile of actual minus forecast in the backtest, percentage points.",
    },
    FORECAST: {
        "geo_code": "Four-digit economic region code.",
        "geo_name": "Economic region name.",
        "origin_month": "The latest month known when the forecast was made.",
        "target_month": "The month forecast: three months after the origin.",
        "rate_at_origin": "Published rate at the origin month, percent.",
        "forecast_change": "Forecast change over the three months, percentage points.",
        "forecast_rate": "Forecast rate for the target month, percent.",
        "forecast_low": "Lower end of the range that held the actual value about 80 percent of the time in the backtest.",
        "forecast_high": "Upper end of that range.",
        "forecast_persistence": "What the no-change baseline forecasts, for comparison.",
        "model_version": "Version of the registered model that made the forecast.",
        "scored_at": "When the forecast was written.",
    },
    ACCURACY: {
        "geo_code": "Four-digit economic region code.",
        "geo_name": "Economic region name.",
        "origin_month": "The latest month known when the forecast was made.",
        "target_month": "The month forecast: three months after the origin.",
        "model_version": "Version of the registered model that made the forecast.",
        "scored_at": "When the forecast was written.",
        "forecast_rate": "Forecast rate for the target month, percent.",
        "forecast_low": "Lower end of the published range.",
        "forecast_high": "Upper end of the published range.",
        "forecast_persistence": "What the no-change baseline forecast: the rate at the origin month.",
        "actual_rate": "Rate later published for the target month, percent.",
        "actual_standard_error": "Standard error of the published rate for the target month.",
        "error": "Forecast minus actual, percentage points. Positive means the forecast was too high.",
        "absolute_error": "Size of the error, percentage points.",
        "persistence_error": "No-change baseline minus actual, percentage points.",
        "persistence_absolute_error": "Size of the baseline error, percentage points.",
        "inside_range": "True when the actual rate fell inside the published range.",
        "within_2_standard_errors": "True when the error is no larger than twice the standard error of the actual rate.",
        "beat_persistence": "True when the forecast was closer to the actual rate than the no-change baseline.",
    },
    RUNS: {
        "checked_at": "When the monitoring run happened (UTC).",
        "status": "ok, waiting, too_early, review, stale_data or not_scored.",
        "status_reason": "One sentence saying why the run has that status and what to do.",
        "latest_data_month": "Newest month of labour force figures loaded.",
        "expected_data_month": "Newest month that should have been published by the day of the run.",
        "champion_version": "Model version holding the champion alias at the time of the run.",
        "forecasts_awaiting_actuals": "Published forecasts whose target month has not been published yet.",
        "next_target_month": "Earliest target month still waiting for its actual figure.",
        "forecasts_checked": "Published forecasts that have been compared with an actual figure, all time.",
        "window_first_target_month": "First target month in the window the verdict is based on.",
        "window_last_target_month": "Last target month in that window.",
        "window_forecasts": "Number of checked forecasts in the window.",
        "mae_model": "Mean absolute error of the model over the window, percentage points.",
        "mae_persistence": "Mean absolute error of the no-change baseline over the window, percentage points.",
        "improvement_over_persistence": "1 minus mae_model over mae_persistence. Above zero means the model is better.",
        "bias": "Mean of forecast minus actual over the window. Positive means forecasts ran high.",
        "share_inside_range": "Share of actual rates inside the published range over the window. Built to be about 0.8.",
        "share_within_2_standard_errors": "Share of forecasts within twice the standard error of the actual rate.",
    },
}

# Column types for the tables the monitoring notebook writes. They are stated here
# so that a run with nothing to check still writes a table with the right columns.
TYPES = {
    ACCURACY: {
        "geo_code": "STRING", "geo_name": "STRING", "origin_month": "DATE", "target_month": "DATE",
        "model_version": "INT", "scored_at": "TIMESTAMP",
        "forecast_rate": "DOUBLE", "forecast_low": "DOUBLE", "forecast_high": "DOUBLE", "forecast_persistence": "DOUBLE",
        "actual_rate": "DOUBLE", "actual_standard_error": "DOUBLE",
        "error": "DOUBLE", "absolute_error": "DOUBLE", "persistence_error": "DOUBLE", "persistence_absolute_error": "DOUBLE",
        "inside_range": "BOOLEAN", "within_2_standard_errors": "BOOLEAN", "beat_persistence": "BOOLEAN",
    },
    RUNS: {
        "checked_at": "TIMESTAMP", "status": "STRING", "status_reason": "STRING",
        "latest_data_month": "DATE", "expected_data_month": "DATE", "champion_version": "INT",
        "forecasts_awaiting_actuals": "INT", "next_target_month": "DATE", "forecasts_checked": "INT",
        "window_first_target_month": "DATE", "window_last_target_month": "DATE", "window_forecasts": "INT",
        "mae_model": "DOUBLE", "mae_persistence": "DOUBLE", "improvement_over_persistence": "DOUBLE", "bias": "DOUBLE",
        "share_inside_range": "DOUBLE", "share_within_2_standard_errors": "DOUBLE",
    },
}


def comment_statements(table: str, full_name: str) -> list:
    """SQL that documents a table and its columns in Unity Catalog."""
    statements = [f"COMMENT ON TABLE {full_name} IS '{TABLES[table]}'"]
    for column, text in COLUMNS[table].items():
        statements.append(f"ALTER TABLE {full_name} ALTER COLUMN {column} COMMENT '{text}'")
    return statements


def ddl(table: str) -> str:
    """The table's columns as a Spark schema string: 'geo_code STRING, origin_month DATE, ...'."""
    return ", ".join(f"{column} {kind}" for column, kind in TYPES[table].items())


_CONVERT = {
    "STRING": str,
    "INT": int,
    "DOUBLE": float,
    "BOOLEAN": bool,
    "DATE": lambda value: pd.Timestamp(value).date(),
    "TIMESTAMP": lambda value: pd.Timestamp(value).to_pydatetime(),
}


def rows_for(table: str, data) -> list:
    """Rows as plain Python tuples in the table's column order, ready for
    spark.createDataFrame with ddl(table). Takes a pandas frame or a list of
    dicts. numpy and pandas values are converted and missing values become None,
    so Spark does not have to guess a type."""
    rows = []
    for record in data.to_dict("records") if hasattr(data, "to_dict") else data:
        row = []
        for column, kind in TYPES[table].items():
            value = record[column]
            missing = value is None or (not isinstance(value, (str, bool)) and pd.isna(value))
            row.append(None if missing else _CONVERT[kind](value))
        rows.append(tuple(row))
    return rows
