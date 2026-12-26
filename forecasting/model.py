"""Three-month-ahead forecast of the unemployment rate in each Ontario economic
region.

Plain pandas and scikit-learn. Nothing here touches Spark, MLflow or Databricks,
so the same functions run in the training notebook, in the scoring job and in
the local tests.

What is forecast: the published rate is a three-month moving average. The value
three months ahead is the first one that shares no months with the latest value,
so it is the nearest figure that is actually new. The model predicts the change
over those three months, and the forecast is the current rate plus that change.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

HORIZON_MONTHS = 3

NUMERIC_FEATURES = [
    "unemployment_rate",
    "change_1_month",
    "change_3_months",
    "change_12_months",
    "seasonal_change_last_year",
    "gap_from_12_month_mean",
    "gap_from_province",
    "province_change_3_months",
    "province_seasonal_change_last_year",
    "participation_rate",
    "participation_change_12_months",
    "employment_rate_change_3_months",
    "unemployment_rate_standard_error",
]
CATEGORICAL_FEATURES = ["geo_code", "target_month_of_year"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "change_in_3_months"

# Forecasts that need no model. A model earns its place by beating these.
BASELINES = ["persistence", "same_change_as_last_year"]
CANDIDATES = ["ridge", "gradient_boosting"]

# The pandemic years are reported separately: every method fails in 2020, and a
# model should not be chosen on how it happened to do in a one-off shock.
SHOCK_YEARS = (2020, 2021)


def training_frame(features: pd.DataFrame, actuals: pd.DataFrame) -> pd.DataFrame:
    """Attach to each feature row the rate that was later published for its target
    month. Rows whose target month has not been published yet keep a missing label."""
    label = actuals[["geo_code", "ref_month", "unemployment_rate", "unemployment_rate_standard_error"]].rename(
        columns={
            "ref_month": "target_month",
            "unemployment_rate": "actual_rate",
            "unemployment_rate_standard_error": "actual_standard_error",
        }
    )
    frame = features.copy()
    for column in ("ref_month", "target_month"):
        frame[column] = pd.to_datetime(frame[column])
    label["target_month"] = pd.to_datetime(label["target_month"])
    frame["geo_code"] = frame["geo_code"].astype(str)
    label["geo_code"] = label["geo_code"].astype(str)
    frame["target_month_of_year"] = frame["target_month_of_year"].astype("int64")
    frame = frame.merge(label, on=["geo_code", "target_month"], how="left", validate="one_to_one")
    frame[TARGET] = frame["actual_rate"] - frame["unemployment_rate"]
    return frame.sort_values(["ref_month", "geo_code"]).reset_index(drop=True)


def labelled(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[frame["actual_rate"].notna()]


def to_score(frame: pd.DataFrame) -> pd.DataFrame:
    """Rows whose target month is still in the future: the forecasts to publish."""
    return frame[frame["actual_rate"].isna()]


def make_model(name: str) -> Pipeline:
    if name == "ridge":
        prepare = ColumnTransformer(
            [
                ("numeric", StandardScaler(), NUMERIC_FEATURES),
                ("category", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ]
        )
        return Pipeline([("prepare", prepare), ("model", RidgeCV(alphas=np.logspace(-2, 3, 20)))])
    if name == "gradient_boosting":
        prepare = ColumnTransformer(
            [
                ("numeric", "passthrough", NUMERIC_FEATURES),
                ("category", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CATEGORICAL_FEATURES),
            ]
        )
        categorical = [len(NUMERIC_FEATURES), len(NUMERIC_FEATURES) + 1]
        model = HistGradientBoostingRegressor(
            max_depth=3,
            learning_rate=0.05,
            max_iter=300,
            l2_regularization=1.0,
            min_samples_leaf=20,
            categorical_features=categorical,
            random_state=7,
        )
        return Pipeline([("prepare", prepare), ("model", model)])
    raise ValueError(f"unknown model: {name}")


def fit(name: str, frame: pd.DataFrame) -> Pipeline:
    rows = labelled(frame)
    return make_model(name).fit(rows[FEATURES], rows[TARGET])


def _baseline(name: str, rows: pd.DataFrame) -> pd.Series:
    if name == "persistence":  # the rate stays where it is
        return rows["unemployment_rate"]
    if name == "same_change_as_last_year":  # it moves as it did over these months last year
        return rows["unemployment_rate"] + rows["seasonal_change_last_year"]
    raise ValueError(f"unknown baseline: {name}")


def backtest(frame: pd.DataFrame, first_year: int, last_year: int, candidates=CANDIDATES) -> pd.DataFrame:
    """Forecast each year the way it would have been forecast at the time.

    For each test year, a model is trained only on rows whose outcome had already
    been published before 1 January of that year, then forecasts every origin
    month in the year. Returns one row per region and origin month with the
    actual rate and each method's forecast.
    """
    rows = labelled(frame)
    folds = []
    for year in range(first_year, last_year + 1):
        start, end = pd.Timestamp(year, 1, 1), pd.Timestamp(year + 1, 1, 1)
        train = rows[rows["target_month"] < start]
        test = rows[(rows["ref_month"] >= start) & (rows["ref_month"] < end)]
        if train.empty or test.empty:
            continue
        out = test[
            ["geo_code", "geo_name", "ref_month", "target_month", "unemployment_rate", "actual_rate", "actual_standard_error"]
        ].copy()
        out.insert(0, "fold_year", year)
        out["training_rows"] = len(train)
        for name in BASELINES:
            out[f"forecast_{name}"] = _baseline(name, test).to_numpy()
        for name in candidates:
            model = make_model(name).fit(train[FEATURES], train[TARGET])
            out[f"forecast_{name}"] = test["unemployment_rate"].to_numpy() + model.predict(test[FEATURES])
        folds.append(out)
    return pd.concat(folds, ignore_index=True)


def methods_in(results: pd.DataFrame) -> list:
    return [c[len("forecast_"):] for c in results.columns if c.startswith("forecast_")]


def _errors(results: pd.DataFrame, method: str) -> pd.Series:
    return results[f"forecast_{method}"] - results["actual_rate"]


def error_summary(results: pd.DataFrame) -> pd.DataFrame:
    """One row per method: how far off it was, in percentage points."""
    calm = results[~results["fold_year"].isin(SHOCK_YEARS)]
    baseline = float(_errors(results, "persistence").abs().mean())
    baseline_calm = float(_errors(calm, "persistence").abs().mean())
    rows = []
    for method in methods_in(results):
        e, e_calm = _errors(results, method), _errors(calm, method)
        rows.append(
            {
                "method": method,
                "forecasts": int(len(e)),
                "mae": float(e.abs().mean()),
                "rmse": float(np.sqrt((e**2).mean())),
                "bias": float(e.mean()),
                "improvement_over_persistence": float(1 - e.abs().mean() / baseline),
                "mae_excluding_shock_years": float(e_calm.abs().mean()),
                "improvement_excluding_shock_years": float(1 - e_calm.abs().mean() / baseline_calm),
                "share_within_2_standard_errors": float((e.abs() <= 2 * results["actual_standard_error"]).mean()),
                "years_better_than_persistence": int(
                    sum(
                        _errors(g, method).abs().mean() < _errors(g, "persistence").abs().mean()
                        for _year, g in results.groupby("fold_year")
                    )
                ),
            }
        )
    return pd.DataFrame(rows).sort_values("mae").reset_index(drop=True)


def error_by(results: pd.DataFrame, column: str) -> pd.DataFrame:
    """Mean absolute error of every method, by fold year or by region."""
    out = {}
    for key, group in results.groupby(column):
        out[key] = {m: float(_errors(group, m).abs().mean()) for m in methods_in(results)}
        out[key]["forecasts"] = int(len(group))
    return pd.DataFrame(out).T.rename_axis(column).reset_index()


def choose_champion(summary: pd.DataFrame, candidates=CANDIDATES, minimum_improvement: float = 0.05):
    """The candidate with the lowest error, if it beats persistence by the required
    margin with and without the shock years. Otherwise None: no model is promoted."""
    models = summary[summary["method"].isin(candidates)]
    if models.empty:
        return None
    best = models.sort_values("mae").iloc[0]
    good = (
        best["improvement_over_persistence"] >= minimum_improvement
        and best["improvement_excluding_shock_years"] >= minimum_improvement
    )
    return str(best["method"]) if good else None


def interval_offsets(results: pd.DataFrame, method: str, coverage: float = 0.8) -> pd.DataFrame:
    """How far the actual rate landed from the forecast in the backtest, per region.
    Adding these offsets to a forecast gives a range that held the actual value
    `coverage` of the time."""
    tail = (1 - coverage) / 2
    miss = (results["actual_rate"] - results[f"forecast_{method}"]).rename("miss")
    grouped = pd.concat([results["geo_code"], miss], axis=1).groupby("geo_code")["miss"]
    out = pd.DataFrame({"lower_offset": grouped.quantile(tail), "upper_offset": grouped.quantile(1 - tail)})
    return out.reset_index()


def forecast(model: Pipeline, rows: pd.DataFrame, offsets: pd.DataFrame) -> pd.DataFrame:
    """Forecasts for the given feature rows, with a range from the backtest."""
    out = rows[["geo_code", "geo_name", "ref_month", "target_month", "unemployment_rate"]].copy()
    out = out.rename(columns={"ref_month": "origin_month", "unemployment_rate": "rate_at_origin"})
    out["forecast_change"] = model.predict(rows[FEATURES])
    out["forecast_rate"] = out["rate_at_origin"] + out["forecast_change"]
    out = out.merge(offsets, on="geo_code", how="left")
    out["forecast_low"] = out["forecast_rate"] + out["lower_offset"]
    out["forecast_high"] = out["forecast_rate"] + out["upper_offset"]
    out["forecast_persistence"] = out["rate_at_origin"]
    columns = ["forecast_change", "forecast_rate", "forecast_low", "forecast_high"]
    out[columns] = out[columns].round(2)
    return out.drop(columns=["lower_offset", "upper_offset"]).sort_values(["target_month", "geo_code"]).reset_index(drop=True)
