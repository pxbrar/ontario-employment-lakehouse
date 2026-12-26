# Databricks notebook source
# MAGIC %md
# MAGIC # Setup: schemas, landing volume and folders
# MAGIC
# MAGIC Run once, top to bottom, on serverless compute. It is safe to run again.
# MAGIC
# MAGIC Before running: create the catalog in Catalog Explorer (**Catalog > Create catalog**, default storage).
# MAGIC If you use a different catalog name, change the `catalog` box at the top of this notebook.

# COMMAND ----------

dbutils.widgets.text("catalog", "employment_lakehouse")
catalog = dbutils.widgets.get("catalog")
print(f"Using catalog: {catalog}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Schemas
# MAGIC One schema per layer, so access can be granted by layer later.

# COMMAND ----------

schemas = {
    "landing": "Files exactly as downloaded from the publishers. Nothing reads from here except the pipeline.",
    "bronze": "Every published row as text, append-only, with the source file recorded.",
    "silver": "Typed, cleaned and conformed tables. One row per real-world thing.",
    "gold": "Tables shaped for analysis, models and dashboards.",
}
for name, comment in schemas.items():
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{name} COMMENT '{comment}'")
display(spark.sql(f"SHOW SCHEMAS IN {catalog}"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Landing volume and one folder per feed
# MAGIC Auto Loader watches each folder. A new file dropped into a folder is picked up by the next pipeline update.

# COMMAND ----------

spark.sql(
    f"CREATE VOLUME IF NOT EXISTS {catalog}.landing.raw "
    "COMMENT 'Source files from the Ontario Data Catalogue and Statistics Canada'"
)
root = f"/Volumes/{catalog}/landing/raw"
folders = {
    "es_outcomes_table1": "ES client outcomes, Table 1 (one CSV per fiscal year)",
    "es_outcomes_table2": "ES client outcomes, Table 2: Ontario Works and ODSP clients",
    "es_financials": "ES allocations and approved expenditure",
    "lfs_economic_region": "Statistics Canada table 14-10-0462-01 (one full extract per month)",
    "reference": "Technical dictionaries and contextual documentation. Not loaded by the pipeline.",
}
for folder in folders:
    dbutils.fs.mkdirs(f"{root}/{folder}")
display(dbutils.fs.ls(root))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Next
# MAGIC Upload each file into its folder: **Catalog > employment_lakehouse > landing > raw**, open the folder, **Upload to this volume**.
# MAGIC
# MAGIC | Folder | File |
# MAGIC |---|---|
# MAGIC | `es_outcomes_table1` | Client outcomes Table 1 CSV |
# MAGIC | `es_outcomes_table2` | Client outcomes Table 2 CSV |
# MAGIC | `es_financials` | Financials CSV |
# MAGIC | `lfs_economic_region` | `14100462.csv` (unzipped) |
# MAGIC | `reference` | Both technical dictionaries, both contextual documents, `14100462_MetaData.csv` |
# MAGIC
# MAGIC Then run the check below. Every data folder should show one file.

# COMMAND ----------

for folder in folders:
    files = dbutils.fs.ls(f"{root}/{folder}")
    print(f"{folder:22s} {len(files)} file(s)  " + ", ".join(f"{f.name} ({f.size:,} bytes)" for f in files))
