-- Read-only co-query affinity. A pair is evidence for grouping, not proof of a join.
-- Required bindings: :lookback_days, :interactive_client_regex,
-- :bi_client_regex, :include_table_regex, :exclude_table_regex,
-- :min_users, :min_runs.
WITH eligible AS (
  SELECT q.statement_id, q.executed_by, q.start_time
  FROM system.query.history AS q
  WHERE q.start_time >= dateadd(DAY, -1 * :lookback_days, current_timestamp())
    AND q.execution_status = 'FINISHED'
    AND q.statement_type = 'SELECT'
    AND q.executed_by LIKE '%@%'
    AND q.executed_by_user_id = q.executed_as_user_id
    AND q.query_source.job_info IS NULL
    AND q.query_source.dashboard_id IS NULL
    AND q.query_source.legacy_dashboard_id IS NULL
    AND q.query_source.genie_space_id IS NULL
    AND q.query_source.alert_id IS NULL
    AND (
      q.query_source.sql_query_id IS NOT NULL
      OR q.query_source.notebook_id IS NOT NULL
      OR regexp_like(lower(COALESCE(q.client_application, '')), :interactive_client_regex)
    )
    AND NOT regexp_like(lower(COALESCE(q.client_application, '')), :bi_client_regex)
),
reads AS (
  SELECT DISTINCT
    e.statement_id,
    e.executed_by,
    e.start_time,
    l.source_table_full_name AS table_name
  FROM eligible AS e
  JOIN system.access.table_lineage AS l
    ON l.statement_id = e.statement_id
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
  left_read.table_name AS left_table,
  right_read.table_name AS right_table,
  COUNT(DISTINCT left_read.statement_id) AS co_queries,
  COUNT(DISTINCT left_read.executed_by) AS users,
  COUNT(DISTINCT named_struct(
    'executed_by', left_read.executed_by,
    'run_date', DATE(left_read.start_time)
  )) AS user_days,
  MAX(left_read.start_time) AS last_seen
FROM reads AS left_read
JOIN reads AS right_read
  ON left_read.statement_id = right_read.statement_id
 AND left_read.table_name < right_read.table_name
GROUP BY left_read.table_name, right_read.table_name
HAVING users >= :min_users AND co_queries >= :min_runs
ORDER BY users DESC, user_days DESC, co_queries DESC, last_seen DESC;
