# Data profile

Profiled 25 December 2026 from the files as downloaded. Nothing here has been cleaned; these are the facts the bronze and silver rules are written against.

## Files received

| File (project name) | Source | Rows | Grain |
|---|---|---|---|
| `outcomes/es_client_outcomes_table1_2022_23.csv` | Ontario Data Catalogue, MLITSD | 258 | one row per service delivery site |
| `outcomes/es_client_outcomes_table2_sa_2022_23.csv` | Ontario Data Catalogue, MLITSD | 504 | site x social assistance type (OW, ODSP) |
| `outcomes/es_client_outcomes_technical_dictionary.csv` | same | 20 | one row per variable |
| `financials/es_financials_2022_23.csv` | same | 1,270 | site x budget line (254 sites x 5 lines) |
| `financials/es_financials_technical_dictionary.csv` | same | 16 | one row per variable |
| `docs/es_financials_contextual_documentation_2022_23.docx` | same | - | narrative |
| `statcan/14100462.csv` | Statistics Canada table 14-10-0462-01 | 402,192 | month x geography x characteristic x statistic |
| `statcan/14100462_MetaData.csv` | same | - | dimension members, notes, symbol legend |

The contextual documentation for both datasets was read as well and is quoted where it settles a question.

## Client outcomes, Table 1

- 258 sites, `sds_id` unique, 15 catchment areas, one fiscal year (`FY202223`), one program (`ES`).
- Sectors: Not For Profit Agency 157, College 53, Private for Profit 26, School Board 13, Municipal Government 7, Indian Band 2.
- Every count column is text because of two suppression markers:
  - `x` appears 357 times and `SP` 158 times across the 13 count columns.
  - The smallest published non-zero count anywhere is 6. The documentation confirms the rule: values of 5 or less are published as `x`, and where only one value in a row or column is suppressed, the next-smallest value above zero is published as `SP` so the first cannot be worked out.
  - `out_3_sum_oth` is suppressed at 125 of 258 sites; `out_exit_null` is never suppressed and is 0 everywhere.
- Row identity holds wherever it can be tested: the six exit outcomes sum to `num_assist` in 165 of 165 fully numeric rows, and the six three-month outcomes sum to `num_assist` in 109 of 109.
- Follow-up coverage is low: null plus unknown at three months is at least 49.8% of assisted clients province-wide (51,854 of 104,030, counting numeric cells only), and 41% to 60% in every catchment area with more than one site. A three-month employment rate over all assisted clients would mostly measure missing follow-up.
- Provincial totals from numeric cells: 104,030 assisted clients, 70,940 employed at exit.
- Four sites publish `x` for `num_assist`: three in Peel (3001E, 4014A, 4042D) and 4273C in Cambridge.
- Peel, Hamilton-Niagara Peninsula and Muskoka-Kawarthas have 3, 1 and 1 sites. The documentation says Employment Services Transformation was being phased in by catchment area and that providers who delivered in-scope programs in 2022-23 are included; it does not name the areas, so the low counts are recorded here and not explained.
- A count is a closed service plan, not a person: someone with two plans closed in the year is counted twice.
- The 'Null' columns hold clients with no recorded outcome, including those the provider could not reach.

## Client outcomes, Table 2

- 504 rows for 255 sites: 249 sites have both OW and ODSP rows, 6 have one.
- All 255 sites are in Table 1; 3 Table 1 sites are missing here.
- Suppression is far heavier than Table 1 (for example `out_3_unemp` is `x` in 290 of 504 rows).
- Where every row for a site is numeric (206 sites), social assistance clients are 4.5% to 69% of assisted clients, median 19%, and never exceed the Table 1 total.
- The documentation notes that about 51% of ES clients did not report a source of income in 2022-23, so these shares are lower bounds.

## Financials

- Long format: 254 sites x 5 budget lines. `Field Support` is populated for 2 sites and `Other Funding 5` for 1; the rest are blank, not zero.
- Totals: $214,511,987 allocated, $206,937,378 approved expenditure (96.5%). No site exceeds its allocation.
- `SP_ID` equals the first four characters of `SDS_ID` on every row. 136 providers, 1 to 11 sites each.
- The documentation says the two flow-through lines are funded at $190 and $10 per target client. Both lines give the same target (within half a client) at 228 of 254 sites; at the other 26 the lines were set separately, and (sum of both) / 200 is a whole number at 21 of them. Against that implied target, the median site served 75% and 24% of sites met or beat it. The top values (above 4x) say the implied target is not reliable at small sites, so it is carried with a flag and never called the contracted target.

## Joining outcomes to financials

- Join key `sds_id` = `SDS_ID`. 254 of 258 outcome sites match; all 254 financial sites match.
- Unmatched outcome sites: 3001E, 4014A, 4042D (Peel) and 4273C (Cambridge), the same four with suppressed client counts.
- Catchment area labels agree on all 254 matched sites.

## Defects in the published files

| # | Defect | Where | Count |
|---|---|---|---|
| 1 | Column names differ from the dictionary: `sds_sec` vs `sds_sector`; `FISCAL_YEAR_CODE`, `POSTAL_CODE`, `ORIGINAL_ALLOCATION_DOLLARS`, `MINSTRY_APPROVED_EXPENDITURES_DOLLARS` vs `FISCAL_YEAR`, `POSTAL`, `ORIGINAL_ALLOCATION`, `APPR_EXP` | both datasets | 5 columns |
| 2 | Misspelled column name `MINSTRY_...` | financials | 1 |
| 3 | Fiscal year written two ways: `FY202223` and `2022-2023` | across datasets | all rows |
| 4 | Accented letters and dashes lost: `La CitA`, `La ClA de laemploi`, `Greater Toronto a Pickering`, `COLLGE BORAL` | site and provider names | 5 site names, several provider names |
| 5 | `a` plus a non-breaking space appended to street addresses | financials `ADDRESS` | 24 distinct values |
| 6 | Leading space in `CITY` | financials | 1,270 of 1,270 rows |
| 7 | Postal code missing its first character and holding a space (`6K 3W6`) | financials | 60 rows, 12 sites |
| 8 | Double spaces inside site names | outcomes | 20 sites |
| 9 | Dictionary says `num_assist` is "at the provincial level"; it is per site | outcomes dictionary | 1 |
| 10 | Financials dictionary example is from 2018-2019 | financials dictionary | 1 |
| 11 | One local office written two ways: `Toronto South` and `Toronto South Office` | financials | 26 names for 25 offices |
| 12 | Allocation with no approved expenditure recorded | financials | 12 site-lines |

## Labour force table (14-10-0462-01)

- Three-month moving average, not seasonally adjusted. March 2011 to November 2026, 189 months, 76 geographies.
- Ontario subset: the province plus 11 economic regions, 63,504 rows. 10 characteristics x 3 statistics (estimate, standard error of estimate, standard error of year-over-year change). Population has an estimate only.
- No missing estimates. The only status flag is `..` on 1,296 rows, which matches the standard error of year-over-year change being unavailable for the first 12 months (12 geographies x 9 characteristics x 12 months).
- Unemployment rate by region: no gaps; standard error of the estimate averages 0.34 points in Toronto and 1.28 in Muskoka-Kawarthas.
- Baselines for the unemployment rate, all 11 regions, whole history:

| Horizon | Persistence (last value) MAE | Same month last year MAE |
|---|---|---|
| 1 month ahead | 0.44 | 1.25 |
| 3 months ahead | 0.97 | 1.25 |

  One month ahead, persistence is already inside the survey's own standard error in most regions, because consecutive values share two of their three months. Three months ahead is the first value that shares none.

## Mapping catchment areas to economic regions

- 15 ministry catchment areas, 11 Statistics Canada economic regions.
- Eleven catchment areas carry the name of an economic region.
- The other four (Durham, York, Halton and Peel) sit inside the Toronto economic region, with one exception: Statistics Canada places Burlington in Hamilton-Niagara Peninsula. Three Halton sites are in Burlington (3086A, 4150C, 4159B), so the mapping is by catchment area with a city-level override.
- Fiscal 2022-23 unemployment rate per region is the mean of the four non-overlapping windows ending June, September, December 2022 and March 2023.
