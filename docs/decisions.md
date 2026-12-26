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

## Planned, not built yet

- **Monitoring.** Score each forecast against the figure that is later published, by region, and compare with the baseline and the survey's standard error.
- **One scheduled job.** Pipeline, then scoring, then monitoring.
- **Statistical analysis in R** on the site table.
