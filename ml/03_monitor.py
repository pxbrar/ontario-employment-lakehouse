# Databricks notebook source
# MAGIC %md
# MAGIC # Monitor: check the forecasts against what was later published
# MAGIC
# MAGIC Runs after the pipeline and the scoring notebook. It answers two questions:
# MAGIC
# MAGIC 1. **Is everything in place?** The newest month of data has a forecast from the current champion, and the data is
# MAGIC    not behind Statistics Canada's publication calendar.
# MAGIC 2. **Is the model still earning its place?** Every forecast whose target month has since been published is compared
# MAGIC    with the actual rate, with the no-change baseline and with the range published alongside it.
# MAGIC
# MAGIC It writes `ml.forecast_accuracy` (one row per forecast that can be checked, rebuilt each run) and adds one row to
# MAGIC `ml.monitoring_runs` with a status and the reason for it.
# MAGIC
# MAGIC | Status | Meaning |
# MAGIC |---|---|
# MAGIC | `ok` | Checked, and the model beat no change with ranges that held |
# MAGIC | `waiting` | No forecast has reached its target month yet |
# MAGIC | `too_early` | Some forecasts checked, too few to judge |
# MAGIC | `review` | No better than no change over the window, or the ranges were too narrow: retrain |
# MAGIC | `stale_data` | A month that should have been published is not loaded |
# MAGIC | `not_scored` | The newest data has no forecast from the current champion |

# COMMAND ----------

dbutils.widgets.text("catalog", "employment_lakehouse")
dbutils.widgets.text("window_months", "12")
dbutils.widgets.text("minimum_forecasts", "66")
dbutils.widgets.text("minimum_inside_range", "0.6")
dbutils.widgets.text("fail_when_action_needed", "false")
dbutils.widgets.text("as_of", "")  # YYYY-MM-DD: judge whether the data is late as of this date; blank means today

catalog = dbutils.widgets.get("catalog")
window_months = int(dbutils.widgets.get("window_months"))
minimum_forecasts = int(dbutils.widgets.get("minimum_forecasts"))
minimum_inside_range = float(dbutils.widgets.get("minimum_inside_range"))
fail_when_action_needed = dbutils.widgets.get("fail_when_action_needed") == "true"
as_of = dbutils.widgets.get("as_of").strip()

# COMMAND ----------

import os
import sys
from datetime import datetime, timezone

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

import mlflow
import pandas as pd

from forecasting import monitoring, tables, tracking

mlflow.set_registry_uri("databricks-uc")
MODEL_NAME = f"{catalog}.ml.unemployment_rate_change_3m"
forecast_table = f"{catalog}.ml.{tables.FORECAST}"
accuracy_table = f"{catalog}.ml.{tables.ACCURACY}"
runs_table = f"{catalog}.ml.{tables.RUNS}"

champion = tracking.version_for(MODEL_NAME, tracking.CHAMPION)
champion_version = None if champion is None else int(champion.version)
checked_at = datetime.now(timezone.utc).replace(tzinfo=None)
today = datetime.strptime(as_of, "%Y-%m-%d") if as_of else checked_at

# COMMAND ----------

# MAGIC %md
# MAGIC ## Check

# COMMAND ----------

actuals = (
    spark.read.table(f"{catalog}.gold.region_month")
    .where("geo_level = 'economic_region'")
    .select("geo_code", "ref_month", "unemployment_rate", "unemployment_rate_standard_error")
    .toPandas()
)
if spark.catalog.tableExists(forecast_table):
    forecasts = spark.read.table(forecast_table).toPandas()
else:
    forecasts = pd.DataFrame(columns=list(tables.COLUMNS[tables.FORECAST]))

accuracy_rows, summary = monitoring.check(
    forecasts,
    actuals,
    today=today,
    champion_version=champion_version,
    window_months=window_months,
    minimum_forecasts=minimum_forecasts,
    minimum_inside_range=minimum_inside_range,
)
summary["checked_at"] = checked_at
print(f"Status: {summary['status']}\n{summary['status_reason']}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Keep the result
# MAGIC The accuracy table is rebuilt from the forecasts and the published figures on every run, so a revised figure from
# MAGIC Statistics Canada is picked up. The run table is a history: one row is added per run.

# COMMAND ----------

accuracy_ddl, runs_ddl = tables.ddl(tables.ACCURACY), tables.ddl(tables.RUNS)
spark.sql(f"CREATE TABLE IF NOT EXISTS {accuracy_table} ({accuracy_ddl})")
checked = tables.rows_for(tables.ACCURACY, accuracy_rows)
if checked:
    spark.createDataFrame(checked, accuracy_ddl).write.mode("overwrite").saveAsTable(accuracy_table)
else:
    spark.sql(f"TRUNCATE TABLE {accuracy_table}")  # nothing can be checked yet; keep the table, with its columns

spark.createDataFrame(tables.rows_for(tables.RUNS, [summary]), runs_ddl).write.mode("append").saveAsTable(runs_table)

for name, full_name in [(tables.ACCURACY, accuracy_table), (tables.RUNS, runs_table)]:
    for statement in tables.comment_statements(name, full_name):
        spark.sql(statement)

# COMMAND ----------

display(spark.read.table(runs_table).orderBy("checked_at", ascending=False).limit(12))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Forecasts checked so far, by region
# MAGIC Empty until the first target month is published.

# COMMAND ----------

display(
    spark.sql(
        f"""
        SELECT geo_name,
               COUNT(*) AS forecasts,
               ROUND(AVG(absolute_error), 2) AS mae_model,
               ROUND(AVG(persistence_absolute_error), 2) AS mae_no_change,
               ROUND(AVG(error), 2) AS bias,
               ROUND(AVG(CAST(inside_range AS INT)), 2) AS share_inside_range
        FROM {accuracy_table}
        GROUP BY geo_name
        ORDER BY geo_name
        """
    )
)

# COMMAND ----------

# A scheduled job can be set to fail here, so its failure notification is the alert.
if fail_when_action_needed and summary["status"] in monitoring.ACTION_NEEDED:
    raise RuntimeError(f"Monitoring status is {summary['status']}: {summary['status_reason']}")
