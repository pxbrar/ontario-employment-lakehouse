"""The training, scoring and monitoring notebooks, run locally by tests/local_notebooks.py."""
import os

import pytest

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("DO_NOT_TRACK", "true")
mlflow = pytest.importorskip("mlflow")

from forecasting import monitoring, tables, tracking  # noqa: E402
from local_notebooks import CATALOG, MODEL_NAME, run_notebook  # noqa: E402


def test_training_notebook_registers_a_champion(spark, trained):
    assert trained["chosen"] == "ridge" and trained["alias"] == tracking.CHAMPION
    version = tracking.version_for(MODEL_NAME)
    assert version is not None and str(version.version) == str(trained["version"])
    assert "better" in version.description

    run = mlflow.get_run(trained["run"].info.run_id)
    assert run.data.params["chosen_model"] == "ridge" and run.data.params["promoted"] == "True"
    assert run.data.metrics["mae_ridge"] < run.data.metrics["mae_persistence"]

    backtest = spark.read.table(f"{CATALOG}.ml.{tables.BACKTEST}")
    assert backtest.count() == 9 * 132 + 88
    assert set(tables.COLUMNS[tables.BACKTEST]) == set(backtest.columns)
    assert dict(backtest.dtypes)["ref_month"] == "date" and dict(backtest.dtypes)["model_version"] in ("bigint", "int")
    offsets = spark.read.table(f"{CATALOG}.ml.{tables.OFFSETS}")
    assert offsets.count() == 11 and set(tables.COLUMNS[tables.OFFSETS]) == set(offsets.columns)


def test_a_weak_model_is_registered_but_not_promoted(spark, pipeline, registry, trained):
    before = str(tracking.version_for(MODEL_NAME).version)
    scope = run_notebook(
        "ml/01_train_and_register.py", spark, {"catalog": CATALOG, "first_test_year": "2024", "minimum_improvement": "0.5"}
    )
    assert scope["champion"] is None and scope["alias"] == tracking.CHALLENGER
    assert str(tracking.version_for(MODEL_NAME).version) == before  # the champion did not move
    assert str(tracking.version_for(MODEL_NAME, tracking.CHALLENGER).version) == str(scope["version"])


def test_scoring_notebook_writes_forecasts_once(spark, trained):
    forecast_table = f"{CATALOG}.ml.{tables.FORECAST}"
    first = run_notebook("ml/02_score.py", spark, {"catalog": CATALOG})
    df = spark.read.table(forecast_table)
    assert df.count() == 33 and list(df.columns) == list(tables.COLUMNS[tables.FORECAST])
    assert df.where("forecast_low >= forecast_rate OR forecast_high <= forecast_rate").count() == 0
    assert {str(r.target_month) for r in df.select("target_month").distinct().collect()} == {
        "2026-12-01", "2027-01-01", "2027-02-01",
    }
    assert first["model_version"] == int(trained["version"])  # scored with the champion, not the challenger

    run_notebook("ml/02_score.py", spark, {"catalog": CATALOG})  # running again must not duplicate
    assert spark.read.table(forecast_table).count() == 33


def test_scoring_refuses_to_run_without_a_champion(spark, trained):
    client = mlflow.MlflowClient()
    version = tracking.version_for(MODEL_NAME).version
    client.delete_registered_model_alias(MODEL_NAME, tracking.CHAMPION)
    try:
        with pytest.raises(RuntimeError, match="No champion version"):
            run_notebook("ml/02_score.py", spark, {"catalog": CATALOG})
    finally:
        client.set_registered_model_alias(MODEL_NAME, tracking.CHAMPION, version)


# ---------------------------------------------------------------- monitoring

def monitor(spark, **widgets):
    return run_notebook("ml/03_monitor.py", spark, {"catalog": CATALOG, **widgets})


def test_monitoring_notebook_waits_until_a_forecast_matures(spark, trained):
    run_notebook("ml/02_score.py", spark, {"catalog": CATALOG})
    scope = monitor(spark, as_of="2026-12-26")
    summary = scope["summary"]
    assert summary["status"] == monitoring.WAITING and summary["forecasts_awaiting_actuals"] == 33
    assert summary["champion_version"] == int(tracking.version_for(MODEL_NAME).version)

    accuracy = spark.read.table(f"{CATALOG}.ml.{tables.ACCURACY}")
    assert accuracy.count() == 0  # nothing to check yet, but the table is there with its columns
    assert accuracy.columns == list(tables.TYPES[tables.ACCURACY])
    assert dict(accuracy.dtypes)["inside_range"] == "boolean" and dict(accuracy.dtypes)["origin_month"] == "date"

    runs = spark.read.table(f"{CATALOG}.ml.{tables.RUNS}")
    assert runs.columns == list(tables.TYPES[tables.RUNS])
    (row,) = runs.collect()
    assert row.status == "waiting" and str(row.latest_data_month) == "2026-11-01" and str(row.next_target_month) == "2026-12-01"
    assert row.mae_model is None and row.forecasts_checked == 0


def test_monitoring_notebook_reports_late_data_and_can_fail_the_job(spark, trained):
    scope = monitor(spark, as_of="2027-01-20")
    assert scope["summary"]["status"] == monitoring.STALE_DATA
    assert spark.read.table(f"{CATALOG}.ml.{tables.RUNS}").count() == 2  # a history: one row per run

    with pytest.raises(RuntimeError, match="stale_data"):
        monitor(spark, as_of="2027-01-20", fail_when_action_needed="true")
    monitor(spark, as_of="2026-12-26", fail_when_action_needed="true")  # nothing to act on: no failure


def test_monitoring_notebook_checks_forecasts_that_have_matured(spark, trained):
    """Put a year of earlier forecasts in the forecast table, as if the job had been
    running since September 2025, and check them against the published figures.
    The forecasts are the backtest's, so each was made without seeing its outcome."""
    version = int(tracking.version_for(MODEL_NAME).version)
    forecast_table = f"{CATALOG}.ml.{tables.FORECAST}"
    spark.sql(
        f"""
        INSERT INTO {forecast_table}
        SELECT b.geo_code, b.geo_name, b.ref_month, b.target_month, b.unemployment_rate,
               ROUND(b.forecast_ridge - b.unemployment_rate, 2), ROUND(b.forecast_ridge, 2),
               ROUND(b.forecast_ridge + o.lower_offset, 2), ROUND(b.forecast_ridge + o.upper_offset, 2),
               b.unemployment_rate, CAST({version} AS INT), TIMESTAMP '2025-10-15 12:00:00'
        FROM {CATALOG}.ml.{tables.BACKTEST} b
        JOIN {CATALOG}.ml.{tables.OFFSETS} o ON o.geo_code = b.geo_code AND o.model_version = {version}
        WHERE b.ref_month >= DATE '2025-06-01'
        """
    )
    try:
        summary = monitor(spark, as_of="2026-12-26")["summary"]
        assert summary["status"] == monitoring.OK
        assert summary["forecasts_checked"] == 15 * 11  # origins June 2025 to August 2026
        assert summary["window_forecasts"] == 132 and str(summary["window_first_target_month"].date()) == "2025-12-01"
        assert summary["mae_model"] == pytest.approx(0.667, abs=0.01)
        assert summary["mae_persistence"] == pytest.approx(0.759, abs=0.01)
        assert 0.7 < summary["share_inside_range"] < 0.95

        accuracy = spark.read.table(f"{CATALOG}.ml.{tables.ACCURACY}")
        assert accuracy.count() == 15 * 11
        assert accuracy.where("ROUND(error - (forecast_rate - actual_rate), 2) <> 0").count() == 0
        latest = spark.read.table(f"{CATALOG}.ml.{tables.RUNS}").orderBy("checked_at", ascending=False).first()
        assert latest.status == "ok" and latest.window_forecasts == 132 and "better" in latest.status_reason
    finally:
        # leave the forecast table as scoring wrote it
        kept = spark.read.table(forecast_table).where("target_month > DATE '2026-11-01'").collect()
        spark.createDataFrame(kept, spark.read.table(forecast_table).schema).write.mode("overwrite").insertInto(forecast_table)
