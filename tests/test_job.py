"""The scheduled job's definition, as exported from the Databricks Jobs UI.

The job itself only runs in the workspace. These checks keep the copy in the
repository in step with the code: the notebooks it names exist, the order is
pipeline, score, monitor, and nothing personal was left in the export.
"""
import pathlib

import pytest

yaml = pytest.importorskip("yaml")

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = ROOT / "jobs" / "employment_lakehouse_monthly.yml"


@pytest.fixture(scope="module")
def job():
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))["resources"]["jobs"]["employment_lakehouse_monthly"]


def test_tasks_run_in_order(job):
    tasks = job["tasks"]
    assert [t["task_key"] for t in tasks] == ["refresh_pipeline", "score", "monitor"]
    assert "pipeline_task" in tasks[0] and "depends_on" not in tasks[0]
    assert tasks[1]["depends_on"] == [{"task_key": "refresh_pipeline"}]
    assert tasks[2]["depends_on"] == [{"task_key": "score"}]


def test_notebook_tasks_point_at_notebooks_in_this_repository(job):
    for task in job["tasks"][1:]:
        path = task["notebook_task"]["notebook_path"]
        inside = path.split("/ontario-employment-lakehouse/", 1)[1]
        source = ROOT / f"{inside}.py"
        assert source.exists(), path
        assert source.read_text(encoding="utf-8").startswith("# Databricks notebook source")
    assert [t["notebook_task"]["notebook_path"].rsplit("/", 1)[1] for t in job["tasks"][1:]] == ["02_score", "03_monitor"]


def test_runs_monthly_the_day_after_the_data_is_expected(job):
    from forecasting import monitoring

    (trigger,) = job["triggers"]
    seconds, minutes, hour, day, month, weekday = trigger["schedule"]["quartz_cron_expression"].split()
    assert (seconds, minutes, hour, month, weekday) == ("0", "0", "9", "*", "?")
    assert int(day) == monitoring.RELEASE_DAY + 1  # the monitoring run expects last month's figures from the 15th
    assert trigger["schedule"]["timezone_id"] == "America/Toronto" and trigger["pause_status"] == "UNPAUSED"


def test_nothing_personal_is_left_in_the_export():
    text = PATH.read_text(encoding="utf-8")
    assert "@" not in text and "/Workspace/Users/<user>" in text
