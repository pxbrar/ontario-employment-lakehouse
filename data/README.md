# Data

Everything in `sample/` is public data, copied here so the tests can run anywhere.
The folders mirror the landing volume in Databricks.

| Folder | File | Publisher | What it is |
|---|---|---|---|
| `es_outcomes_table1` | `es_client_outcomes_table1_2022_23.csv` | Ontario Ministry of Labour, Immigration, Training and Skills Development | Employment Service client outcomes by service delivery site, 2022-23. As published. |
| `es_outcomes_table2` | `es_client_outcomes_table2_sa_2022_23.csv` | same | The same outcomes for clients who reported Ontario Works or ODSP as their income source. As published. |
| `es_financials` | `es_financials_2022_23.csv` | same | Allocation and ministry-approved expenditure by site and budget line, 2022-23. As published. |
| `lfs_economic_region` | `14100462_ontario_sample.csv.gz` | Statistics Canada | A subset of table 14-10-0462-01: every Ontario row, plus Canada and Montréal so the tests can prove the province filter works. Made with `scripts/make_lfs_sample.py`. |
| `reference` | technical dictionaries, `14100462_MetaData.csv` | both | Variable definitions, as published. |

The full Statistics Canada extract is 72 MB and is not committed. Download table
14-10-0462-01 as a full CSV from Statistics Canada and set `LANDING_ROOT` to run the
tests on it.

## Sources and licences

- Employment Service (ES) Client Outcomes with Social Assistance Client Subsets (2022-23), and
  Employment Service program financials, 2022-23. Ontario Data Catalogue.
  Contains information licensed under the Open Government Licence - Ontario.
- Adapted from Statistics Canada, Table 14-10-0462-01, Labour force characteristics by economic
  region, three-month moving average, unadjusted for seasonality (file dated 4 December 2026, data to November 2026).
  This does not constitute an endorsement by Statistics Canada of this product.

The file names are mine. The catalogue serves the files under generated names.
