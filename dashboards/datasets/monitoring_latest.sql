-- One row: the most recent monitoring run.
SELECT
  status,
  status_reason,
  date_format(checked_at, 'yyyy-MM-dd HH:mm') AS checked_at_utc,
  date_format(latest_data_month, 'yyyy-MM') AS latest_data_month,
  champion_version,
  forecasts_awaiting_actuals,
  forecasts_checked,
  ROUND(mae_model, 2) AS mae_model,
  ROUND(mae_persistence, 2) AS mae_no_change,
  ROUND(share_inside_range, 2) AS share_inside_range
FROM employment_lakehouse.ml.monitoring_runs
ORDER BY checked_at DESC
LIMIT 1
