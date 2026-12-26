# Databricks notebook source
# MAGIC %md
# MAGIC # Score: forecast the months that have not been published yet
# MAGIC
# MAGIC Loads the **champion** model by alias, forecasts every feature row whose target month is still in the future,
# MAGIC and writes the forecasts to `ml.unemployment_forecast`.
# MAGIC
# MAGIC Safe to run again: a forecast for the same region, origin month and model version is updated, not duplicated.
# MAGIC Forecasts are kept after the actual figure arrives, which is what makes monitoring possible.

# COMMAND ----------

dbutils.widgets.text("catalog", "employment_lakehouse")
catalog = dbutils.widgets.get("catalog")

# COMMAND ----------

import os
import sys
from datetime import datetime, timezone

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

import mlflow

from forecasting import model as fm
from forecasting import tables, tracking

mlflow.set_registry_uri("databricks-uc")
MODEL_NAME = f"{catalog}.ml.unemployment_rate_change_3m"

champion = tracking.version_for(MODEL_NAME, tracking.CHAMPION)
if champion is None:
    raise RuntimeError(
        f"No champion version of {MODEL_NAME}. Run ml/01_train_and_register first; "
        "if it registered a challenger only, the model did not beat the baseline and nothing should be scored."
    )
model_version = int(champion.version)
model = tracking.load(MODEL_NAME, tracking.CHAMPION)
print(f"Scoring with {MODEL_NAME} version {model_version} (champion).")

# COMMAND ----------

features = spark.read.table(f"{catalog}.gold.region_month_features").toPandas()
actuals = (
    spark.read.table(f"{catalog}.gold.region_month")
    .where("geo_level = 'economic_region'")
    .select("geo_code", "ref_month", "unemployment_rate", "unemployment_rate_standard_error")
    .toPandas()
)
frame = fm.training_frame(features, actuals)
rows = fm.to_score(frame)

offsets = (
    spark.read.table(f"{catalog}.ml.{tables.OFFSETS}")
    .where(f"model_version = {model_version}")
    .select("geo_code", "lower_offset", "upper_offset")
    .toPandas()
)
if len(offsets) != rows["geo_code"].nunique():
    raise RuntimeError(f"Expected range offsets for {rows['geo_code'].nunique()} regions, found {len(offsets)}.")

forecasts = fm.forecast(model, rows, offsets)
forecasts["origin_month"] = forecasts["origin_month"].dt.date
forecasts["target_month"] = forecasts["target_month"].dt.date
forecasts["model_version"] = model_version
forecasts["scored_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
print(f"{len(forecasts)} forecasts for target months {min(forecasts['target_month']):%B %Y} to {max(forecasts['target_month']):%B %Y}.")

# COMMAND ----------

forecast_table = f"{catalog}.ml.{tables.FORECAST}"
spark.sql(
    f"""
    CREATE TABLE IF NOT EXISTS {forecast_table} (
      geo_code STRING, geo_name STRING, origin_month DATE, target_month DATE,
      rate_at_origin DOUBLE, forecast_change DOUBLE, forecast_rate DOUBLE,
      forecast_low DOUBLE, forecast_high DOUBLE, forecast_persistence DOUBLE,
      model_version INT, scored_at TIMESTAMP
    )
    """
)
for statement in tables.comment_statements(tables.FORECAST, forecast_table):
    spark.sql(statement)

columns = list(tables.COLUMNS[tables.FORECAST])
spark.createDataFrame(forecasts[columns]).createOrReplaceTempView("new_forecasts")
spark.sql(
    f"""
    MERGE INTO {forecast_table} AS t
    USING (
      SELECT geo_code, geo_name, origin_month, target_month, rate_at_origin, forecast_change, forecast_rate,
             forecast_low, forecast_high, forecast_persistence, CAST(model_version AS INT) AS model_version, scored_at
      FROM new_forecasts
    ) AS s
    ON t.geo_code = s.geo_code AND t.origin_month = s.origin_month AND t.model_version = s.model_version
    WHEN MATCHED THEN UPDATE SET *
    WHEN NOT MATCHED THEN INSERT *
    """
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## The forecasts just written

# COMMAND ----------

display(
    spark.read.table(forecast_table)
    .where(f"model_version = {model_version}")
    .orderBy("target_month", "geo_code")
)
