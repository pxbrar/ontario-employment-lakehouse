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

## 11. Silver views recompute in full on each run

Databricks reports the four silver materialized views as "Full recompute" rather than incremental. That follows from decision 5: picking the newest file per key is a window over the whole bronze table. At this size (the largest bronze table is about 400,000 rows and a refresh takes seconds) a full recompute is the simpler and safer choice. If the tables grew, the first change would be to apply the newest-file rule with a change-data-capture flow in the pipeline instead of a window.

## Planned, not built yet

- **Forecast three months ahead.** The labour force figures are three-month moving averages, so next month's value shares two of its three months with this month's. Repeating the last value is off by 0.44 points one month ahead, about the survey's own standard error, and by 0.97 points three months ahead.
- **Implied client target.** The funding documentation gives per-client rates for the two flow-through budget lines, so a site's target can be worked back from its allocation. The two lines agree at 228 of 254 sites. It will be carried with a flag and never called the contracted target.
