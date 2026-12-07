-- Read-only preflight for discover_table_popularity.sql. Returns one row of counts.
-- Required bindings: :lookback_days, :catalog.
-- Run it before reporting popularity results, and again whenever popularity returns zero rows.
-- Interpretation (report exactly one of these):
--   eligible_statements = 0
--       -> "no rows returned": the query-history filters or grants dropped everything. Not usage.
--   eligible_statements > 0 and catalog_lineage_statements = 0
--       -> "no usage of this catalog in the lookback window".
--   catalog_lineage_statements > 0 but popularity returned zero rows
--       -> "rows excluded by client classification": check the regexes. Not usage.
-- Filters match discover_table_popularity.sql exactly. Output has counts only.
WITH eligible AS (
  SELECT
    q.statement_id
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
)
SELECT
  (SELECT COUNT(*) FROM eligible) AS eligible_statements,
  (
    SELECT COUNT(DISTINCT l.statement_id)
    FROM system.access.table_lineage AS l
    JOIN eligible AS e
      ON l.statement_id = e.statement_id
    WHERE l.event_date >= dateadd(DAY, -1 * :lookback_days, current_date())
      AND l.source_table_full_name LIKE concat(:catalog, '.%')
      AND l.target_table_full_name IS NULL
      AND l.direct_access = true
  ) AS catalog_lineage_statements;
