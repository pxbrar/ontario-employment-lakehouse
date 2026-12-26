"""Run the pipeline's own source files outside Databricks.

Lakeflow reads the files in employment_lakehouse_pipeline/transformations, collects the functions
decorated with @dp.table and @dp.materialized_view, and runs them. This module
does the same thing locally with three stand-ins:

  * a recording version of `pyspark.pipelines`, so the decorators work
  * a batch CSV read in place of Auto Loader
  * a local Spark database in place of Unity Catalog

The transformation files and the utilities they import run unchanged, so a typo
in a table name, a column that does not exist, or a rule that does not parse
fails here before it fails in the workspace. What this cannot check is
Databricks' own behaviour: Auto Loader's file tracking, rescue mode, and how the
platform applies expectations.
"""
import pathlib
import runpy
import sys
import types
from dataclasses import dataclass, field

import pyspark
from pyspark.errors import AnalysisException
from pyspark.sql import functions as F

ROOT = pathlib.Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "employment_lakehouse_pipeline"
SCHEMAS = ["bronze", "silver", "gold"]


@dataclass
class Dataset:
    name: str
    kind: str
    fn: object
    comment: str
    expectations: list = field(default_factory=list)  # (policy, rule name, condition)
    schema: str = ""  # declared schema (SQL), if the table has one


class ExpectationFailed(Exception):
    pass


class SchemaMismatch(Exception):
    pass


def _recording_module(registry: list):
    dp = types.ModuleType("pyspark.pipelines")

    def dataset(kind):
        def factory(name=None, comment=None, schema=None, **_ignored):
            def wrap(fn):
                registry.append(
                    Dataset(name or fn.__name__, kind, fn, comment or "", list(getattr(fn, "_rules", [])), schema or "")
                )
                return fn

            return wrap

        return factory

    def expect(policy):
        def factory(rules: dict):
            def wrap(fn):
                fn._rules = getattr(fn, "_rules", []) + [(policy, n, c) for n, c in rules.items()]
                return fn

            return wrap

        return factory

    dp.table = dataset("streaming_table")
    dp.materialized_view = dataset("materialized_view")
    dp.expect_all = expect("warn")
    dp.expect_all_or_drop = expect("drop")
    dp.expect_all_or_fail = expect("fail")
    return dp


def _read_local(spark, path: str):
    """Batch stand-in for Auto Loader: same text columns, same file metadata."""
    return spark.read.option("header", "true").csv(path).withColumn("_rescued_data", F.lit(None).cast("string"))


def run(spark, landing_root: str) -> dict:
    """Execute every dataset and return, per table, its row count and what each
    rule found: {'silver.es_site': {'rows': 258, 'rules': {'has_financials': {...}}}}"""
    if str(PIPELINE) not in sys.path:
        sys.path.insert(0, str(PIPELINE))
    from utilities import ingest

    registry: list = []
    fake = _recording_module(registry)
    saved = (sys.modules.get("pyspark.pipelines"), getattr(pyspark, "pipelines", None), ingest.read_landing)
    sys.modules["pyspark.pipelines"] = fake
    pyspark.pipelines = fake
    ingest.read_landing = _read_local
    spark.conf.set("landing_root", landing_root)
    try:
        for schema in SCHEMAS:
            spark.sql(f"CREATE DATABASE IF NOT EXISTS {schema}")
        for source in sorted((PIPELINE / "transformations").glob("*.py")):
            runpy.run_path(str(source), init_globals={"spark": spark})

        results, pending = {}, list(registry)
        while pending:
            waiting = []
            for ds in pending:
                try:
                    results[ds.name] = _materialise(spark, ds)
                except AnalysisException as err:
                    if "TABLE_OR_VIEW_NOT_FOUND" not in str(err):
                        raise
                    waiting.append(ds)  # depends on a table that has not been built yet
            if len(waiting) == len(pending):
                raise RuntimeError(f"cannot resolve: {[d.name for d in waiting]}")
            pending = waiting
        return results
    finally:
        ingest.read_landing = saved[2]
        if saved[0] is not None:
            sys.modules["pyspark.pipelines"] = saved[0]
        else:
            sys.modules.pop("pyspark.pipelines", None)
        if saved[1] is not None:
            pyspark.pipelines = saved[1]
        elif hasattr(pyspark, "pipelines"):
            del pyspark.pipelines


def _check_declared_schema(spark, ds: Dataset, df) -> None:
    """Lakeflow rejects an update when the query does not match the declared
    schema, so the same mismatch has to fail here."""
    columns, _, constraint = ds.schema.partition(", CONSTRAINT ")
    declared = spark.createDataFrame([], columns).schema
    want = [(f.name, f.dataType.simpleString()) for f in declared.fields]
    got = [(f.name, f.dataType.simpleString()) for f in df.schema.fields]
    if want != got:
        raise SchemaMismatch(f"{ds.name}: declared {want} but the query returns {got}")
    if not all(f.metadata.get("comment") for f in declared.fields):
        raise SchemaMismatch(f"{ds.name}: a declared column has no comment")
    if constraint:
        # A primary key means every key column is filled in and the key is unique.
        inside = constraint[constraint.index("(") + 1 : constraint.rindex(")")]
        key = [part.split()[0] for part in inside.split(",")]
        not_null = {f.name for f in declared.fields if not f.nullable}
        if set(key) - not_null:
            raise SchemaMismatch(f"{ds.name}: key columns {key} must be declared NOT NULL")
        total = df.count()
        filled = df.dropna(subset=key).count()
        unique = df.select(*key).distinct().count()
        if not total == filled == unique:
            raise SchemaMismatch(f"{ds.name}: primary key {key} is not unique and complete ({total}, {filled}, {unique})")


def _materialise(spark, ds: Dataset) -> dict:
    df = ds.fn()
    if ds.schema:
        _check_declared_schema(spark, ds, df)
    rules = {}
    if ds.expectations:
        checks = []
        for _policy, name, condition in ds.expectations:
            ok = F.expr(condition)
            checks.append(F.sum(F.when(ok, 0).otherwise(1)).alias(f"{name}__bad"))
            checks.append(F.sum(F.when(ok.isNull(), 1).otherwise(0)).alias(f"{name}__null"))
        found = df.agg(F.count(F.lit(1)).alias("n"), *checks).first()
        for policy, name, condition in ds.expectations:
            rules[name] = {
                "policy": policy,
                "condition": condition,
                "violations": int(found[f"{name}__bad"] or 0),
                "nulls": int(found[f"{name}__null"] or 0),
            }
            if policy == "fail" and rules[name]["violations"]:
                raise ExpectationFailed(f"{ds.name}: {name} failed on {rules[name]['violations']} rows")
            if policy == "drop":
                df = df.where(F.expr(condition))
    df.write.mode("overwrite").saveAsTable(ds.name)
    return {
        "kind": ds.kind,
        "comment": ds.comment,
        "schema": ds.schema,
        "rows": spark.read.table(ds.name).count(),
        "rules": rules,
    }
