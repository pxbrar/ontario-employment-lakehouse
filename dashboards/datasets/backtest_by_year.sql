-- Average miss of each method in the backtest, by the year the forecasts were made.
-- Percentage points; lower is better. The two baselines need no model.
SELECT make_date(CAST(fold_year AS INT), 1, 1) AS year, 'Ridge regression' AS method,
       AVG(ABS(forecast_ridge - actual_rate)) AS mean_absolute_error
FROM employment_lakehouse.ml.forecast_backtest
GROUP BY fold_year
UNION ALL
SELECT make_date(CAST(fold_year AS INT), 1, 1), 'Gradient boosting',
       AVG(ABS(forecast_gradient_boosting - actual_rate))
FROM employment_lakehouse.ml.forecast_backtest
GROUP BY fold_year
UNION ALL
SELECT make_date(CAST(fold_year AS INT), 1, 1), 'No change (baseline)',
       AVG(ABS(forecast_persistence - actual_rate))
FROM employment_lakehouse.ml.forecast_backtest
GROUP BY fold_year
UNION ALL
SELECT make_date(CAST(fold_year AS INT), 1, 1), 'Same change as last year (baseline)',
       AVG(ABS(forecast_same_change_as_last_year - actual_rate))
FROM employment_lakehouse.ml.forecast_backtest
GROUP BY fold_year
