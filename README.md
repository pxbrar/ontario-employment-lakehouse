# Ontario employment and training lakehouse

A Databricks lakehouse built on two public sources: Employment Service results that Ontario's Ministry of Labour, Immigration, Training and Skills Development publishes for each service delivery site, and Statistics Canada's monthly labour force figures for Ontario's economic regions.

The goal is a pipeline someone could run in production: files land, each layer has rules, a new or corrected file is handled without a rebuild, and every number traces back to the file it came from.

## Status (26 December 2026)

| Stage | What | State |
|---|---|---|
| 1 | Bronze and silver: ingestion, cleaning and data-quality rules | Running in Databricks Free Edition. First full run on 26 December 2026: eight tables, no errors, and the rules flagged the same three defects as the local tests. |
| 2 | Gold: site performance, regional series, regional roll-up and a data dictionary that is also the column comments in Unity Catalog | Running in Databricks. Run on 26 December 2026: twelve tables, no errors, row counts and rule results as the local tests predict. |
| 3 | Regional unemployment forecast: feature table, backtest, MLflow tracking, Unity Catalog registration, batch scoring | Running in Databricks. Run on 26 December 2026: thirteen tables, no errors; the model registered as version 1 with the `champion` alias; 33 forecasts written, matching the local run to two decimals. |
| 4 | Forecast monitoring, dashboard, one scheduled job | Running in Databricks. On 26 December 2026 the job ran its three tasks in order in 3 minutes 10 seconds, monitoring reported `waiting`, and the dashboard was published. The job is scheduled for 09:00 on the 16th of each month, Toronto time. |
| 5 | Statistical analysis in R: is it the local labour market, or the site? | Built and checked. GitHub Actions ran it with R 4.6.2 on 26 December 2026 and produced the report in this repository; every figure is also recomputed in Python, and the regional table matches the lakehouse. |

## How the data flows

```mermaid
flowchart LR
  A[Ontario Data Catalogue<br/>ES outcomes, ES financials] --> V[(landing volume)]
  B[Statistics Canada<br/>table 14-10-0462-01] --> V
  V -- Auto Loader --> BR[bronze<br/>as published, text, append-only]
  BR --> S1[silver.es_site]
  BR --> S2[silver.es_outcome_count]
  BR --> S3[silver.es_funding]
  BR --> S4[silver.lfs_region_month]
  S1 --> G1[gold.site_performance]
  S2 --> G1
  S3 --> G1
  S4 --> G1
  S4 --> G2[gold.region_month]
  G1 --> G3[gold.region_fiscal_year]
  G2 --> G4[gold.region_month_features]
  G4 --> M[forecast model<br/>MLflow, Unity Catalog]
  M --> F[ml.unemployment_forecast]
  F --> C[monitoring<br/>ml.forecast_accuracy, ml.monitoring_runs]
  G2 --> C
  G1 --> D[dashboard]
  F --> D
  C --> D
```

| Table | One row per | Rows |
|---|---|---|
| `silver.es_site` | fiscal year and site | 258 |
| `silver.es_outcome_count` | site, client group, timepoint and outcome | 9,906 |
| `silver.es_funding` | site and budget line with money on it | 765 |
| `silver.lfs_region_month` | month, geography and characteristic | 22,680 |
| `gold.site_performance` | fiscal year and site: clients, outcomes, funding, cost and the regional labour market | 258 |
| `gold.region_month` | month and geography, one column per characteristic | 2,268 |
| `gold.region_fiscal_year` | economic region and fiscal year | 11 |
| `gold.region_month_features` | region and origin month: the model's feature table, with a primary key | 1,947 |
| `gold.data_dictionary` | column of a silver or gold table | 157 |

Across the thirteen tables there are 55 data-quality rules.

The notebooks write five more tables to the `ml` schema, each with table and column comments:

| Table | One row per |
|---|---|
| `ml.forecast_backtest` | region and origin month in the backtest, with every method's forecast and the actual rate (1,276 rows) |
| `ml.forecast_interval_offsets` | model version and region: the offsets that turn a forecast into a range |
| `ml.unemployment_forecast` | region, origin month and model version: the published forecasts (33 rows so far) |
| `ml.forecast_accuracy` | published forecast whose month has since been published |
| `ml.monitoring_runs` | monitoring run, with a status and the reason for it |

## First run in Databricks

The pipeline reads the four landing folders with Auto Loader, writes four bronze streaming tables and builds four silver materialized views.

![Pipeline graph: four landing folders feed four bronze tables, which feed four silver tables](docs/screenshots/pipeline-graph.png)

Row counts and rule results from the pipeline's own Tables panel (the panel rounds large counts):

![Tables panel: eight tables, all succeeded, with expectations met and unmet](docs/screenshots/pipeline-tables.png)

| Table | Rows shown | Rules |
|---|---|---|
| `bronze.es_outcomes_site` | 258 | 2 met |
| `bronze.es_outcomes_site_sa` | 504 | 2 met |
| `bronze.es_financials` | 1.3K | 2 met |
| `bronze.lfs_economic_region` | 402K | 2 met |
| `silver.es_site` | 258 | 9 met, 2 unmet (no financial record; invalid postal code) |
| `silver.es_outcome_count` | 9.9K | 6 met |
| `silver.es_funding` | 765 | 5 met, 1 unmet (allocation with no approved expenditure) |
| `silver.lfs_region_month` | 23K | 6 met |

The unmet rules are warnings on known defects in the published files, listed below. They are the same three the local tests expect.

The queries in [sql/validate_silver_known_defects.sql](sql/validate_silver_known_defects.sql) list the sites behind the two `es_site` warnings: 4 with no financial record and 12 with no valid postal code.

## Second run: gold added, and nothing reloaded

![Pipeline graph with twelve tables: landing folders, bronze, silver and gold](docs/screenshots/pipeline-graph-gold.png)

![Tables panel after the second run: twelve tables succeeded](docs/screenshots/pipeline-tables-gold.png)

Three things this run shows:

- The four bronze tables output nothing. No new file had arrived, so Auto Loader loaded nothing again. That is the incremental load working.
- Three silver tables report "No change" and were not recomputed. `es_site` was rebuilt because its definition changed (it gained `est_phase`).
- The four gold tables match the local tests: 258 sites, 2,268 region-months (shown as 2.3K), 11 regions and 139 dictionary rows, with every gold rule met.

## Third run: the feature table, the model and the first forecasts

![Pipeline graph with thirteen tables: the feature table follows gold.region_month](docs/screenshots/pipeline-graph-features.png)

![Tables panel after the third run: ten of the thirteen tables in view, all succeeded](docs/screenshots/pipeline-tables-features.png)

- `gold.region_month_features` was built with its primary key: 1,947 rows (shown as 1.9K), all five rules met.
- `gold.data_dictionary` grew to 157 rows, because the feature table's columns are documented like every other table's.
- The tables that had not changed were skipped again ("No change").

The training notebook then registered the model in Unity Catalog, and the scoring notebook wrote 33 forecasts: 11 regions, for December 2026, January 2027 and February 2027.

![Scoring output: one forecast per region and origin month](docs/screenshots/forecast-output-regions.png)

![The same rows scrolled right: forecast, range and the no-change baseline](docs/screenshots/forecast-output-values.png)

The fifteen forecasts in view match the local run to two decimals, which is the check that the model trained in the workspace is the model the tests describe.

The backtest as the training notebook reported it in the workspace, in percentage points:

| Method | Mean absolute error | Excluding 2020 and 2021 | Years better than no change |
|---|---|---|---|
| Ridge regression | 0.875 | 0.679 | 7 of 10 |
| Gradient boosting | 0.889 | 0.676 | 7 of 10 |
| No change | 1.034 | 0.806 | - |
| Same change as last year | 1.216 | 0.901 | 6 of 10 |

Ridge and the two baselines are identical to the local run. Gradient boosting differs in the third decimal (0.892 locally), most likely from a different scikit-learn version.

## A finding that changes how the cost figures are read

Cost per assisted client in York, Halton and Stratford-Bruce Peninsula comes to about $400 to $475, against $1,600 to $3,200 everywhere else. Those three areas were in the first phase of Ontario's move to a new employment services model, with their new service system managers selected in April 2022, so the ministry's financial records for 2022-23 appear to cover only part of the year there. Every site carries its rollout phase (`est_phase`) so comparisons can be made within a phase. See [docs/data-profile.md](docs/data-profile.md).

## The forecast

A model forecasts each region's unemployment rate three months ahead. Over ten years of forecasts made the way they would have been at the time, it is 15% better than assuming the rate stays where it is (mean absolute error 0.875 against 1.034 percentage points). In three of those ten years it was no better, and it runs high in the north and in Muskoka-Kawarthas ([sql/forecast_bias_by_region.sql](sql/forecast_bias_by_region.sql)). The full account, including what it cannot do, is in [docs/model.md](docs/model.md).

The model is only promoted if it beats that baseline by a set margin, and the scoring notebook loads it by alias, so a better version replaces it without a code change.

## Watching the forecast

A forecast is only useful while it keeps beating the simplest alternative. After each scoring run, a monitoring notebook compares every forecast whose month has since been published with the actual rate, and reports one status with the reason: `ok`, `waiting`, `too_early`, `review`, `stale_data` or `not_scored`.

It asks for a review when the model has been no better than assuming no change over the last twelve target months, or when fewer than 60% of actual rates fell inside the published ranges. Both rules were replayed over the ten-year backtest before being adopted. The first would have spoken up in 12 of 105 windows, all in 2022 to early 2024, which is when the model's edge did disappear. Today neither fires.

Nothing has matured yet: the first forecasts are for December 2026, so the status is `waiting` until that month is published.

## The job

One job runs the three steps in order: the pipeline, then scoring, then monitoring.

![Job run: refresh_pipeline, score and monitor, each succeeded](docs/screenshots/job-run.png)

The first run, on 26 December 2026, took 3 minutes 10 seconds. No new file had arrived, so the pipeline loaded nothing and scoring wrote the same 33 forecasts over themselves.

It is scheduled for 09:00 on the 16th of each month, Toronto time: the day after the previous month's figures are expected, so a month that has not been loaded is reported as `stale_data` and not missed.

![Trigger: scheduled, cron 0 0 9 16 * ?, America/Toronto](docs/screenshots/job-schedule.png)

The definition exported from the workspace is in [jobs/employment_lakehouse_monthly.yml](jobs/employment_lakehouse_monthly.yml), with the user folder and pipeline ID replaced by placeholders. On Free Edition the monthly file is uploaded to the landing volume by hand, because outbound network access is restricted.

## The dashboard

`dashboards/employment_lakehouse.lvdash.json` is an AI/BI dashboard with three pages. It is generated from SQL files that the tests run, so a renamed column fails a test before it breaks a chart. Two of its charts run directly on queries that were written and run by hand in the workspace: [cost per client](sql/cost_per_client_by_catchment_area.sql) and [forecast bias by region](sql/forecast_bias_by_region.sql). The screenshots were taken in the workspace on 26 December 2026.

**Employment Service 2022-23.**

![Dashboard page 1: 104,030 assisted clients, 70,940 employed at exit, 206.9 million dollars of approved expenditure](docs/screenshots/dashboard-employment-service.png)

The three short blue bars are York, Halton and Stratford-Bruce Peninsula, the finding described above.

![Dashboard page 1: cost per assisted client by catchment area, coloured by rollout phase](docs/screenshots/dashboard-cost-per-client.png)

**Labour market and forecast.**

![Dashboard page 2: unemployment rate by economic region over five years](docs/screenshots/dashboard-labour-market.png)

![Dashboard page 2: forecast change by region and the forecasts waiting for their actual figure](docs/screenshots/dashboard-forecasts.png)

**Forecast quality.**

![Dashboard page 3: latest monitoring run with status waiting, 33 forecasts waiting, none checked yet](docs/screenshots/dashboard-forecast-quality.png)

![Dashboard page 3: average miss by year in the backtest for the two models and the two baselines](docs/screenshots/dashboard-backtest.png)

![Dashboard page 3: average forecast error by region since 2023, high in Muskoka-Kawarthas, the Northwest and the Northeast](docs/screenshots/dashboard-bias-by-region.png)

## Is it the local labour market, or the site?

Sites differ in the share of clients employed when their service plan closes. [docs/site-analysis.md](docs/site-analysis.md) asks whether those differences are more than chance, and whether they just reflect the regional labour market. It is base R, and the page is generated by `analysis/site_outcomes.R`.

- **Sites differ far more than chance.** 86 of 253 sites fall outside limits that should hold all but about 13. Measured as variance, the spread is 7.9 times what chance alone would give.
- **The regional labour market does not explain it.** Employment at exit runs from 65.6% to 71.2% across the eleven regions, whatever the unemployment rate.
- **How the test is set up decides the answer.** The same slope has a p-value below 0.001 when every client is treated as independent, 0.06 when 253 sites are treated as 253 labour markets, and 0.44 when the test respects that unemployment is measured for eleven regions. Only the last matches how the data was produced.
- **Most of the difference is between sites in the same place.** Region goes with 5.8% of the variation, barely more than an arbitrary split into eleven groups would. Catchment area, kind of organization and size together leave 72.8% unaccounted for.

![Funnel plot: employed at exit against site size, with 95% limits](analysis/output/funnel.png)

No site is named, and none of this is an assessment of a service provider. The published data says nothing about who each site serves.

R does not run on Databricks Free Edition, so the script reads a copy of `gold.site_performance` exported by the pipeline code. Three checks tie it back to the lakehouse: a test fails if that copy is not what the pipeline builds, R's regional table is compared with `gold.region_fiscal_year`, and the same eleven rows came back from [a query run in the workspace](sql/region_outcomes_and_unemployment.sql).

## What the rules catch today

The published files are not clean, and the rules count exactly what the profile found:

- 4 sites have outcomes but no financial record
- 12 sites have a postal code missing its first letter
- 12 site budget lines have an allocation and no approved expenditure

Other defects are fixed in silver and covered by tests: two spellings of the fiscal year, column names that differ from the dictionary, accents lost from French names, and stray characters on addresses. See [docs/data-profile.md](docs/data-profile.md).

Suppressed counts stay suppressed. The ministry hides counts of 5 or less; silver keeps them NULL with the reason, and a rule stops the pipeline if a file ever publishes one. See [docs/decisions.md](docs/decisions.md).

## Layout

```
employment_lakehouse_pipeline/   the pipeline root folder, named after the pipeline
  transformations/   bronze.py, silver.py, gold.py: tables, inputs and rules (Lakeflow pipeline source)
  utilities/         the logic, as plain functions; rules.py; reference.py; dictionary.py
forecasting/         the forecast model, MLflow tracking, monitoring checks and table documentation, as plain Python
ml/                  notebooks: train and register, score, monitor
analysis/            the R analysis of site outcomes: the script, the table it reads and what it writes
dashboards/          dashboard datasets as SQL, the script that builds the dashboard file, and the file
jobs/                the scheduled job, as exported from the workspace
setup/               notebook that creates the schemas, volume and folders
sql/                 validation queries run in the Databricks SQL editor
tests/               unit tests, and runners that execute the pipeline files and the notebooks locally
data/sample/         the published files, so the tests run anywhere
docs/                data profile, decisions, model card and screenshots from the workspace
```

## Run the tests

Needs Python 3.10 or later and Java 17.

```
pip install -r requirements-dev.txt
python -m pytest -q
```

The tests run the real pipeline files, the real notebooks and every dashboard query end to end on the published data, with local stand-ins for Auto Loader, Unity Catalog and the model registry, and compare the results with figures worked out separately. They also recompute the R analysis in Python.

The R script needs only base R: `Rscript analysis/site_outcomes.R`. A second GitHub Actions job runs it on every push and fails if the report in the repository is not what R produces. They cannot check Databricks' own behaviour (Auto Loader's file tracking, rescue mode, how expectations are applied, the Unity Catalog registry, how a dashboard is drawn); that is checked by running in the workspace.

## Run it in Databricks

Free Edition is enough. Create a catalog named `employment_lakehouse`, clone this repository as a Git folder, run `setup/00_create_schemas_and_volume`, upload the files, then create an ETL pipeline named `employment_lakehouse_pipeline` with `employment_lakehouse_pipeline/` as its root folder, `employment_lakehouse_pipeline/transformations` as its source code path and `employment_lakehouse` as its default catalog.

After the pipeline has run, run the notebooks in `ml/` in order on serverless compute: `01_train_and_register`, `02_score`, `03_monitor`. The dashboard in `dashboards/` opens from the Git folder once those have written their tables. The job is three tasks, set up as in `jobs/employment_lakehouse_monthly.yml`.

## How it was built

I planned this project with an AI coding assistant (Claude) and approved the design and each change to it. The pipeline code, the forecast model, the monitoring, the dashboard definition, the R analysis, the rules and the tests were written by the assistant. I set up the Databricks workspace (catalog, schemas and landing volume), loaded the source files, configured the pipeline against this repository, ran it and the notebooks, checked the results with the queries in `sql/`, built and scheduled the job, and published the dashboard.

## Sources

- Employment Service (ES) Client Outcomes with Social Assistance Client Subsets (2022-23), and Employment Service program financials, 2022-23, Ontario Data Catalogue. Contains information licensed under the Open Government Licence - Ontario.
- Adapted from Statistics Canada, Table 14-10-0462-01. This does not constitute an endorsement by Statistics Canada of this product.
