"""The tables the notebooks write, outside the pipeline: what each one is and
what every column means. The notebooks apply these as table and column comments,
so the model outputs are documented in Unity Catalog the same way the pipeline
tables are."""

BACKTEST = "forecast_backtest"
OFFSETS = "forecast_interval_offsets"
FORECAST = "unemployment_forecast"
ACCURACY = "forecast_accuracy"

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
}


def comment_statements(table: str, full_name: str) -> list:
    """SQL that documents a table and its columns in Unity Catalog."""
    statements = [f"COMMENT ON TABLE {full_name} IS '{TABLES[table]}'"]
    for column, text in COLUMNS[table].items():
        statements.append(f"ALTER TABLE {full_name} ALTER COLUMN {column} COMMENT '{text}'")
    return statements
