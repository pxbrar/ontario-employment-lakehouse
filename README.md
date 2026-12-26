# Ontario employment and training lakehouse

A Databricks lakehouse built on two public sources: Employment Service results that Ontario's Ministry of Labour, Immigration, Training and Skills Development publishes for each service delivery site, and Statistics Canada's monthly labour force figures for Ontario's economic regions.

The goal is a pipeline someone could run in production: files land, each layer has rules, a new or corrected file is handled without a rebuild, and every number traces back to the file it came from.

## Status (26 December 2026)

| Stage | What | State |
|---|---|---|
| 1 | Bronze and silver: ingestion, cleaning and data-quality rules | Running in Databricks Free Edition. First full run on 26 December 2026: eight tables, no errors, and the rules flagged the same three defects as the local tests. |
| 2 | Gold: site performance, regional series, regional roll-up and a data dictionary that is also the column comments in Unity Catalog | Running in Databricks. Run on 26 December 2026: twelve tables, no errors, row counts and rule results as the local tests predict. |
| 3 | Regional unemployment forecast: feature table, backtest, MLflow tracking, Unity Catalog registration, batch scoring | Code written and tested locally, including the notebooks. Not yet run in Databricks. |
| 4 | Scoring, forecast monitoring, dashboard, scheduled job | Planned |
| 5 | Statistical analysis in R | Planned |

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

## A finding that changes how the cost figures are read

Cost per assisted client in York, Halton and Stratford-Bruce Peninsula comes to about $400 to $475, against $1,600 to $3,200 everywhere else. Those three areas were in the first phase of Ontario's move to a new employment services model, with their new service system managers selected in April 2022, so the ministry's financial records for 2022-23 appear to cover only part of the year there. Every site carries its rollout phase (`est_phase`) so comparisons can be made within a phase. See [docs/data-profile.md](docs/data-profile.md).

## The forecast

A model forecasts each region's unemployment rate three months ahead. Over ten years of forecasts made the way they would have been at the time, it is 15% better than assuming the rate stays where it is (mean absolute error 0.875 against 1.034 percentage points). In three of those ten years it was no better, and it runs high in the north. The full account, including what it cannot do, is in [docs/model.md](docs/model.md).

The model is only promoted if it beats that baseline by a set margin, and the scoring notebook loads it by alias, so a better version replaces it without a code change.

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
forecasting/         the forecast model, MLflow tracking and table documentation, as plain Python
ml/                  notebooks: train and register, score
setup/               notebook that creates the schemas, volume and folders
sql/                 validation queries run in the Databricks SQL editor
tests/               unit tests, and runners that execute the pipeline files and the notebooks locally
data/sample/         the published files, so the tests run anywhere
docs/                data profile, decisions, model card and screenshots of the pipeline runs
```

## Run the tests

Needs Python 3.10 or later and Java 17.

```
pip install -r requirements-dev.txt
python -m pytest -q
```

The tests run the real pipeline files and the real notebooks end to end on the published data, with local stand-ins for Auto Loader, Unity Catalog and the model registry, and compare the results with figures worked out separately. They cannot check Databricks' own behaviour (Auto Loader's file tracking, rescue mode, how expectations are applied, the Unity Catalog registry); that is checked by running in the workspace.

## Run it in Databricks

Free Edition is enough. Create a catalog named `employment_lakehouse`, clone this repository as a Git folder, run `setup/00_create_schemas_and_volume`, upload the files, then create an ETL pipeline named `employment_lakehouse_pipeline` with `employment_lakehouse_pipeline/` as its root folder, `employment_lakehouse_pipeline/transformations` as its source code path and `employment_lakehouse` as its default catalog.

## How it was built

I planned this project with an AI coding assistant (Claude) and approved the design and each change to it. The pipeline code, rules and tests were written by the assistant. I set up the Databricks workspace (catalog, schemas and landing volume), loaded the source files, configured the pipeline against this repository, ran it, and checked the results with the queries in `sql/`.

## Sources

- Employment Service (ES) Client Outcomes with Social Assistance Client Subsets (2022-23), and Employment Service program financials, 2022-23, Ontario Data Catalogue. Contains information licensed under the Open Government Licence - Ontario.
- Adapted from Statistics Canada, Table 14-10-0462-01. This does not constitute an endorsement by Statistics Canada of this product.
