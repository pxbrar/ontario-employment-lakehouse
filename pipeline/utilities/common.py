"""Helpers shared by every feed.

Everything here is a plain function that takes a DataFrame or Column and returns
one. Nothing reads or writes a table, so the same code runs inside the Lakeflow
pipeline and in the local tests.

The casts are written to be safe under ANSI SQL mode, which Databricks serverless
compute turns on: a value is only cast after a pattern check has passed.
"""
import re

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

NBSP = "\u00a0"


def snake_case(name: str) -> str:
    """'Labour force characteristics' -> 'labour_force_characteristics'."""
    return re.sub(r"[^0-9A-Za-z]+", "_", name.strip().lstrip("\ufeff")).strip("_").lower()


def standardise_columns(df: DataFrame) -> DataFrame:
    """Rename source columns to snake_case. Columns that start with an underscore
    are ours (or Auto Loader's) and are left alone, except the catalogue's `_id`."""
    selected = []
    for name in df.columns:
        if name == "_id":
            new = "source_row_id"
        elif name.startswith("_"):
            new = name
        else:
            new = snake_case(name)
        selected.append(F.col(f"`{name}`").alias(new))
    return df.select(selected)


def add_ingest_metadata(df: DataFrame) -> DataFrame:
    """Record which file each row came from and when that file was last changed."""
    return df.select(
        "*",
        F.col("_metadata.file_path").alias("_source_file"),
        F.col("_metadata.file_modification_time").alias("_source_file_modified_at"),
        F.current_timestamp().alias("_ingested_at"),
    )


def to_bronze(df: DataFrame) -> DataFrame:
    """Bronze keeps every value exactly as published, as text."""
    return standardise_columns(add_ingest_metadata(df))


def latest_file_per(df: DataFrame, keys: list) -> DataFrame:
    """Keep the rows that came from the newest file for each key.

    Bronze is append-only, so a corrected file for a year, or next month's full
    Statistics Canada extract, adds rows next to the old ones. Silver reads through
    this function so the newest publication wins and the older rows stay in bronze
    as history.
    """
    newest = F.max("_source_file_modified_at").over(Window.partitionBy(*keys))
    return (
        df.withColumn("_newest", newest)
        .where(F.col("_source_file_modified_at") == F.col("_newest"))
        .drop("_newest")
    )


def clean_text(col) -> Column:
    """Trim, collapse runs of whitespace, and remove an export artifact: the
    published addresses end in 'a' + non-breaking space, sometimes twice."""
    c = F.col(col) if isinstance(col, str) else col
    c = F.regexp_replace(c, f"(a{NBSP})+\\s*$", "")
    c = F.regexp_replace(c, NBSP, " ")
    c = F.trim(F.regexp_replace(c, r"\s+", " "))
    return F.when(c != "", c)


def whole_number(col) -> Column:
    """Text to INT, or NULL when the text is not a whole number."""
    c = F.trim(F.col(col) if isinstance(col, str) else col)
    return F.when(c.rlike(r"^[0-9]{1,9}$"), c).cast("int")


def dollars(col) -> Column:
    """Text to DECIMAL(14,2), or NULL when the text is not an amount."""
    c = F.trim(F.col(col) if isinstance(col, str) else col)
    return F.when(c.rlike(r"^-?[0-9]{1,12}(\.[0-9]{1,2})?$"), c).cast("decimal(14,2)")


def number(col) -> Column:
    """Text to DOUBLE, or NULL when the text is not a number."""
    c = F.trim(F.col(col) if isinstance(col, str) else col)
    return F.when(c.rlike(r"^-?[0-9]{1,15}(\.[0-9]{1,6})?$"), c).cast("double")


def lookup(mapping: dict, key) -> Column:
    """Dictionary lookup as a column expression. Unknown keys give NULL."""
    k = F.col(key) if isinstance(key, str) else key
    pairs = [F.lit(x) for item in mapping.items() for x in item]
    return F.try_element_at(F.create_map(*pairs), k)


def fiscal_year_label(col) -> Column:
    """The two datasets write the same year as 'FY202223' and '2022-2023'.
    Both become '2022-23'. Anything else becomes NULL and is caught by a rule."""
    c = F.trim(F.col(col) if isinstance(col, str) else col)
    return (
        F.when(c.rlike(r"^FY[0-9]{6}$"), F.concat(F.substring(c, 3, 4), F.lit("-"), F.substring(c, 7, 2)))
        .when(c.rlike(r"^[0-9]{4}-[0-9]{4}$"), F.concat(F.substring(c, 1, 4), F.lit("-"), F.substring(c, 8, 2)))
        .when(c.rlike(r"^[0-9]{4}-[0-9]{2}$"), c)
    )
