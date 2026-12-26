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

## Rollout phases and what they do to the 2022-23 numbers

Found on 26 December 2026 while checking the gold tables. Cost per assisted client by catchment area (approved expenditure over assisted clients, sites with both):

| Catchment area | Rollout phase | Sites | Cost per assisted client | Median implied-target attainment |
|---|---|---|---|---|
| York | Phase 1 | 11 | $398 | 3.19 |
| Halton | Phase 1 | 8 | $468 | 2.41 |
| Stratford-Bruce Peninsula | Phase 1 | 11 | $473 | 2.77 |
| Hamilton-Niagara Peninsula | Prototype | 1 | $1,593 | 1.04 |
| Kitchener-Waterloo-Barrie | Phase 2 | 30 | $2,087 | 0.55 |
| Toronto | Phase 3 | 64 | $2,132 | 0.77 |
| Ottawa | Phase 2 | 24 | $2,195 | 0.68 |
| London | Phase 2 | 18 | $2,248 | 0.57 |
| Kingston-Pembroke | Phase 1 | 16 | $2,250 | 0.82 |
| Durham | Phase 2 | 14 | $2,252 | 0.60 |
| Windsor-Sarnia | Phase 2 | 18 | $2,371 | 0.51 |
| Northeast | Phase 3 | 28 | $2,459 | 0.81 |
| Muskoka-Kawarthas | Prototype | 1 | $2,497 | 0.76 |
| Northwest | Phase 3 | 11 | $3,198 | 0.62 |

Three areas stand apart: about a fifth of the cost per client, and two to three times as many clients as their funding implies.

What the ministry has published about the rollout (Employment Ontario Partners' Gateway):

- Peel, Hamilton-Niagara and Muskoka-Kawarthas were the prototype areas and were already under the new model. That accounts for their five sites in this dataset.
- Phase 1 was York, Halton, Stratford-Bruce Peninsula and Kingston-Pembroke, with service system manager agreements to be finalized by April 2022.
- Stratford-Bruce Peninsula's planning and transition period ran April 2022 to March 2023. Kingston-Pembroke's manager was announced in September 2022 and its period ran to September 2023.
- Phase 2 was Durham, London, Windsor-Sarnia, Kitchener-Waterloo-Barrie and Ottawa (managers selected February 2023). Phase 3 was Toronto, Northeast and Northwest.
- The ministry's own description of the catchment areas says the Toronto economic region takes in Toronto, Peel, Halton, York and Durham, which is the mapping used here.

Reading: the three low-cost areas are the Phase 1 areas whose managers were in place from the start of the fiscal year, and Kingston-Pembroke, whose manager came later, looks like everywhere else. That fits the financial dataset holding only the part of the year before agreements moved to the new managers, while the outcome dataset counts every plan closed in the year. The dataset's documentation does not say this, so it is recorded as the likely explanation, not a confirmed one.

Consequence: cost per client and implied-target attainment are not comparable between those three areas and the rest. Every site carries `est_phase`, and a test pins the pattern so a change in a later year is noticed.

Sources:

- Province-wide rollout table: https://eopg.labour.gov.on.ca/?p=4955
- 2022-23 business planning memo, 16 December 2021: https://eopg.labour.gov.on.ca/wp-content/uploads/2025/01/eo-memo-2022-2023-business-planning-en.pdf
- Selection of Phase 2 service system managers, 9 February 2023: https://eopg.labour.gov.on.ca/wp-content/uploads/2025/01/est-adm-memo-eo-network-phase-2-ssm-selection-en.pdf
- Phase 3 questions and answers: https://www.tcu.gov.on.ca/eng/eopg/publications/est-qs-as-request-for-qualification-phase-3-en.pdf

## Other facts found while building gold

- Two sites have an allocation and no approved expenditure on any budget line: 4110A (Sioux Lookout) and 4332A (Kettle and Stony Point). Their cost and spend figures are NULL.
- The implied client target is available for 228 sites, withheld for 26 where the two funding lines disagree, and not applicable for the 4 with no financial record.
- 253 of 258 sites have an employment rate at exit. The other five had the assisted count or the employed count suppressed.
