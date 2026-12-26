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
    """The whole bronze-to-silver pipeline, run once for the test session."""
    import local_pipeline

    return local_pipeline.run(spark, landing_root)
