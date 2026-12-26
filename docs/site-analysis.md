# Is it the local labour market, or the site?

Employment Service results by service delivery site, Ontario, 2022-23.

This page is written by `analysis/site_outcomes.R`. Every figure in it is computed when the script runs, and the script stops if the data no longer supports one of the conclusions. Do not edit it by hand.

## The question

Sites differ in the share of their clients who are employed when their service plan closes. Before anyone compares sites, two things need answering: are the differences more than chance, and do they just reflect how strong the local labour market is?

## What was used

The pipeline's `gold.site_performance` table has 258 sites. 4 have no published client count and 1 has no published count of clients employed at exit, which leaves 253 sites, 104,003 closed service plans and 70,940 clients employed at exit: 68.2% overall. Counts of 5 or less are suppressed by the ministry and are left out, never estimated.

## 1. Sites differ far more than chance

Half the sites sit between 66.0% and 72.1%, and one in ten is below 59.6%.

If every site had the same underlying rate, sites would still differ a little, because each one is a sample of a few hundred people. That much variation would leave about 13 of 253 sites outside 95% limits. In fact 86 are outside (34%), and 52 are outside limits that chance would breach about once in 500. Measured as variance, the spread between sites is 7.9 times what chance alone would give.

![Funnel plot: employed at exit against site size, with 95% limits](../analysis/output/funnel.png)

So the differences are real in the statistical sense. That does not make them differences in performance: the published data says nothing about who each site serves.

## 2. The regional labour market does not explain them

Across the 11 economic regions the rate runs from 65.6% to 71.2%, while regional unemployment averaged between 4.05% and 6.23% over the year.

| Economic region | Sites with a published client count | Assisted clients | Employed at exit | Employed at exit (%) | Unemployment rate (%) |
|---|---|---|---|---|---|
| Ottawa | 24 | 11,586 | 7,753 | 66.9% | 4.05 |
| Stratford-Bruce Peninsula | 11 | 3,154 | 2,209 | 70.0% | 4.20 |
| Muskoka-Kawarthas | 1 | 143 | 99 | 69.2% | 4.35 |
| Northeast | 28 | 9,942 | 7,080 | 71.2% | 4.55 |
| Kingston-Pembroke | 16 | 5,134 | 3,634 | 70.8% | 4.58 |
| Northwest | 11 | 2,482 | 1,739 | 70.1% | 4.60 |
| Hamilton-Niagara Peninsula | 4 | 1,205 | 791 | 65.6% | 4.90 |
| Kitchener-Waterloo-Barrie | 29 | 9,092 | 6,301 | 69.3% | 4.98 |
| London | 18 | 6,433 | 4,471 | 69.5% | 5.30 |
| Toronto | 94 | 47,804 | 32,069 | 67.1% | 5.93 |
| Windsor-Sarnia | 18 | 7,055 | 4,794 | 68.0% | 6.23 |

This is the same table as `gold.region_fiscal_year` in the lakehouse. A test compares the two, and the query in `sql/region_outcomes_and_unemployment.sql` returned the same eleven rows in Databricks.

![Employed at exit against the regional unemployment rate, eleven regions](../analysis/output/regions.png)

Sites in regions with higher unemployment do place slightly fewer clients: the odds of being employed at exit are 4.6% lower for each extra point of unemployment. Whether that is more than chance depends entirely on how the question is put.

| How the same slope is tested | What it assumes | p-value |
|---|---|---|
| Binomial regression on 253 sites | Every client is an independent draw | below 0.001 |
| The same, allowing for the extra spread between sites | 253 sites are 253 separate labour markets | 0.06 |
| Shuffling the 11 regional rates among the regions, 4,999 times | There are 11 labour markets | 0.44 |
| Rank correlation across the 11 regions (-0.21) | There are 11 labour markets | 0.54 |

The first line would be reported as a strong finding. It is not one. Unemployment is measured for a region, so the evidence about it comes from 11 regions, not 253 sites, and with 11 regions a slope this size turns up by chance about 44% of the time. One year and eleven regions are not enough to say whether the regional labour market moves these rates.

## 3. Most of the difference is between sites in the same place

Share of the variation between sites that goes with each basic fact about a site: where it is, what kind of organization runs it and how big it is. A grouping with many categories picks up some variation by chance alone, so that amount is shown beside each share.

| What is known about the site | Share of the variation | Expected by chance alone |
|---|---|---|
| Size (number of clients) | 0.5% | 0.4% |
| Regional unemployment rate | 1.4% | 0.4% |
| Rollout phase of the new employment services model | 5.0% | 1.2% |
| Economic region | 5.8% | 4.0% |
| Kind of organization, as published | 11.1% | 2.0% |
| Ministry catchment area | 18.6% | 5.1% |
| Catchment area, kind of organization and size together | 27.2% | 7.5% |

Economic region goes with 5.8% of the variation, barely more than the 4.0% that any split of the sites into 11 groups would pick up. Catchment area and kind of organization go with real differences. Even so, the three facts together leave 72.8% of the variation unaccounted for: it lies between sites of the same kind in the same catchment area.

The published data cannot say why. The likely candidates are who each site serves, how outcomes are followed up and recorded, and local conditions at a finer scale than a region. The one published hint about clients, the share on social assistance, is a lower bound and is missing for 52 of the 253 sites, so it is left out here.

## What this means for anyone using these figures

- **Do not rank sites on the raw rate.** The differences are too large to be chance and too poorly explained to be read as performance.
- **Use limits that match the spread.** With limits widened for the variation actually seen, 13 sites fall outside the 95% band and 4 outside the 1-in-500 band: a short list for a closer look, not a league table.
- **Test a regional factor on regions.** A site-level model made a regional effect look certain. The shuffle test is the one that matches how the data was produced.

## Limits

- One fiscal year. Nothing here says how a site or a region changes over time.
- Eleven regions is very little to learn from, and two of them have four sites or fewer in this data.
- The counts are closed service plans, not people, and employment is recorded at exit only.
- 2022-23 was a transition year: some catchment areas moved to the new employment services model during it, which is part of what catchment area and rollout phase are picking up.
- These are associations in one year of published totals. Nothing here is a cause, and no site is named: this is not an assessment of any service provider.

## Reproducing it

`Rscript analysis/site_outcomes.R` from the repository root, with base R and no packages. The main figures are also recomputed in Python by `tests/test_site_analysis.py`, so two implementations have to agree.
