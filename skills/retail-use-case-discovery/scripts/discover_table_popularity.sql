-- Read-only table demand from query history and table lineage, aggregated to counts.
-- Required bindings: :lookback_days, :catalog, :interactive_client_regex, :bi_client_regex.
-- Regex values are lowercase patterns matched against lower(client_application),
-- for example 'sql editor|notebook' and 'tableau|power ?bi|looker'. Confirm them first.
-- Output has no statement text and no user identities: distinct-user counts only.
-- Zero rows is NOT "no usage". Run discover_popularity_preflight.sql to tell the cases apart.
-- job_info is a STRUCT in system.query.history; filter its nested job_id field.
-- Source: https://docs.databricks.com/aws/en/admin/system-tables/query-history
WITH eligible AS (
  SELECT
    q.statement_id,
    q.executed_by,
    CASE
      WHEN regexp_like(lower(COALESCE(q.client_application, '')), :bi_client_regex) THEN 'bi_tool'
      WHEN regexp_like(lower(COALESCE(q.client_application, '')), :interactive_client_regex)
        OR q.query_source.sql_query_id IS NOT NULL
        OR q.query_source.notebook_id IS NOT NULL THEN 'interactive'
      ELSE 'other'
    END AS channel
  FROM system.query.history AS q
  WHERE q.start_time >= dateadd(DAY, -1 * :lookback_days, current_timestamp())
    AND q.execution_status = 'FINISHED'
    AND q.statement_type = 'SELECT'
    AND q.executed_by LIKE '%@%'
    AND q.executed_by_user_id = q.executed_as_user_id
    AND q.query_source.job_info.job_id IS NULL
    AND q.query_source.dashboard_id IS NULL
    AND q.query_source.legacy_dashboard_id IS NULL
    AND q.query_source.genie_space_id IS NULL
    AND q.query_source.alert_id IS NULL
),
table_use AS (
  SELECT
    l.source_table_full_name AS table_name,
    e.channel,
    e.statement_id,
    e.executed_by
  FROM eligible AS e
  JOIN system.access.table_lineage AS l
    ON l.statement_id = e.statement_id
   AND l.event_date >= dateadd(DAY, -1 * :lookback_days, current_date())
  WHERE l.source_table_full_name LIKE concat(:catalog, '.%')
    AND l.target_table_full_name IS NULL
    AND l.direct_access = true
    AND e.channel <> 'other'
)
SELECT
  table_name,
  COUNT(DISTINCT CASE WHEN channel = 'interactive' THEN executed_by END) AS interactive_distinct_users,
  COUNT(DISTINCT CASE WHEN channel = 'interactive' THEN statement_id END) AS interactive_statements,
  COUNT(DISTINCT CASE WHEN channel = 'bi_tool' THEN executed_by END) AS bi_distinct_users,
  COUNT(DISTINCT CASE WHEN channel = 'bi_tool' THEN statement_id END) AS bi_statements
FROM table_use
GROUP BY table_name
ORDER BY interactive_distinct_users DESC, bi_statements DESC, table_name
LIMIT 200;
