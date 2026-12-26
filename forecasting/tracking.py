"""MLflow tracking and model registration for the forecast.

Kept apart from model.py so the modelling code has no dependency on MLflow. On
Databricks the registry is Unity Catalog, so the model name has three parts:
catalog.schema.model. Jobs load the model by alias, never by version number, so
promoting a new version needs no code change.
"""
import mlflow
from matplotlib.figure import Figure
from mlflow import MlflowClient
from mlflow.models import infer_signature

from forecasting import model as fm

CHAMPION = "champion"      # the version the scoring job uses
CHALLENGER = "challenger"  # trained and registered, but not good enough to promote


def mae_by_year_figure(results) -> Figure:
    by_year = fm.error_by(results, "fold_year")
    figure = Figure(figsize=(9, 4.5))
    axis = figure.subplots()
    for method in fm.methods_in(results):
        style = "--" if method in fm.BASELINES else "-"
        axis.plot(by_year["fold_year"], by_year[method], style, marker="o", label=method.replace("_", " "))
    axis.set_xlabel("Year the forecasts were made")
    axis.set_ylabel("Mean absolute error (percentage points)")
    axis.set_title("Three-month-ahead forecast error by year, all regions")
    axis.set_xticks(list(by_year["fold_year"]))
    axis.grid(alpha=0.3)
    axis.legend()
    figure.tight_layout()
    return figure


def log_backtest(results, summary, params: dict) -> None:
    """Record a backtest in the active MLflow run: settings, one set of metrics
    per method, the tables behind them and a chart."""
    mlflow.log_params(params)
    for row in summary.to_dict("records"):
        method = row["method"]
        mlflow.log_metric(f"mae_{method}", row["mae"])
        mlflow.log_metric(f"rmse_{method}", row["rmse"])
        mlflow.log_metric(f"bias_{method}", row["bias"])
        mlflow.log_metric(f"mae_excluding_shock_years_{method}", row["mae_excluding_shock_years"])
        mlflow.log_metric(f"improvement_over_persistence_{method}", row["improvement_over_persistence"])
    mlflow.log_text(summary.to_csv(index=False), "backtest/summary.csv")
    mlflow.log_text(fm.error_by(results, "fold_year").to_csv(index=False), "backtest/mae_by_year.csv")
    mlflow.log_text(fm.error_by(results, "geo_name").to_csv(index=False), "backtest/mae_by_region.csv")
    mlflow.log_figure(mae_by_year_figure(results), "backtest/mae_by_year.png")


def log_and_register(model, example, model_name: str) -> str:
    """Log the fitted model in the active run with its input and output schema,
    register it, and return the new version number."""
    signature = infer_signature(example, model.predict(example))
    arguments = {"sk_model": model, "signature": signature, "input_example": example}
    # MLflow 3 names the argument `name`; MLflow 2 called it `artifact_path`.
    arguments["name" if int(mlflow.__version__.split(".")[0]) >= 3 else "artifact_path"] = "model"
    logged = mlflow.sklearn.log_model(**arguments)
    return str(mlflow.register_model(logged.model_uri, model_name).version)


def set_alias(model_name: str, alias: str, version: str, description: str = "") -> None:
    client = MlflowClient()
    client.set_registered_model_alias(model_name, alias, version)
    if description:
        client.update_model_version(model_name, version, description=description)


def version_for(model_name: str, alias: str = CHAMPION):
    """The model version an alias points to, or None if the alias is not set."""
    try:
        return MlflowClient().get_model_version_by_alias(model_name, alias)
    except Exception:
        return None


def load(model_name: str, alias: str = CHAMPION):
    return mlflow.sklearn.load_model(f"models:/{model_name}@{alias}")
