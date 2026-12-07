-- Read-only inventory. Confirm client classifications before running other scripts.
-- Bind :lookback_days as a positive integer.
SELECT
  COALESCE(client_application, '<unknown>') AS client_application,
  COALESCE(client_driver, '<unknown>') AS client_driver,
  COALESCE(compute.type, '<unknown>') AS compute_type,
  CASE
    WHEN query_source.genie_space_id IS NOT NULL THEN 'genie'
    WHEN query_source.dashboard_id IS NOT NULL OR query_source.legacy_dashboard_id IS NOT NULL THEN 'dashboard'
    WHEN query_source.alert_id IS NOT NULL THEN 'alert'
    WHEN query_source.job_info IS NOT NULL THEN 'job'
    WHEN query_source.notebook_id IS NOT NULL THEN 'notebook'
    WHEN query_source.sql_query_id IS NOT NULL THEN 'sql_query'
    ELSE 'unclassified'
  END AS source_class,
  COUNT(*) AS statement_count,
  COUNT(DISTINCT executed_by) AS actor_count,
  COUNT(DISTINCT DATE(start_time)) AS active_days,
  MAX(start_time) AS last_seen
FROM system.query.history
WHERE start_time >= dateadd(DAY, -1 * :lookback_days, current_timestamp())
GROUP BY ALL
ORDER BY statement_count DESC;
