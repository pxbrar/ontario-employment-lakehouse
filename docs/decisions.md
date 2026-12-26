# Decisions

Short record of the choices that shape the pipeline and why each was made.

## 1. Bronze keeps every value as text

The outcome tables mix numbers with the markers `x` and `SP` in the same columns. Typing them on the way in would either fail the load or silently turn markers into NULL and lose the reason. Bronze stores the published text; silver does the typing, where a bad value can be counted by a rule.

## 2. A suppressed count is NULL with a reason, never zero and never estimated

The ministry suppresses counts of 5 or less (`x`) and, where only one cell in a row or column is suppressed, the next-smallest (`SP`). Silver keeps `client_count` NULL and records `suppression` as `primary` or `secondary`.

Because the six outcomes in a row add up to the assisted total, a single suppressed cell could sometimes be narrowed to a small range. This project does not do that. The suppression exists to protect people under FIPPA, and working around it would defeat the purpose. Rates are calculated only where numerator and denominator are both published.

## 3. A published count of 1 to 5 stops the pipeline

`no_small_counts_published` is a fail rule. If a future file leaks a small count, nothing downstream should be built on it until someone has looked.

## 4. Auto Loader runs in rescue mode

The column list is fixed at the first file. If next year's file renames or adds a column, its values land in `_rescued_data` and the `no_unexpected_columns` rule counts them. The published files already disagree with their own dictionaries on five column names, so a rename is a realistic risk.

## 5. Newest file wins; bronze keeps the history

Bronze is append-only. Silver reads the rows from the most recent file: per fiscal year for the Employment Service files (a corrected file replaces the whole year, including sites that were withdrawn), and per month, geography, characteristic and statistic for the labour force table (each monthly extract repeats and can revise the whole history).

## 6. Logic in `utilities/`, wiring in `transformations/`

The transformation files only declare tables, their inputs and their rules. The logic is in plain functions that take and return DataFrames, so the same code runs in the Lakeflow pipeline and in the local tests. `tests/local_pipeline.py` executes the real transformation files with stand-ins for Auto Loader and Unity Catalog.

## 7. Casts are written for ANSI mode

Databricks serverless compute runs with ANSI SQL on, where a bad cast is an error. Every cast here is guarded by a pattern check, so an unexpected value becomes NULL and is counted by a rule.

## 8. Catchment areas map to economic regions by name, with one override

The ministry reports by 15 catchment areas; Statistics Canada reports by 11 economic regions. Eleven names match. Durham, York, Halton and Peel sit inside the Toronto economic region. The exception is Burlington, which Statistics Canada places in Hamilton-Niagara Peninsula; three Halton sites are there, so the mapping uses the site's city first and the catchment area second, and records which one it used.

## 9. Hand corrections are keyed by ID and kept in one file

Five site names and four provider names lost accented letters or dashes in the published files. They are restored in `utilities/reference.py`, keyed by site or provider ID.

## 10. An invalid postal code becomes NULL

Twelve sites were published without the first letter of the postal code. The letter could be guessed from the city, but a guess stored as data looks the same as a fact. The value is NULL and the `valid_postal_code` rule counts it.

## 11. How much is recomputed is left to Databricks, and checked

On the first run every materialized view was a "Full recompute". On the second run, with no new files, the bronze tables loaded nothing, three silver views reported "No change" and were skipped, and only the views whose definition had changed were rebuilt. When new data does arrive, picking the newest file per key (decision 5) is a window over the bronze table, so those views will recompute in full. At this size (the largest bronze table is about 400,000 rows and a refresh takes seconds) that is the simpler and safer choice. If the tables grew, the first change would be to apply the newest-file rule with a change-data-capture flow in the pipeline instead of a window.

## 12. The data dictionary is code, and it is the table schema

`utilities/dictionary.py` lists every silver and gold column once, with its type and meaning. Each table declares that list as its schema, so the descriptions become column comments in Unity Catalog; the same list fills `gold.data_dictionary`; and a test fails if a table gains, loses or retypes a column without the dictionary changing. A dictionary kept in a separate document goes stale the first time someone adds a column.

## 13. The three-month employment rate is measured over clients with a known outcome

About half of assisted clients have no recorded or known outcome at three months. Dividing by all assisted clients would mostly measure follow-up effort, so `employment_rate_at_3_months` divides by clients with a known outcome and `follow_up_rate_at_3_months` is published beside it. A site with a high rate and low follow-up should be read with care.

## 14. The implied client target is derived, flagged and never called the contracted target

The funding documentation gives per-client rates for the two flow-through budget lines ($190 and $10), so a target can be worked back from the allocation. It is only given where both lines produce the same number (228 of 254 sites); where they disagree it is NULL with the reason in `implied_target_basis`.

## 15. Every site carries its rollout phase

`est_phase` comes from the ministry's published rollout table. It is there because the 2022-23 financial records for three Phase 1 areas appear to cover only part of the year (see the data profile), which makes cost comparisons across phases misleading.

## 16. An annual regional rate needs all four quarters

The labour force figures are three-month moving averages, so the windows ending in June, September, December and March cover a fiscal year exactly once. The annual figure is their mean and is NULL if any of the four is missing, so a partial year never passes as a full one.

## 17. The pipeline folder is named after the pipeline

The Lakeflow editor renamed the root folder to match when the pipeline was renamed in the workspace. That left the workspace copy permanently different from the repository, and the next pull that touched those files stopped on delete-versus-modify conflicts. The repository now uses the same name, `employment_lakehouse_pipeline/`, so the Git folder in Databricks carries no local changes and a pull is always a fast-forward.

## 18. The forecast is three months ahead

The labour force figures are three-month moving averages, so next month's value shares two of its three months with this month's. Repeating the last value is off by 0.44 points one month ahead, about the survey's own standard error, and by about 1.0 point three months ahead. Three months is the first horizon where there is something to forecast.

## 19. A model is promoted by rule, and used by alias

The training notebook registers the best candidate every time, so there is a record. It only gets the `champion` alias if it beats the no-change baseline by 5% with and without the pandemic years. The scoring notebook loads `champion` and stops if there is none. Nobody edits a version number to release a model, and a model that does not beat the baseline cannot reach production by accident.

## 20. Model code is a package; notebooks are thin

`forecasting/` is plain pandas and scikit-learn with no Spark or MLflow in the modelling code. The notebooks read tables, call it and write tables. That is what lets the tests run the notebooks themselves outside Databricks.

## 21. Forecast ranges come from past misses

Each region's range is the 10th to 90th percentile of how far actual rates landed from the forecast in the backtest. It is not a statistical model of uncertainty, but it is honest about regions where the model is biased or the data is noisy, and it is easy to explain.

## 22. The feature table has a primary key

`gold.region_month_features` declares a primary key on region and month, with month as the time-series column. In Unity Catalog that makes it a feature table, and the key is checked locally as well: complete and unique.

## 23. Forecasts are served from a table, not an endpoint

Eleven regions are forecast once a month. A batch job writes them to `ml.unemployment_forecast` and the dashboard reads the table. A model serving endpoint would add a running service, and cost, to answer a question that changes twelve times a year.

## 24. Monitoring gives one status and a sentence, and the rules were tested on history first

The monitoring run compares every matured forecast with the published rate and with the no-change baseline, then reports one of six statuses with the reason. The two rules that ask for a review (no better than no change over twelve target months; fewer than 60% of actual rates inside the ranges) were replayed over the ten-year backtest before being adopted. The first would have fired in 12 of 105 windows, all in 2022 to early 2024 when the model's edge had gone; the second only while the pandemic was in the window. A six-month window fired almost twice as often and was rejected. See the model card.

## 25. Monitoring asks a person; it does not retrain

A `review` status means someone should retrain and look at the result. The promotion rule (decision 19) already stops a weak model from becoming champion, so the two together are the control: a rule to raise the question, a rule to accept the answer, and a person in between.

## 26. The accuracy table is rebuilt on every run; the run table is a history

`ml.forecast_accuracy` is derived entirely from the forecasts and the published figures, so it is rebuilt each time and picks up Statistics Canada's revisions. `ml.monitoring_runs` gains one row per run, so the status can be followed over time.

## 27. "Late" is judged against the publication calendar

Statistics Canada releases a month's Labour Force Survey early in the following month. From the 15th, the monitoring run expects the previous month to be loaded and reports `stale_data` if it is not. A scheduled run is what makes this work: a job that only ran when a file arrived could never notice that one had not.

## 28. The dashboard is code

Each dashboard dataset is a SQL file, the layout is a list in `dashboards/build_dashboard.py`, and the file Databricks reads is generated from the two. A test runs every query on the tables the local pipeline builds, checks that each chart only uses columns its query returns, and fails if the generated file is out of date. One chart is built directly on a query in `sql/` that was written and run by hand in the workspace.

## 29. One job, three tasks, monthly

Pipeline, then scoring, then monitoring, on the 16th of each month: the day after the previous month is expected. Training is not in the job. Retraining is a decision (decision 25), and the scoring notebook picks up a new champion by alias when there is one.

On Free Edition, outbound network access is limited to a short list of trusted domains, so the monthly file from Statistics Canada is uploaded to the landing volume by hand. With network access, a first task would download it.

## 30. The R analysis is base R, and its report is generated

`analysis/site_outcomes.R` uses no packages, so it runs anywhere R does with nothing to install. It writes its own report, and each conclusion is guarded: if new data stopped supporting a sentence, the script would fail instead of printing it. A GitHub Actions job runs it on every push and fails if the report in the repository differs from what R produces. The main figures are recomputed in Python with a separately written regression, so two implementations have to agree.

R does not run on Databricks Free Edition. The script reads a copy of `gold.site_performance` exported by the pipeline code; a test fails if the copy drifts from the pipeline, and R's regional table is checked against `gold.region_fiscal_year`.

## 31. A regional factor is tested on regions

Unemployment is measured for eleven economic regions, so 253 sites carry only eleven distinct values of it. A site-level regression treats them as 253 pieces of evidence and reports a p-value below 0.001 for an effect that eleven regions cannot support. The analysis reports that result beside a shuffle test that reassigns the eleven regional rates among the regions (p = 0.44), and draws its conclusion from the second.

## 32. Sites are compared with limits that match the spread, and none is named

Sites differ far more than binomial chance allows, so limits built on chance alone would flag a third of them. The analysis widens the limits by the dispersion actually seen, which leaves a short list for a closer look. It names no site: the published data says nothing about who each site serves, so a low rate is not evidence of poor performance.
