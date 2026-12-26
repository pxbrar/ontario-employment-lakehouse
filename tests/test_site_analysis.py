"""The R analysis of site outcomes, checked from Python.

R writes analysis/output/results.csv and regions.csv. These tests recompute the
same figures with numpy and scipy from the same site file, so two independent
implementations have to agree, and they compare R's regional table with the
table the pipeline builds. R itself runs in GitHub Actions (and can be run with
Rscript); nothing here needs R.
"""
import importlib.util
import pathlib

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = pathlib.Path(__file__).resolve().parents[1]
SITES = ROOT / "analysis" / "data" / "site_performance.csv"
RESULTS = ROOT / "analysis" / "output" / "results.csv"
REGIONS = ROOT / "analysis" / "output" / "regions.csv"

_spec = importlib.util.spec_from_file_location("export_site_table", ROOT / "analysis" / "export_site_table.py")
export = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export)


@pytest.fixture(scope="module")
def r():
    """What R reported, by measure."""
    return pd.read_csv(RESULTS).set_index("measure")["value"]


@pytest.fixture(scope="module")
def used():
    sites = pd.read_csv(SITES)
    return sites[sites["assisted_clients"].notna() & sites["employed_at_exit"].notna()].reset_index(drop=True)


def fit(X, y, n):
    """Binomial regression with a logit link by iteratively reweighted least squares.
    Returns the coefficients, the deviance, the Pearson statistic and the covariance."""
    beta = np.zeros(X.shape[1])
    beta[0] = np.log(y.sum() / (n.sum() - y.sum()))
    for _ in range(50):
        eta = X @ beta
        p = 1 / (1 + np.exp(-eta))
        w = n * p * (1 - p)
        new = np.linalg.solve(X.T @ (X * w[:, None]), X.T @ (w * (eta + (y - n * p) / w)))
        done = np.max(np.abs(new - beta)) < 1e-11
        beta = new
        if done:
            break
    p = 1 / (1 + np.exp(-(X @ beta)))
    with np.errstate(divide="ignore", invalid="ignore"):
        deviance = 2 * np.sum(
            np.where(y > 0, y * np.log(y / (n * p)), 0) + np.where(n > y, (n - y) * np.log((n - y) / (n * (1 - p))), 0)
        )
    pearson = np.sum((y - n * p) ** 2 / (n * p * (1 - p)))
    return beta, deviance, pearson, np.linalg.inv(X.T @ (X * (n * p * (1 - p))[:, None]))


def design(frame, *columns):
    parts = [np.ones((len(frame), 1))]
    for column in columns:
        if column == "log_size":
            parts.append(np.log(frame[["assisted_clients"]].to_numpy(float)))
        elif pd.api.types.is_numeric_dtype(frame[column]):
            parts.append(frame[[column]].to_numpy(float))
        else:
            parts.append(pd.get_dummies(frame[column], drop_first=True).to_numpy(float))
    return np.hstack(parts)


@pytest.fixture(scope="module")
def counts(used):
    return used["employed_at_exit"].to_numpy(float), used["assisted_clients"].to_numpy(float)


# ---------------------------------------------------------------- the data R reads

def test_the_site_file_is_what_the_pipeline_builds(spark, pipeline):
    assert SITES.read_text(encoding="utf-8") == export.site_table(spark), "run: python analysis/export_site_table.py"


def test_which_sites_are_used(r, used):
    sites = pd.read_csv(SITES)
    assert r["sites_in_table"] == len(sites) == 258
    assert r["sites_without_client_count"] == sites["assisted_clients"].isna().sum() == 4
    assert r["sites_without_employed_count"] == 1
    assert r["sites_used"] == len(used) == 253
    assert r["assisted_clients"] == used["assisted_clients"].sum() == 104003
    assert r["employed_at_exit"] == used["employed_at_exit"].sum() == 70940
    assert r["sites_without_social_assistance_share"] == used["social_assistance_share"].isna().sum()


# ---------------------------------------------------------------- 1. spread between sites

def test_spread_between_sites(r, used, counts):
    y, n = counts
    overall = y.sum() / n.sum()
    assert r["overall_rate"] == pytest.approx(overall, rel=1e-5)
    quantiles = np.quantile(y / n, [0.10, 0.25, 0.50, 0.75, 0.90])
    assert [r[f"site_rate_{name}"] for name in ("p10", "p25", "median", "p75", "p90")] == pytest.approx(quantiles, rel=1e-5)

    _beta, _deviance, pearson, _cov = fit(design(used), y, n)
    dispersion = pearson / (len(used) - 1)
    assert r["dispersion"] == pytest.approx(dispersion, rel=1e-5)

    z = (y / n - overall) / np.sqrt(overall * (1 - overall) / n)
    z95, z998 = stats.norm.ppf(0.975), stats.norm.ppf(0.999)
    assert r["outside_95_limits"] == (np.abs(z) > z95).sum() == 86
    assert r["outside_998_limits"] == (np.abs(z) > z998).sum() == 52
    assert r["outside_95_widened"] == (np.abs(z) > z95 * np.sqrt(dispersion)).sum()
    assert r["outside_998_widened"] == (np.abs(z) > z998 * np.sqrt(dispersion)).sum()


# ---------------------------------------------------------------- 2. the regional labour market

def test_the_same_slope_tested_three_ways(r, used, counts):
    y, n = counts
    X = design(used, "region_unemployment_rate")
    beta, _deviance, pearson, cov = fit(X, y, n)
    slope, se = beta[1], np.sqrt(cov[1, 1])
    assert r["unemployment_slope"] == pytest.approx(slope, rel=1e-5)
    assert r["unemployment_odds_ratio"] == pytest.approx(np.exp(slope), rel=1e-5)

    # as if every client were independent
    assert r["p_binomial"] == pytest.approx(2 * stats.norm.sf(abs(slope / se)), rel=1e-3)
    # allowing for the extra spread between sites
    residual_df = len(used) - 2
    quasi_se = se * np.sqrt(pearson / residual_df)
    assert r["p_quasibinomial"] == pytest.approx(2 * stats.t.sf(abs(slope / quasi_se), residual_df), rel=1e-3)

    # shuffling the regional rates among the regions: R and numpy use different
    # random numbers, so the two p-values agree only to within sampling error
    regional = used.groupby("economic_region")["region_unemployment_rate"].first()
    region_of_site = used["economic_region"].map({name: i for i, name in enumerate(regional.index)}).to_numpy()
    rng = np.random.default_rng(2026)
    shuffles = 999
    as_large = sum(
        abs(fit(np.column_stack([np.ones(len(used)), rng.permutation(regional.to_numpy())[region_of_site]]), y, n)[0][1])
        >= abs(slope)
        for _ in range(shuffles)
    )
    assert r["p_shuffle"] == pytest.approx((as_large + 1) / (shuffles + 1), abs=0.06)

    # the order of the three is the point of the analysis
    assert r["p_binomial"] < 0.001 < r["p_quasibinomial"] < r["p_shuffle"]
    assert r["regions"] == len(regional) == 11


def test_rank_correlation_across_regions(r):
    regions = pd.read_csv(REGIONS)
    rank = stats.spearmanr(regions["region_unemployment_rate"], regions["employment_rate_at_exit"])
    assert r["rank_correlation"] == pytest.approx(rank.statistic, abs=1e-5)
    assert r["p_rank"] == pytest.approx(rank.pvalue, abs=0.02)  # R uses an exact method, scipy an approximation


def test_regional_table_matches_the_lakehouse(spark, pipeline):
    """R's table, built from the site file, against gold.region_fiscal_year, built by Spark."""
    gold = (
        spark.read.table("gold.region_fiscal_year")
        .select(
            "economic_region", "sites_with_published_clients", "assisted_clients", "employed_at_exit",
            "employment_rate_at_exit", "region_unemployment_rate",
        )
        .toPandas()
        .sort_values("region_unemployment_rate")
        .reset_index(drop=True)
    )
    from_r = pd.read_csv(REGIONS)
    assert list(from_r["economic_region"]) == list(gold["economic_region"])
    for column in ("sites_with_published_clients", "assisted_clients", "employed_at_exit"):
        assert list(from_r[column]) == [int(v) for v in gold[column]], column
    assert from_r["employment_rate_at_exit"].to_numpy() == pytest.approx(gold["employment_rate_at_exit"].to_numpy(), abs=5e-5)
    assert from_r["region_unemployment_rate"].to_numpy() == pytest.approx(gold["region_unemployment_rate"].to_numpy())
    # and the eleven rows the query in sql/region_outcomes_and_unemployment.sql returned in Databricks
    assert from_r.iloc[0].tolist() == ["Ottawa", 24, 11586, 7753, 0.6692, 4.05]
    assert from_r.iloc[-1].tolist() == ["Windsor-Sarnia", 18, 7055, 4794, 0.6795, 6.23]
    assert from_r.set_index("economic_region").loc["Toronto"].tolist() == [94, 47804, 32069, 0.6712, 5.93]


# ---------------------------------------------------------------- 3. where the differences lie

@pytest.mark.parametrize(
    "name, columns",
    [
        ("size", ["log_size"]),
        ("unemployment", ["region_unemployment_rate"]),
        ("phase", ["est_phase"]),
        ("region", ["economic_region"]),
        ("sector", ["sector"]),
        ("catchment", ["catchment_area"]),
        ("all", ["catchment_area", "sector", "log_size"]),
    ],
)
def test_share_of_variation(r, used, counts, name, columns):
    y, n = counts
    _b, null_deviance, pearson, _c = fit(design(used), y, n)
    X = design(used, *columns)
    _b, deviance, _p, _c = fit(X, y, n)
    assert r[f"share_{name}"] == pytest.approx(1 - deviance / null_deviance, rel=1e-4)
    by_chance = (X.shape[1] - 1) * (pearson / (len(used) - 1)) / null_deviance
    assert r[f"by_chance_{name}"] == pytest.approx(by_chance, rel=1e-4)


def test_the_report_carries_the_figures_r_computed(r):
    report = (ROOT / "docs" / "site-analysis.md").read_text(encoding="utf-8")
    for text in (
        f"{int(r['sites_used'])} sites",
        f"{100 * r['overall_rate']:.1f}% overall",
        f"{r['dispersion']:.1f} times",
        f"| {r['p_shuffle']:.2f} |",
        f"{100 * r['share_region']:.1f}%",
        "no site is named",
    ):
        assert text in report, text
