"""MLflow tracking and registration, against a local MLflow store. Unity Catalog
itself is only exercised when the notebook runs on Databricks."""
import os

import numpy as np
import pytest

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")  # tests make no network calls
os.environ.setdefault("DO_NOT_TRACK", "true")

mlflow = pytest.importorskip("mlflow")

from forecasting import model as fm  # noqa: E402
from forecasting import tracking  # noqa: E402

MODEL_NAME = "employment_lakehouse.ml.unemployment_rate_change_3m"


@pytest.fixture(scope="module")
def frame(spark, pipeline):
    features = spark.read.table("gold.region_month_features").toPandas()
    actuals = spark.read.table("gold.region_month").where("geo_level = 'economic_region'").toPandas()
    return fm.training_frame(features, actuals)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mlflow")
    uri = f"sqlite:///{folder}/mlflow.db"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    # keep run artifacts in the temporary folder, not in the repository
    mlflow.create_experiment("forecast-test", artifact_location=(folder / "artifacts").as_uri())
    mlflow.set_experiment("forecast-test")
    return uri


def test_a_run_is_logged_registered_and_loaded_by_alias(frame, store):
    results = fm.backtest(frame, 2025, 2026, candidates=["ridge"])
    summary = fm.error_summary(results)
    model = fm.fit("ridge", frame)
    example = fm.labelled(frame)[fm.FEATURES].head(5)

    with mlflow.start_run() as run:
        tracking.log_backtest(results, summary, {"first_test_year": 2025, "last_test_year": 2026})
        version = tracking.log_and_register(model, example, MODEL_NAME)

    logged = mlflow.get_run(run.info.run_id)
    assert logged.data.params["first_test_year"] == "2025"
    assert logged.data.metrics["mae_persistence"] == pytest.approx(summary.set_index("method").loc["persistence", "mae"])
    assert "improvement_over_persistence_ridge" in logged.data.metrics
    artifacts = {a.path for a in mlflow.MlflowClient().list_artifacts(run.info.run_id, "backtest")}
    assert {"backtest/summary.csv", "backtest/mae_by_year.csv", "backtest/mae_by_region.csv", "backtest/mae_by_year.png"} <= artifacts

    assert tracking.version_for(MODEL_NAME) is None  # registered, not yet promoted
    tracking.set_alias(MODEL_NAME, tracking.CHAMPION, version, description="test")
    assert str(tracking.version_for(MODEL_NAME).version) == str(version)

    loaded = tracking.load(MODEL_NAME)
    rows = fm.to_score(frame)[fm.FEATURES]
    assert np.allclose(loaded.predict(rows), model.predict(rows))


def test_promoting_a_new_version_moves_the_alias(frame, store):
    model = fm.fit("ridge", frame)
    example = fm.labelled(frame)[fm.FEATURES].head(5)
    with mlflow.start_run():
        second = tracking.log_and_register(model, example, MODEL_NAME)
    tracking.set_alias(MODEL_NAME, tracking.CHAMPION, second)
    assert str(tracking.version_for(MODEL_NAME).version) == str(second)
    assert int(second) >= 2
