-- Read-only table-demand ranking. BI clients may be included as demand evidence.
-- Required bindings: :lookback_days, :demand_client_regex,
-- :include_table_regex, :exclude_table_regex, :min_users, :min_runs.
WITH human_demand AS (
  SELECT q.statement_id, q.executed_by, q.start_time, q.client_application
  FROM system.query.history AS q
  WHERE q.start_time >= dateadd(DAY, -1 * :lookback_days, current_timestamp())
    AND q.execution_status = 'FINISHED'
    AND q.statement_type = 'SELECT'
    AND q.executed_by LIKE '%@%'
    AND q.executed_by_user_id = q.executed_as_user_id
    AND q.query_source.job_info IS NULL
    AND q.query_source.alert_id IS NULL
    AND q.query_source.genie_space_id IS NULL
    AND (
      q.query_source.sql_query_id IS NOT NULL
      OR q.query_source.notebook_id IS NOT NULL
      OR q.query_source.dashboard_id IS NOT NULL
      OR q.query_source.legacy_dashboard_id IS NOT NULL
      OR regexp_like(lower(COALESCE(q.client_application, '')), :demand_client_regex)
    )
),
reads AS (
  SELECT DISTINCT
    d.statement_id,
    d.executed_by,
    d.start_time,
    l.source_table_full_name AS table_name
  FROM human_demand AS d
  JOIN system.access.table_lineage AS l
    ON l.statement_id = d.statement_id
   AND l.event_date >= dateadd(DAY, -1 * :lookback_days, current_date())
  WHERE l.source_table_full_name IS NOT NULL
    AND l.target_table_full_name IS NULL
    AND l.direct_access = true
    AND l.source_table_full_name NOT LIKE 'system.%'
    AND regexp_like(l.source_table_full_name, :include_table_regex)
    AND NOT regexp_like(l.source_table_full_name, :exclude_table_regex)
    AND COALESCE(l.entity_type, '') <> 'PIPELINE'
)
SELECT
  table_name,
  COUNT(DISTINCT statement_id) AS queries,
  COUNT(DISTINCT executed_by) AS users,
  COUNT(DISTINCT named_struct('executed_by', executed_by, 'run_date', DATE(start_time))) AS user_days,
  COUNT(DISTINCT DATE(start_time)) AS active_days,
  MAX(start_time) AS last_seen
FROM reads
GROUP BY table_name
HAVING users >= :min_users AND queries >= :min_runs
ORDER BY users DESC, user_days DESC, queries DESC, last_seen DESC;
