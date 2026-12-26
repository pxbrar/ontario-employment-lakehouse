"""Run the notebooks in ml/ outside Databricks.

The notebook files are executed cell by cell, unchanged, with stand-ins for the
things only Databricks has: `dbutils`, `display`, the Unity Catalog model
registry (a local MLflow store) and Delta's MERGE (a small upsert written here).
This catches a wrong column name, a type that will not convert or a misused
MLflow call before the notebook is run in the workspace. It does not prove the
Databricks behaviour itself.
"""
import os
import pathlib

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
