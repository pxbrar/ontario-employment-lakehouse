# Model card: regional unemployment rate, three months ahead

## What it does

Forecasts the unemployment rate three months ahead for each of Ontario's 11 economic regions, with a range, every time a new month of labour force data arrives.

It is a planning aid at the level of a region: a view of where local labour markets are heading, to set beside employment program figures. It says nothing about any person or any service provider and should not be used for decisions about either.

## Why three months

Statistics Canada publishes these regional figures as three-month moving averages, not seasonally adjusted. Next month's figure shares two of its three months with this month's, so a one-month forecast is mostly already known: assuming no change is off by 0.44 points, about the survey's own standard error. The figure three months ahead is the first that shares no months with the latest one. That is the nearest forecast that is actually a forecast.

## Data

- Source: Statistics Canada table 14-10-0462-01, through the pipeline's `gold.region_month`.
- Feature table: `gold.region_month_features`, one row per region and origin month, keyed on both. 1,947 rows from March 2012 to November 2026.
- Label: the rate published for the month three months after the origin. 1,914 rows have one; the last three origin months (33 rows) are what gets forecast.

## Features

Everything is known at the end of the origin month. A test rebuilds the features from a series cut off at an origin month and checks nothing changes.

| Group | Features |
|---|---|
| Where the rate is | current rate; gap from its own 12-month mean; gap from the Ontario rate |
| Where it has been going | change over 1, 3 and 12 months |
| The season | how the rate moved over the same three calendar months last year (region and province); calendar month of the target |
| The wider labour market | participation rate and its 12-month change; 3-month change in the employment rate; 3-month change in the Ontario rate |
| How noisy the region is | standard error of the current rate; the region itself |

The model predicts the change over three months. The forecast is the current rate plus that change.

## Methods compared

| Method | What it is |
|---|---|
| Persistence | Baseline: the rate stays where it is |
| Same change as last year | Baseline: the rate moves as it did over these months a year ago |
| Ridge regression | Linear model on the features above, penalty chosen by cross-validation |
| Gradient boosting | Shallow boosted trees on the same features |

## How it was tested

Each year from 2017 to 2026 was forecast the way it would have been at the time: train on outcomes already published before 1 January, then forecast every origin month in that year. That gives 1,276 forecasts, each made without sight of its own outcome.

## Results

Mean absolute error in percentage points.

| Method | All years | Excluding 2020 and 2021 | Years better than persistence |
|---|---|---|---|
| Ridge regression | 0.875 | 0.679 | 7 of 10 |
| Gradient boosting | 0.892 | 0.680 | 7 of 10 |
| Persistence | 1.034 | 0.806 | - |
| Same change as last year | 1.216 | 0.901 | 6 of 10 |

Ridge regression is 15% better than persistence, with or without the pandemic years, and is the simpler of the two models. It is the registered champion.

By year:

| Year | Persistence | Ridge |
|---|---|---|
| 2017 | 0.732 | 0.536 |
| 2018 | 0.807 | 0.531 |
| 2019 | 0.945 | 0.661 |
| 2020 | 2.644 | 2.123 |
| 2021 | 1.179 | 1.134 |
| 2022 | 0.788 | 0.882 |
| 2023 | 0.716 | 0.734 |
| 2024 | 0.816 | 0.667 |
| 2025 | 0.938 | 0.754 |
| 2026 | 0.652 | 0.659 |

By region, beside the survey's own standard error for the rate:

| Region | Persistence | Ridge | Mean standard error |
|---|---|---|---|
| Ottawa | 0.898 | 0.720 | 0.52 |
| London | 0.902 | 0.729 | 0.61 |
| Kitchener-Waterloo-Barrie | 0.888 | 0.765 | 0.53 |
| Hamilton-Niagara Peninsula | 0.954 | 0.772 | 0.46 |
| Northeast | 0.802 | 0.791 | 0.56 |
| Toronto | 0.956 | 0.795 | 0.33 |
| Northwest | 0.924 | 0.904 | 0.63 |
| Stratford-Bruce Peninsula | 1.259 | 0.948 | 0.97 |
| Kingston-Pembroke | 1.228 | 0.949 | 0.95 |
| Windsor-Sarnia | 1.150 | 0.956 | 0.68 |
| Muskoka-Kawarthas | 1.417 | 1.299 | 1.35 |

## How to read these results

- The gain is real and modest. Most of it comes from one idea: a rate that is unusually high or low for its region tends to drift back.
- In three of the ten years (2022, 2023, 2026) the model was no better than assuming no change. Since 2022 its edge has been smaller than before the pandemic.
- Repeating last year's seasonal move is worse than assuming no change. The seasonal pattern in these small-sample regional series is not stable enough to copy.
- An error of 0.7 to 0.9 points sits beside a survey standard error of 0.3 to 1.35 points. In the smaller regions much of the miss is sampling noise in the published figure itself, which no model can remove. 81% of the model's misses are within two standard errors of the published rate.

## Known limits

- **It runs high in the north.** Over the backtest the model over-forecast the Northeast by 0.42 points and the Northwest by 0.44 on average, and by more since 2023. It under-forecast Kitchener-Waterloo-Barrie by 0.36. The published range is built from each region's own misses, so it reflects this; the point forecast does not.
- **It cannot see shocks.** Every method failed in 2020.
- **The backtest uses today's figures.** Past months have since been revised. A forecast made at the time would have used the figures as first published, so the backtest is somewhat kind to every method.
- **The ranges are empirical.** They are the 10th and 90th percentile of past misses per region, not a statistical model of uncertainty.

## How it is promoted and used

- The training notebook always registers the best candidate in Unity Catalog. It becomes `champion` only if it beats persistence by at least 5% both with and without the pandemic years. Otherwise it is registered as `challenger` and the current champion stays.
- The scoring notebook loads the model by the `champion` alias, never by version number, and refuses to run if there is no champion.
- Forecasts are written to `ml.unemployment_forecast` and kept after the actual figure arrives, so every forecast can be scored against what happened.

## Reproducing it

`forecasting/model.py` holds the model code and `tests/test_forecasting.py` pins the results above. The same code runs in `ml/01_train_and_register` on Databricks, where the backtest is recorded in MLflow.
