import os
import pathlib
import sys

import pytest
from pyspark.sql import SparkSession

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "employment_lakehouse_pipeline"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))  # the forecasting package

# The repository carries the published ES files and a cut-down labour force
# extract. Point LANDING_ROOT at a folder holding the full files to test on those.
LANDING_ROOT = os.environ.get("LANDING_ROOT", str(ROOT / "data" / "sample"))


@pytest.fixture(scope="session")
def spark(tmp_path_factory):
    warehouse = tmp_path_factory.mktemp("warehouse")
    session = (
        SparkSession.builder.master("local[2]")
        .appName("lakehouse-tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.warehouse.dir", str(warehouse))
        # Match Databricks serverless: ANSI SQL on, session time zone UTC.
        .config("spark.sql.ansi.enabled", "true")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    session.sparkContext.setLogLevel("ERROR")
    yield session
    session.stop()


@pytest.fixture(scope="session")
def landing_root():
    return LANDING_ROOT


@pytest.fixture(scope="session")
def pipeline(spark, landing_root):
    """The whole pipeline, bronze to gold, run once for the test session."""
    import local_pipeline

    return local_pipeline.run(spark, landing_root)


# The forecasting tests and the monitoring tests share one backtest: it fits
# twenty models, so it is run once for the session.

@pytest.fixture(scope="session")
def feature_rows(spark, pipeline):
    return spark.read.table("gold.region_month_features").toPandas()


@pytest.fixture(scope="session")
def actuals(spark, pipeline):
    return spark.read.table("gold.region_month").where("geo_level = 'economic_region'").toPandas()


@pytest.fixture(scope="session")
def frame(feature_rows, actuals):
    from forecasting import model as fm

    return fm.training_frame(feature_rows, actuals)


@pytest.fixture(scope="session")
def results(frame):
    from forecasting import model as fm

    return fm.backtest(frame, 2017, 2026)


# The notebook tests and the dashboard tests both need a trained model and the
# tables the notebooks write.

@pytest.fixture(scope="module")
def registry(spark, tmp_path_factory, monkeypatch_module):
    """A local MLflow store standing in for the Unity Catalog model registry."""
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")  # tests make no network calls
    os.environ.setdefault("DO_NOT_TRACK", "true")
    mlflow = pytest.importorskip("mlflow")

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
    """The training notebook, run once for each test file that needs a model."""
    import local_notebooks
    from forecasting import tables

    catalog = local_notebooks.CATALOG
    for table in (tables.BACKTEST, tables.OFFSETS, tables.FORECAST, tables.ACCURACY, tables.RUNS):
        spark.sql(f"DROP TABLE IF EXISTS {catalog}.ml.{table}")
    return local_notebooks.run_notebook(
        "ml/01_train_and_register.py", spark, {"catalog": catalog, "first_test_year": "2017"}
    )
