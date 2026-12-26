"""What happens when a new file arrives: a revised Statistics Canada extract, a
corrected ES file, and a file that breaks the privacy rule."""
import os

import pytest
from pyspark.sql import functions as F

import local_pipeline
from utilities import es, lfs, rules
from utilities.common import to_bronze

LFS_HEADER = '"REF_DATE","GEO","DGUID","Labour force characteristics","Statistics","UOM","UOM_ID","SCALAR_FACTOR","SCALAR_ID","VECTOR","COORDINATE","VALUE","STATUS","SYMBOL","TERMINATED","DECIMALS"'


def lfs_row(month, value, geo="Toronto, Ontario", dguid="2021S05003530", stat="Estimate"):
    return f'"{month}","{geo}","{dguid}","Unemployment rate","{stat}","Percent","239","units","0","v1","40.8.1","{value}","","","","1"'


def write(path, lines, modified):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.utime(path, (modified, modified))


def bronze(spark, folder):
    return to_bronze(local_pipeline._read_local(spark, str(folder)))


def test_a_revised_extract_replaces_old_values_and_adds_the_new_month(spark, tmp_path):
    write(tmp_path / "2026-10.csv", [LFS_HEADER, lfs_row("2026-09", "7.7"), lfs_row("2026-10", "7.9")], 1_790_000_000)
    # next month's extract revises October and adds November
    write(tmp_path / "2026-11.csv", [LFS_HEADER, lfs_row("2026-09", "7.7"), lfs_row("2026-10", "7.6"), lfs_row("2026-11", "7.3"),
                                     lfs_row("2026-11", "5.0", geo="Montréal, Quebec", dguid="2021S05002440")], 1_792_000_000)
    raw = bronze(spark, tmp_path)
    assert raw.count() == 6  # bronze keeps both publications

    got = {str(r.ref_month): r.estimate for r in lfs.region_month(raw).collect()}
    assert got == {"2026-09-01": 7.7, "2026-10-01": 7.6, "2026-11-01": 7.3}


ES_HEADER = "_id,est_region,fiscal_year,eo_program,sds_id,sds_name,sds_sec,num_assist,out_exit_sum_emp,out_exit_sum_te,out_exit_unemp,out_exit_sum_oth,out_exit_unkn,out_exit_null,out_3_sum_emp,out_3_sum_te,out_3_unemp,out_3_sum_oth,out_3_unkn,out_3_null"


def es_row(i, site, assisted, employed="60", fy="FY202223"):
    return f"{i},Toronto,{fy},ES,{site},Site {site},College,{assisted},{employed},10,10,10,10,0,40,10,10,10,10,20"


def table2_like(spark, table1):
    return table1.withColumn("soi_ow_odsp", F.lit("OW")).limit(0)


def test_a_corrected_file_replaces_the_whole_year(spark, tmp_path):
    write(tmp_path / "v1.csv", [ES_HEADER, es_row(1, "9000A", "100"), es_row(2, "9000B", "100")], 1_790_000_000)
    write(tmp_path / "v2.csv", [ES_HEADER, es_row(1, "9000A", "110", employed="70")], 1_791_000_000)  # 9000B withdrawn
    write(tmp_path / "next_year.csv", [ES_HEADER, es_row(1, "9000A", "120", employed="80", fy="FY202324")], 1_790_500_000)
    raw = bronze(spark, tmp_path)

    counts = es.outcome_counts(raw, table2_like(spark, raw)).where("outcome = 'assisted'")
    got = sorted((r.fiscal_year, r.sds_id, r.client_count) for r in counts.collect())
    assert got == [("2022-23", "9000A", 110), ("2023-24", "9000A", 120)]


def test_a_file_that_publishes_a_small_count_is_caught(spark, tmp_path):
    write(tmp_path / "leak.csv", [ES_HEADER, es_row(1, "9000A", "100", employed="3")], 1_790_000_000)
    raw = bronze(spark, tmp_path)
    counts = es.outcome_counts(raw, table2_like(spark, raw))
    rule = rules.ES_OUTCOME_COUNT["fail"]["no_small_counts_published"]
    leaked = counts.where(~F.expr(rule)).collect()
    assert [(r.sds_id, r.outcome, r.client_count) for r in leaked] == [("9000A", "employed", 3)]


@pytest.mark.parametrize("cell, expected", [("x", "primary"), ("SP", "secondary"), ("12", "none"), ("", "missing"), ("n/a", "unrecognised"), ("X", "unrecognised")])
def test_cell_classification(spark, tmp_path, cell, expected):
    write(tmp_path / "f.csv", [ES_HEADER, es_row(1, "9000A", cell)], 1_790_000_000)
    raw = bronze(spark, tmp_path)
    row = es.outcome_counts(raw, table2_like(spark, raw)).where("outcome = 'assisted'").first()
    assert row.suppression == expected
    assert row.client_count == (12 if expected == "none" else None)
