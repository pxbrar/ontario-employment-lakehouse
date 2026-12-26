"""Unit tests for the small shared functions."""
import pytest
from pyspark.sql import functions as F

from utilities import common


def one(spark, expression, value):
    return spark.createDataFrame([(value,)], "v string").select(expression.alias("out")).first()["out"]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Labour force characteristics", "labour_force_characteristics"),
        ("REF_DATE", "ref_date"),
        ("MINSTRY_APPROVED_EXPENDITURES_DOLLARS", "minstry_approved_expenditures_dollars"),
        ("\ufeffGEO", "geo"),
    ],
)
def test_snake_case(raw, expected):
    assert common.snake_case(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [("FY202223", "2022-23"), ("2022-2023", "2022-23"), ("2022-23", "2022-23"), (" FY202324 ", "2023-24"), ("2022", None), (None, None)],
)
def test_fiscal_year_label(spark, raw, expected):
    assert one(spark, common.fiscal_year_label("v"), raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("380 ST ANDREW ST Wa\u00a0", "380 ST ANDREW ST W"),
        ("37 ALMA STa\u00a0a\u00a0", "37 ALMA ST"),
        ("VPI  - Richmond Hill", "VPI - Richmond Hill"),
        (" SCARBOROUGH", "SCARBOROUGH"),
        ("Centre de services \u00a0 l'emploi", "Centre de services l'emploi"),
        ("Ottawa", "Ottawa"),  # an ordinary trailing 'a' is not touched
        ("   ", None),
        (None, None),
    ],
)
def test_clean_text(spark, raw, expected):
    assert one(spark, common.clean_text("v"), raw) == expected


@pytest.mark.parametrize("raw, expected", [("1490", 1490), (" 0 ", 0), ("x", None), ("SP", None), ("", None), ("12.5", None), ("-3", None), (None, None)])
def test_whole_number_never_raises(spark, raw, expected):
    assert one(spark, common.whole_number("v"), raw) == expected


@pytest.mark.parametrize("raw, expected", [("284810", 284810), ("19.50", 19.5), ("", None), ("n/a", None), (None, None)])
def test_dollars(spark, raw, expected):
    out = one(spark, common.dollars("v"), raw)
    assert (float(out) if out is not None else None) == expected


@pytest.mark.parametrize("raw, expected", [("7.3", 7.3), ("27781.5", 27781.5), ("", None), ("..", None), ("F", None)])
def test_number(spark, raw, expected):
    assert one(spark, common.number("v"), raw) == expected


def test_lookup_unknown_key_is_null(spark):
    assert one(spark, common.lookup({"a": "1"}, "v"), "a") == "1"
    assert one(spark, common.lookup({"a": "1"}, "v"), "zzz") is None
    assert one(spark, common.lookup({"a": "1"}, "v"), None) is None


def test_latest_file_per_keeps_newest_file_for_each_key(spark):
    rows = [
        ("2022-23", "A", "old", "2026-01-01 00:00:00"),
        ("2022-23", "B", "old", "2026-01-01 00:00:00"),
        ("2022-23", "A", "new", "2026-02-01 00:00:00"),  # corrected file drops site B
        ("2023-24", "A", "only", "2026-01-15 00:00:00"),
    ]
    df = spark.createDataFrame(rows, "fy string, site string, v string, ts string").withColumn(
        "_source_file_modified_at", F.to_timestamp("ts")
    )
    got = sorted((r.fy, r.site, r.v) for r in common.latest_file_per(df, ["fy"]).collect())
    assert got == [("2022-23", "A", "new"), ("2023-24", "A", "only")]
