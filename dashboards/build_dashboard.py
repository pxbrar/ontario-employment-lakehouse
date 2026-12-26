"""Build the dashboard file Databricks reads: employment_lakehouse.lvdash.json.

The dashboard is kept as code. Each dataset is a SQL file that can be read,
reviewed and tested on its own, the layout is the list at the bottom of this
file, and the JSON is generated from the two:

    python dashboards/build_dashboard.py

tests/test_dashboard.py runs every query against the tables the local pipeline
builds, checks that every chart only uses columns its query returns, and fails
if the JSON in the repository is not what this script produces.

The JSON follows the format of the dashboards Databricks publishes in its own
bundle-examples repository: a six-column grid, counters at version 2, tables at
version 1, bar and line charts at version 3.
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
OUTPUT = HERE / "employment_lakehouse.lvdash.json"
GRID_COLUMNS = 6

# name: (title shown in the dashboard editor, SQL file)
DATASETS = {
    "es_totals": ("Employment Service totals", "dashboards/datasets/es_totals.sql"),
    "cost_per_client": ("Cost per assisted client by catchment area", "sql/cost_per_client_by_catchment_area.sql"),
    "es_by_catchment": ("Employed at exit by catchment area", "dashboards/datasets/es_by_catchment.sql"),
    "es_sites": ("Service delivery sites", "dashboards/datasets/es_sites.sql"),
    "region_rates": ("Unemployment rate by region", "dashboards/datasets/region_rates.sql"),
    "newest_forecast": ("Newest forecast by region", "dashboards/datasets/newest_forecast.sql"),
    "forecasts": ("Forecasts not yet published", "dashboards/datasets/forecasts.sql"),
    "monitoring_latest": ("Latest monitoring run", "dashboards/datasets/monitoring_latest.sql"),
    "backtest_by_year": ("Backtest error by year", "dashboards/datasets/backtest_by_year.sql"),
    "bias_by_region": ("Forecast bias by region", "sql/forecast_bias_by_region.sql"),
    "accuracy_by_region": ("Checked forecasts by region", "dashboards/datasets/accuracy_by_region.sql"),
}


def query_text(path: str) -> str:
    """The SQL in a file, without the comment lines that explain it."""
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("--")).strip()


def _dataset(name: str) -> dict:
    title, path = DATASETS[name]
    return {"name": name, "displayName": title, "queryLines": [line + "\n" for line in query_text(path).splitlines()]}


def _field(column: str) -> dict:
    return {"name": column, "expression": f"`{column}`"}


def _query(dataset: str, fields: list, disaggregated: bool) -> list:
    return [{"name": "main_query", "query": {"datasetName": dataset, "fields": fields, "disaggregated": disaggregated}}]


def _frame(title: str, description: str = "") -> dict:
    frame = {"showTitle": True, "title": title}
    if description:
        frame.update({"showDescription": True, "description": description})
    return frame


def text(name: str, *lines: str) -> dict:
    return {"name": name, "multilineTextboxSpec": {"lines": [line + "\n" for line in lines]}}


# Counters shorten large numbers by default (104,030 becomes 104.03K). A count of
# people is shown in full.
WHOLE_NUMBER = {
    "type": "number-plain",
    "decimalPlaces": {"type": "max", "places": 0},
    "abbreviation": "none",
    "hideGroupSeparator": False,
}


def counter(name: str, dataset: str, column: str, title: str, description: str = "", in_full: bool = False) -> dict:
    """A single number. The dataset returns one row, so the column is shown as it is."""
    value = {"fieldName": column, "displayName": title}
    if in_full:
        value["format"] = WHOLE_NUMBER
    return {
        "name": name,
        "queries": _query(dataset, [_field(column)], disaggregated=True),
        "spec": {
            "version": 2,
            "widgetType": "counter",
            "encodings": {"value": value},
            "frame": _frame(title, description),
        },
    }


def bar(name, dataset, x, y, title, x_title, y_title, color=None, color_title="", description="") -> dict:
    """One bar per value of x. The datasets hold one row per bar, so SUM returns the value itself."""
    measure = f"sum({y})"
    fields = [_field(x)] + ([_field(color)] if color else []) + [{"name": measure, "expression": f"SUM(`{y}`)"}]
    encodings = {
        "x": {"fieldName": x, "scale": {"type": "categorical"}, "displayName": x_title},
        "y": {"fieldName": measure, "scale": {"type": "quantitative"}, "displayName": y_title},
    }
    if color:
        encodings["color"] = {"fieldName": color, "scale": {"type": "categorical"}, "displayName": color_title}
    return {
        "name": name,
        "queries": _query(dataset, fields, disaggregated=False),
        "spec": {"version": 3, "widgetType": "bar", "encodings": encodings, "frame": _frame(title, description)},
    }


def line(name, dataset, x, every, y, color, title, x_title, y_title, color_title, description="") -> dict:
    """One line per value of color, over time. `every` is MONTH or YEAR."""
    period = f"{every.lower()}ly({x})"
    measure = f"avg({y})"
    fields = [
        _field(color),
        {"name": period, "expression": f'DATE_TRUNC("{every}", `{x}`)'},
        {"name": measure, "expression": f"AVG(`{y}`)"},
    ]
    encodings = {
        "x": {"fieldName": period, "scale": {"type": "temporal"}, "displayName": x_title},
        "y": {"fieldName": measure, "scale": {"type": "quantitative"}, "displayName": y_title},
        "color": {"fieldName": color, "scale": {"type": "categorical"}, "displayName": color_title},
    }
    return {
        "name": name,
        "queries": _query(dataset, fields, disaggregated=False),
        "spec": {"version": 3, "widgetType": "line", "encodings": encodings, "frame": _frame(title, description)},
    }


_NUMBER_FORMAT = {"integer": "0", "float": "0.0", "float2": "0.00"}


def _column(position: int, column: str, title: str, kind: str) -> dict:
    """One table column. `kind` is string, integer, float (one decimal) or float2 (two)."""
    number = kind != "string"
    spec = {
        "fieldName": column,
        "booleanValues": ["false", "true"],
        "imageUrlTemplate": "{{ @ }}",
        "imageTitleTemplate": "{{ @ }}",
        "imageWidth": "",
        "imageHeight": "",
        "linkUrlTemplate": "{{ @ }}",
        "linkTextTemplate": "{{ @ }}",
        "linkTitleTemplate": "{{ @ }}",
        "linkOpenInNewTab": True,
        "type": "string" if not number else ("integer" if kind == "integer" else "float"),
        "displayAs": "number" if number else "string",
        "visible": True,
        "order": 100000 + position,
        "title": title,
        "allowSearch": not number,
        "alignContent": "right" if number else "left",
        "allowHTML": False,
        "highlightLinks": False,
        "useMonospaceFont": False,
        "preserveWhitespace": False,
    }
    if number:
        spec["numberFormat"] = _NUMBER_FORMAT[kind]
    return spec


def table(name: str, dataset: str, columns: list, title: str, description: str = "") -> dict:
    """Rows as the dataset returns them. columns: (column, title, kind)."""
    return {
        "name": name,
        "queries": _query(dataset, [_field(column) for column, _title, _kind in columns], disaggregated=True),
        "spec": {
            "version": 1,
            "widgetType": "table",
            "encodings": {"columns": [_column(i, *column) for i, column in enumerate(columns)]},
            "invisibleColumns": [],
            "allowHTMLByDefault": False,
            "itemsPerPage": 25,
            "paginationSize": "default",
            "condensed": True,
            "withRowNumber": False,
            "frame": _frame(title, description),
        },
    }


# ------------------------------------------------------------------ the dashboard
# Each page is a list of (widget, x, y, width, height) on a six-column grid.

EMPLOYMENT_SERVICE = [
    (
        text(
            "es-intro",
            "## Employment Service, 2022-23",
            "",
            "Results the ministry publishes for each of 258 service delivery sites, joined to its financial records. "
            "Counts are closed service plans, and counts of 5 or less are suppressed at source, so totals are sums "
            "of what was published.",
            "",
            "**Compare cost within a rollout phase, not across.** York, Halton and Stratford-Bruce Peninsula moved "
            "to the new employment services model during the year, and their financial records appear to cover only "
            "part of it.",
        ),
        0, 0, 6, 3,
    ),
    (
        counter("es-assisted-clients", "es_totals", "assisted_clients", "Assisted clients", "Closed service plans", in_full=True),
        0, 3, 2, 2,
    ),
    (
        counter("es-employed-at-exit", "es_totals", "employed_at_exit", "Employed at exit", "When the plan closed", in_full=True),
        2, 3, 2, 2,
    ),
    (
        counter(
            "es-approved-expenditure", "es_totals", "approved_expenditure_millions",
            "Approved expenditure ($ millions)", "Across all budget lines",
        ),
        4, 3, 2, 2,
    ),
    (
        bar(
            "es-cost-per-client", "cost_per_client", "catchment_area", "cost_per_assisted_client",
            "Cost per assisted client", "Catchment area", "Dollars", color="est_phase", color_title="Rollout phase",
            description="Approved expenditure over assisted clients, sites with both",
        ),
        0, 5, 3, 7,
    ),
    (
        bar(
            "es-employed-at-exit-rate", "es_by_catchment", "catchment_area", "employed_at_exit_percent",
            "Employed at exit", "Catchment area", "Percent", color="est_phase",
            color_title="Rollout phase", description="Percent of assisted clients, sites where both counts were published",
        ),
        3, 5, 3, 7,
    ),
    (
        table(
            "es-sites", "es_sites",
            [
                ("site_name", "Site", "string"),
                ("provider_name", "Service provider", "string"),
                ("catchment_area", "Catchment area", "string"),
                ("est_phase", "Rollout phase", "string"),
                ("assisted_clients", "Assisted clients", "integer"),
                ("employed_at_exit_percent", "Employed at exit (%)", "float"),
                ("employed_at_3_months_percent", "Employed at 3 months (%)", "float"),
                ("cost_per_assisted_client", "Cost per client ($)", "integer"),
                ("implied_client_target", "Implied target", "integer"),
                ("implied_target_attainment_percent", "Implied target reached (%)", "integer"),
            ],
            "Service delivery sites",
            "Blank means suppressed or not published. The implied target is worked back from the funding "
            "allocation; it is not the contracted target.",
        ),
        0, 12, 6, 9,
    ),
]

LABOUR_MARKET = [
    (
        text(
            "lm-intro",
            "## Regional labour market and forecast",
            "",
            "Unemployment rate for Ontario's 11 economic regions from Statistics Canada table 14-10-0462-01: a "
            "three-month moving average, not seasonally adjusted, so it rises and falls with the seasons.",
            "",
            "The forecast is for three months after the latest published month. Each range is where the actual rate "
            "landed about 80% of the time when the model was tested on past years.",
        ),
        0, 0, 6, 2,
    ),
    (
        line(
            "lm-unemployment-rate", "region_rates", "ref_month", "MONTH", "unemployment_rate", "region",
            "Unemployment rate by economic region", "Month", "Percent", "Economic region",
            description="Last five years of published months",
        ),
        0, 2, 6, 7,
    ),
    (
        bar(
            "lm-forecast-change", "newest_forecast", "region", "forecast_change",
            "Forecast change in the unemployment rate over the next three months", "Economic region",
            "Percentage points", description="From the latest published month. Above zero means a higher rate is forecast.",
        ),
        0, 9, 6, 6,
    ),
    (
        table(
            "lm-forecasts", "forecasts",
            [
                ("region", "Economic region", "string"),
                ("made_from", "Made from", "string"),
                ("forecast_for", "Forecast for", "string"),
                ("rate_at_origin", "Rate when made (%)", "float"),
                ("forecast_rate", "Forecast (%)", "float2"),
                ("forecast_low", "Range, low (%)", "float2"),
                ("forecast_high", "Range, high (%)", "float2"),
                ("forecast_change", "Change (points)", "float2"),
                ("model_version", "Model version", "integer"),
            ],
            "Forecasts waiting for their actual figure",
        ),
        0, 15, 6, 9,
    ),
]

FORECAST_QUALITY = [
    (
        text(
            "fq-intro",
            "## Is the forecast still worth publishing?",
            "",
            "The model has to beat the simplest forecast there is: the rate stays where it is. The monitoring run "
            "checks every forecast once its month is published and gives one status with the reason for it. It asks "
            "for a review when the model has been no better than no change over the last twelve target months, or "
            "when fewer than 60% of actual rates fell inside the published ranges.",
        ),
        0, 0, 6, 2,
    ),
    (
        table(
            "fq-status", "monitoring_latest",
            [
                ("status", "Status", "string"),
                ("status_reason", "Why", "string"),
                ("checked_at_utc", "Checked (UTC)", "string"),
                ("latest_data_month", "Data runs to", "string"),
                ("champion_version", "Champion version", "integer"),
            ],
            "Latest monitoring run",
        ),
        0, 2, 6, 3,
    ),
    (
        counter(
            "fq-awaiting", "monitoring_latest", "forecasts_awaiting_actuals", "Forecasts waiting for their actual figure",
        ),
        0, 5, 3, 2,
    ),
    (counter("fq-checked", "monitoring_latest", "forecasts_checked", "Forecasts checked so far"), 3, 5, 3, 2),
    (
        line(
            "fq-backtest-by-year", "backtest_by_year", "year", "YEAR", "mean_absolute_error", "method",
            "Average miss by year in the backtest", "Year the forecasts were made", "Percentage points", "Method",
            description="Each year forecast by a model trained only on what had been published before it. Lower is better.",
        ),
        0, 7, 6, 7,
    ),
    (
        bar(
            "fq-bias-by-region", "bias_by_region", "geo_name", "avg_forecast_error",
            "Where the model has run high or low since 2023", "Economic region", "Percentage points",
            description="Average of forecast minus actual rate in the backtest, 44 forecasts per region. "
            "Above zero means the forecast was too high.",
        ),
        0, 14, 6, 6,
    ),
    (
        table(
            "fq-accuracy-by-region", "accuracy_by_region",
            [
                ("region", "Economic region", "string"),
                ("forecasts_checked", "Forecasts checked", "integer"),
                ("mae_model", "Average miss, model", "float2"),
                ("mae_no_change", "Average miss, no change", "float2"),
                ("bias", "Bias", "float2"),
                ("share_inside_range", "Share inside range", "float2"),
            ],
            "Published forecasts checked against the actual rate, by region",
            "Empty until the first forecast month is published.",
        ),
        0, 20, 6, 5,
    ),
]

PAGES = [
    ("employment-service", "Employment Service 2022-23", EMPLOYMENT_SERVICE),
    ("labour-market", "Labour market and forecast", LABOUR_MARKET),
    ("forecast-quality", "Forecast quality", FORECAST_QUALITY),
]


def build() -> dict:
    return {
        "datasets": [_dataset(name) for name in DATASETS],
        "pages": [
            {
                "name": name,
                "displayName": title,
                "pageType": "PAGE_TYPE_CANVAS",
                "layout": [
                    {"widget": widget, "position": {"x": x, "y": y, "width": width, "height": height}}
                    for widget, x, y, width, height in layout
                ],
            }
            for name, title, layout in PAGES
        ],
    }


def render() -> str:
    return json.dumps(build(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render(), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
