"""Run the training and scoring notebooks outside Databricks.

The notebook files are executed cell by cell, unchanged, with stand-ins for the
things only Databricks has: `dbutils`, `display`, the Unity Catalog model
registry (a local MLflow store) and Delta's MERGE (a small upsert written here).
This catches a wrong column name, a type that will not convert or a misused
MLflow call before the notebook is run in the workspace. It does not prove the
Databricks behaviour itself.
"""
import os
import pathlib

import pytest

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("DO_NOT_TRACK", "true")
mlflow = pytest.importorskip("mlflow")

from forecasting import tables, tracking  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
CATALOG = "spark_catalog"  # the local Spark catalog stands in for employment_lakehouse
MODEL_NAME = f"{CATALOG}.ml.unemployment_rate_change_3m"


class Widgets:
    def __init__(self, values):
        self.values = values

    def text(self, name, default):
        self.values.setdefault(name, default)

    def get(self, name):
        return self.values[name]


class Dbutils:
    def __init__(self, values):
        self.widgets = Widgets(values)


class LocalSpark:
    """The real local session, except that MERGE is emulated as an upsert."""

    def __init__(self, spark):
        self._spark = spark

    def __getattr__(self, name):
        return getattr(self._spark, name)

    def sql(self, statement, *args, **kwargs):
        if not statement.strip().upper().startswith("MERGE INTO"):
            return self._spark.sql(statement, *args, **kwargs)
        target = statement.split()[2]
        keys = ["geo_code", "origin_month", "model_version"]
        existing = self._spark.read.table(target)
        new = self._spark.read.table("new_forecasts").selectExpr(
            *[f"CAST({f.name} AS {f.dataType.simpleString()}) AS {f.name}" for f in existing.schema.fields]
        )
        kept = existing.join(new.select(*keys), keys, "left_anti")
        rows = kept.unionByName(new).select(*existing.columns).collect()
        merged = self._spark.createDataFrame(rows, existing.schema)
        merged.write.mode("overwrite").insertInto(target)
        return None


def run_notebook(path, spark, widgets):
    source = (ROOT / path).read_text(encoding="utf-8")
    assert source.startswith("# Databricks notebook source")
    scope = {"spark": LocalSpark(spark), "dbutils": Dbutils(dict(widgets)), "display": lambda *_: None}
    here = os.getcwd()
    os.chdir(ROOT / "ml")  # a notebook runs from its own folder
    try:
        for cell in source.split("# COMMAND ----------"):
            code = "\n".join(line for line in cell.splitlines() if not line.startswith("# MAGIC"))
            exec(compile(code, str(path), "exec"), scope)
    finally:
        os.chdir(here)
    return scope


@pytest.fixture(scope="module")
def registry(spark, tmp_path_factory, monkeypatch_module):
    folder = tmp_path_factory.mktemp("mlflow_notebooks")
    uri = f"sqlite:///{folder}/mlflow.db"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    # the notebook's experiment, created ahead of time so its artifacts land in
    # the temporary folder and not in the repository
    user = spark.sql("SELECT current_user()").first()[0]
    mlflow.create_experiment(
        f"/Users/{user}/employment_lakehouse_forecast", artifact_location=(folder / "artifacts").as_uri()
    )
    # the notebooks point MLflow at Unity Catalog; locally that call must do nothing
    monkeypatch_module.setattr(mlflow, "set_registry_uri", lambda *_a, **_k: None)
    return uri


@pytest.fixture(scope="module")
def monkeypatch_module():
    from _pytest.monkeypatch import MonkeyPatch

    patch = MonkeyPatch()
    yield patch
    patch.undo()


@pytest.fixture(scope="module")
def trained(spark, pipeline, registry):
    for table in (tables.BACKTEST, tables.OFFSETS, tables.FORECAST):
        spark.sql(f"DROP TABLE IF EXISTS {CATALOG}.ml.{table}")
    return run_notebook("ml/01_train_and_register.py", spark, {"catalog": CATALOG, "first_test_year": "2017"})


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
