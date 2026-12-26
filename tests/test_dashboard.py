"""The dashboard: its queries, and the file Databricks reads, which is generated from them.

The queries are run against the tables the local pipeline and the notebooks
write. What this cannot check is how Databricks draws the result; that is
checked by opening the dashboard in the workspace.
"""
import importlib.util
import itertools
import pathlib
import re

import pytest

from local_notebooks import CATALOG, run_notebook

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_dashboard", ROOT / "dashboards" / "build_dashboard.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)

DASHBOARD = builder.build()
WIDGETS = [
    (page["displayName"], item["widget"], item["position"]) for page in DASHBOARD["pages"] for item in page["layout"]
]
CHARTS = [(page, w, pos) for page, w, pos in WIDGETS if "spec" in w]


def kind(widget):
    return widget["spec"]["widgetType"]


def query(widget):
    return widget["queries"][0]["query"]


@pytest.fixture(scope="module")
def answers(spark, trained):
    """Every dataset query, run on the tables the pipeline and the three notebooks write."""
    run_notebook("ml/02_score.py", spark, {"catalog": CATALOG})
    run_notebook("ml/03_monitor.py", spark, {"catalog": CATALOG, "as_of": "2026-12-26"})
    out = {}
    for name, (_title, path) in builder.DATASETS.items():
        sql = builder.query_text(path).replace("employment_lakehouse.", f"{CATALOG}.")
        out[name] = spark.sql(sql).toPandas(), dict(spark.sql(sql).dtypes)
    return out


# ---------------------------------------------------------------- the file

def test_the_file_in_the_repository_is_what_the_builder_produces():
    assert builder.OUTPUT.read_text(encoding="utf-8") == builder.render(), "run: python dashboards/build_dashboard.py"


def test_queries_name_their_tables_in_full_and_stand_alone():
    for name, (_title, path) in builder.DATASETS.items():
        sql = builder.query_text(path)
        assert ";" not in sql and "--" not in sql, name
        tables_read = re.findall(r"(?:FROM|JOIN)\s+([A-Za-z_][\w.]*)", sql)
        real = [t for t in tables_read if t != "published"]  # `published` is a name defined inside the query
        assert real and all(re.fullmatch(r"employment_lakehouse\.(gold|ml)\.\w+", t) for t in real), (name, real)


def test_names_are_unique_and_safe():
    names = [w["name"] for _page, w, _pos in WIDGETS] + [p["name"] for p in DASHBOARD["pages"]]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{1,60}", n) for n in names)
    assert [d["name"] for d in DASHBOARD["datasets"]] == list(builder.DATASETS)
    used = {query(w)["datasetName"] for _page, w, _pos in CHARTS}
    assert used == set(builder.DATASETS)  # every chart has a dataset, and no dataset is left unused


def test_widgets_fit_the_grid_and_do_not_overlap():
    for page in DASHBOARD["pages"]:
        cells = set()
        for item in page["layout"]:
            p = item["position"]
            assert p["x"] >= 0 and p["width"] >= 1 and p["x"] + p["width"] <= builder.GRID_COLUMNS, item["widget"]["name"]
            mine = set(itertools.product(range(p["x"], p["x"] + p["width"]), range(p["y"], p["y"] + p["height"])))
            assert not cells & mine, f"{item['widget']['name']} overlaps another widget"
            cells |= mine
        height = max(y for _x, y in cells) + 1
        assert len(cells) == builder.GRID_COLUMNS * height, f"{page['displayName']} has a gap"


def test_counts_of_people_are_shown_in_full():
    in_full = {
        w["name"] for _page, w, _pos in CHARTS
        if kind(w) == "counter" and w["spec"]["encodings"]["value"].get("format", {}).get("abbreviation") == "none"
    }
    assert in_full == {"es-assisted-clients", "es-employed-at-exit"}


def test_widget_versions_follow_the_published_examples():
    assert {(kind(w), w["spec"]["version"]) for _page, w, _pos in CHARTS} == {
        ("counter", 2), ("table", 1), ("bar", 3), ("line", 3),
    }
    assert all(page["pageType"] == "PAGE_TYPE_CANVAS" for page in DASHBOARD["pages"])


# ---------------------------------------------------------------- the queries

def test_every_query_runs_and_returns_what_is_expected(answers):
    rows = {name: len(frame) for name, (frame, _types) in answers.items()}
    assert rows == {
        "es_totals": 1,
        "cost_per_client": 14,       # 15 catchment areas, one with no site that has both figures
        "es_by_catchment": 15,
        "es_sites": 258,
        "region_rates": 60 * 11,     # five years of months, eleven regions
        "newest_forecast": 11,
        "forecasts": 33,
        "monitoring_latest": 1,
        "backtest_by_year": 10 * 4,  # ten years, four methods
        "bias_by_region": 11,
        "accuracy_by_region": 0,     # nothing has matured yet
    }


def test_totals_match_the_figures_worked_out_from_the_files(answers):
    totals = answers["es_totals"][0].iloc[0]
    assert (totals["sites"], totals["assisted_clients"], totals["employed_at_exit"]) == (258, 104030, 70940)
    assert float(totals["approved_expenditure_millions"]) == 206.9

    cost = answers["cost_per_client"][0].set_index("catchment_area")["cost_per_assisted_client"].astype(float)
    assert round(cost["York"]) == 398 and round(cost["Halton"]) == 468 and cost.drop(
        ["York", "Halton", "Stratford-Bruce Peninsula"]
    ).min() > 1500

    rates = answers["es_by_catchment"][0]
    assert rates["sites"].sum() == 258
    # Peel was a prototype area: its three sites are listed with no published client counts
    assert list(rates[rates["employed_at_exit_percent"].isna()]["catchment_area"]) == ["Peel"]
    assert rates["employed_at_exit_percent"].dropna().between(50, 85).all()

    latest = answers["monitoring_latest"][0].iloc[0]
    assert latest["status"] == "waiting" and latest["forecasts_awaiting_actuals"] == 33
    assert latest["latest_data_month"] == "2026-11"

    bias = answers["bias_by_region"][0].set_index("geo_name")
    assert set(bias["row_count"]) == {44}  # forecasts made from 2023 on, per region
    assert bias["avg_forecast_error"].round(2).to_dict() == {
        "Kitchener-Waterloo-Barrie": -0.30, "Toronto": -0.06, "Hamilton-Niagara Peninsula": -0.06, "Ottawa": -0.04,
        "Windsor-Sarnia": -0.04, "Stratford-Bruce Peninsula": 0.03, "London": 0.13, "Kingston-Pembroke": 0.30,
        "Northeast": 0.40, "Northwest": 0.67, "Muskoka-Kawarthas": 0.68,
    }

    by_year = answers["backtest_by_year"][0]
    ridge = by_year[by_year["method"] == "Ridge regression"]["mean_absolute_error"].mean()
    no_change = by_year[by_year["method"] == "No change (baseline)"]["mean_absolute_error"].mean()
    assert ridge < no_change


def test_every_chart_uses_only_columns_its_query_returns(answers):
    for _page, w, _pos in CHARTS:
        frame, _types = answers[query(w)["datasetName"]]
        fields = query(w)["fields"]
        for field in fields:
            (column,) = re.findall(r"`([^`]+)`", field["expression"])
            assert column in frame.columns, (w["name"], column)
        named = {f["name"] for f in fields}
        encodings = w["spec"]["encodings"]
        used = [c["fieldName"] for c in encodings["columns"]] if kind(w) == "table" else [
            e["fieldName"] for e in encodings.values()
        ]
        assert set(used) == named, w["name"]


def test_table_columns_are_declared_with_the_type_the_query_returns(answers):
    for _page, w, _pos in CHARTS:
        if kind(w) != "table":
            continue
        _frame, types = answers[query(w)["datasetName"]]
        for column in w["spec"]["encodings"]["columns"]:
            actual = types[column["fieldName"]]
            if column["type"] == "integer":
                assert actual in ("int", "bigint"), (w["name"], column["fieldName"], actual)
            elif column["type"] == "float":
                assert actual == "double" or actual.startswith("decimal"), (w["name"], column["fieldName"], actual)
            else:
                assert actual == "string", (w["name"], column["fieldName"], actual)


def test_counters_read_one_row_and_charts_one_row_per_mark(answers):
    for _page, w, _pos in CHARTS:
        frame, _types = answers[query(w)["datasetName"]]
        if kind(w) == "counter":
            assert len(frame) == 1, w["name"]
        elif kind(w) in ("bar", "line"):
            # one row per bar or point, so SUM and AVG return the value itself
            keys = [re.findall(r"`([^`]+)`", f["expression"])[0] for f in query(w)["fields"][:-1]]
            assert not frame.duplicated(keys).any(), (w["name"], keys)
            assert query(w)["disaggregated"] is False
