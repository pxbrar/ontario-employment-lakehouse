"""Write the table the R analysis reads: analysis/data/site_performance.csv.

R does not run on Databricks Free Edition, so the analysis works from a copy of
gold.site_performance. The copy is built here by the pipeline's own code, run
locally on the published files, and a test fails if the file in the repository
is not what the pipeline produces.

    python analysis/export_site_table.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "analysis" / "data" / "site_performance.csv"

# One row per site; only what the analysis uses.
COLUMNS = [
    "sds_id",
    "sector",
    "catchment_area",
    "est_phase",
    "economic_region",
    "region_unemployment_rate",
    "assisted_clients",
    "employed_at_exit",
    "social_assistance_share",
]


def site_table(spark) -> str:
    """The gold site table as CSV text, sorted by site, with suppressed counts left empty."""
    frame = spark.read.table("gold.site_performance").select(*COLUMNS).toPandas().sort_values("sds_id")
    for column in ("assisted_clients", "employed_at_exit"):
        frame[column] = frame[column].astype("Int64")
    frame["social_assistance_share"] = frame["social_assistance_share"].round(4)
    return frame.to_csv(index=False, lineterminator="\n")


if __name__ == "__main__":
    for folder in (ROOT / "employment_lakehouse_pipeline", ROOT / "tests"):
        sys.path.insert(0, str(folder))
    import tempfile

    from pyspark.sql import SparkSession

    import local_pipeline

    spark = (
        SparkSession.builder.master("local[2]")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.warehouse.dir", tempfile.mkdtemp())
        .config("spark.sql.ansi.enabled", "true")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    local_pipeline.run(spark, str(ROOT / "data" / "sample"))
    OUTPUT.write_text(site_table(spark), encoding="utf-8")
    spark.stop()
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
