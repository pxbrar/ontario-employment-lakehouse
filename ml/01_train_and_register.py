# Databricks notebook source
# MAGIC %md
# MAGIC # Train, test and register the unemployment forecast
# MAGIC
# MAGIC Forecasts the unemployment rate three months ahead for each of Ontario's 11 economic regions.
# MAGIC
# MAGIC 1. Reads the feature table the pipeline maintains (`gold.region_month_features`).
# MAGIC 2. Backtests two models against two no-model baselines, a year at a time, each trained only on what was known then.
# MAGIC 3. Records the backtest in MLflow.
# MAGIC 4. Registers the best model in Unity Catalog and promotes it to **champion** only if it beats the no-change baseline by the required margin.
# MAGIC
# MAGIC Run on serverless compute. Run the pipeline first so the feature table is current.

# COMMAND ----------

dbutils.widgets.text("catalog", "employment_lakehouse")
dbutils.widgets.text("first_test_year", "2017")
dbutils.widgets.text("minimum_improvement", "0.05")

catalog = dbutils.widgets.get("catalog")
first_test_year = int(dbutils.widgets.get("first_test_year"))
minimum_improvement = float(dbutils.widgets.get("minimum_improvement"))

# COMMAND ----------

import os
import sys

# The forecasting package lives at the top of the repository, one level up.
repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

import mlflow

from forecasting import model as fm
from forecasting import tables, tracking

mlflow.autolog(disable=True)  # the backtest fits twenty models; only the summary belongs in MLflow
mlflow.set_registry_uri("databricks-uc")

MODEL_NAME = f"{catalog}.ml.unemployment_rate_change_3m"
spark.sql(
    f"CREATE SCHEMA IF NOT EXISTS {catalog}.ml "
    "COMMENT 'Registered models and the tables written by the training, scoring and monitoring notebooks.'"
)
user = spark.sql("SELECT current_user()").first()[0]
experiment = mlflow.set_experiment(f"/Users/{user}/employment_lakehouse_forecast")
print(f"Model: {MODEL_NAME}\nExperiment: {experiment.name}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Data
# MAGIC Features come from the feature table. The label is the rate published three months after each origin month.

# COMMAND ----------

features = spark.read.table(f"{catalog}.gold.region_month_features").toPandas()
actuals = (
    spark.read.table(f"{catalog}.gold.region_month")
    .where("geo_level = 'economic_region'")
    .select("geo_code", "ref_month", "unemployment_rate", "unemployment_rate_standard_error")
    .toPandas()
)
frame = fm.training_frame(features, actuals)
known = fm.labelled(frame)
last_test_year = int(known["ref_month"].dt.year.max())
print(
    f"{len(frame):,} feature rows, {len(known):,} with a published outcome, "
    f"{len(fm.to_score(frame))} waiting to be forecast.\n"
    f"Origin months {known['ref_month'].min():%B %Y} to {known['ref_month'].max():%B %Y}."
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Backtest
# MAGIC For each year from `first_test_year`, train on outcomes published before 1 January and forecast every origin month in that year.
# MAGIC A model has to beat **persistence** (the rate stays where it is) to be worth running.

# COMMAND ----------

results = fm.backtest(frame, first_test_year, last_test_year)
summary = fm.error_summary(results)
display(summary.round(3))

# COMMAND ----------

display(fm.error_by(results, "fold_year").round(3))

# COMMAND ----------

display(fm.error_by(results, "geo_name").round(3))

# COMMAND ----------

display(tracking.mae_by_year_figure(results))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Choose, record and register
# MAGIC The best candidate is always registered so the result is on record. It only becomes **champion**, the version the
# MAGIC scoring notebook uses, if it beats persistence by `minimum_improvement` both with and without the pandemic years.
# MAGIC Otherwise it is registered as **challenger** and the current champion stays in place.

# COMMAND ----------

champion = fm.choose_champion(summary, minimum_improvement=minimum_improvement)
best_candidate = str(summary[summary["method"].isin(fm.CANDIDATES)].iloc[0]["method"])
chosen = champion or best_candidate
chosen_row = summary.set_index("method").loc[chosen]

model = fm.fit(chosen, frame)  # the registered model is trained on everything known today
example = known[fm.FEATURES].tail(5)

with mlflow.start_run(run_name=f"{chosen}_backtest_{first_test_year}_{last_test_year}") as run:
    tracking.log_backtest(
        results,
        summary,
        {
            "chosen_model": chosen,
            "promoted": champion is not None,
            "first_test_year": first_test_year,
            "last_test_year": last_test_year,
            "minimum_improvement": minimum_improvement,
            "horizon_months": fm.HORIZON_MONTHS,
            "training_rows": len(known),
            "last_origin_month": f"{known['ref_month'].max():%Y-%m}",
            "features": ", ".join(fm.FEATURES),
        },
    )
    version = tracking.log_and_register(model, example, MODEL_NAME)

alias = tracking.CHAMPION if champion else tracking.CHALLENGER
description = (
    f"{chosen}: predicts the change in the regional unemployment rate over the next {fm.HORIZON_MONTHS} months, in "
    f"percentage points. Backtest {first_test_year} to {last_test_year}: mean absolute error {chosen_row['mae']:.3f} against "
    f"{summary.set_index('method').loc['persistence', 'mae']:.3f} for no change "
    f"({chosen_row['improvement_over_persistence']:.1%} better). Trained on outcomes to {known['target_month'].max():%B %Y}."
)
tracking.set_alias(MODEL_NAME, alias, version, description=description)
print(f"Registered {MODEL_NAME} version {version} as '{alias}'.\n{description}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Keep the backtest and the forecast ranges
# MAGIC The backtest goes to a table so it can be queried and charted. The range offsets are kept per model version;
# MAGIC the scoring notebook adds them to each forecast.

# COMMAND ----------

backtest_table = f"{catalog}.ml.{tables.BACKTEST}"
offsets_table = f"{catalog}.ml.{tables.OFFSETS}"

to_save = results.copy()
to_save["ref_month"] = to_save["ref_month"].dt.date
to_save["target_month"] = to_save["target_month"].dt.date
to_save["model_version"] = int(version)
to_save["run_id"] = run.info.run_id
spark.createDataFrame(to_save).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(backtest_table)

offsets = fm.interval_offsets(results, chosen, coverage=0.8)
offsets.insert(0, "model_version", int(version))
spark.createDataFrame(offsets).write.mode("append").saveAsTable(offsets_table)

for name, full_name in [(tables.BACKTEST, backtest_table), (tables.OFFSETS, offsets_table)]:
    for statement in tables.comment_statements(name, full_name):
        spark.sql(statement)

display(spark.read.table(offsets_table).where(f"model_version = {int(version)}").orderBy("geo_code"))
