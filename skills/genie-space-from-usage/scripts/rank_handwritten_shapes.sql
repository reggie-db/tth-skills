-- Read-only query-shape ranking. Raw statement text never leaves this query.
-- Required bindings: :lookback_days, :interactive_client_regex,
-- :bi_client_regex, :include_table_regex, :exclude_table_regex,
-- :min_users, :min_user_days, :min_runs.
WITH eligible AS (
  SELECT q.*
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
    AND q.statement_text IS NOT NULL
    AND q.statement_text <> '<REDACTED>'
    AND NOT regexp_like(lower(ltrim(q.statement_text)), '^(show|describe|explain|use\\s+|select\\s+1\\b)')
),
direct_sources AS (
  SELECT
    e.statement_id,
    sort_array(collect_set(l.source_table_full_name)) AS source_tables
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
  GROUP BY e.statement_id
),
normalized AS (
  SELECT
    e.statement_id,
    e.executed_by,
    e.start_time,
    e.total_duration_ms,
    s.source_tables,
    lower(trim(regexp_replace(
      regexp_replace(
        regexp_replace(
          regexp_replace(e.statement_text, '(?s)''(?:''''|[^''])*''', '?'),
          '(?s)/\\*.*?\\*/', ' '
        ),
        '--[^\\r\\n]*', ' '
      ),
      '(?<![A-Za-z_])[-+]?[0-9]+(?:\\.[0-9]+)?(?![A-Za-z_])', '?'
    ))) AS literal_normalized_sql
  FROM eligible AS e
  JOIN direct_sources AS s USING (statement_id)
),
shapes AS (
  SELECT
    *,
    regexp_replace(literal_normalized_sql, '\\s+', ' ') AS normalized_sql
  FROM normalized
),
hashed_shapes AS (
  SELECT
    *,
    sha2(normalized_sql, 256) AS shape_hash
  FROM shapes
),
support AS (
  SELECT
    shape_hash,
    normalized_sql,
    source_tables,
    COUNT(*) AS runs,
    COUNT(DISTINCT executed_by) AS users,
    COUNT(DISTINCT named_struct('executed_by', executed_by, 'run_date', DATE(start_time))) AS user_days,
    COUNT(DISTINCT DATE(start_time)) AS active_days,
    MAX(start_time) AS last_seen,
    percentile(total_duration_ms, 0.5) AS p50_duration_ms,
    max_by(statement_id, start_time) AS representative_statement_id
  FROM hashed_shapes
  GROUP BY shape_hash, normalized_sql, source_tables
),
per_user_support AS (
  SELECT shape_hash, executed_by, COUNT(*) AS user_runs
  FROM hashed_shapes
  GROUP BY shape_hash, executed_by
),
dominance AS (
  SELECT shape_hash, MAX(user_runs) AS dominant_user_runs
  FROM per_user_support
  GROUP BY shape_hash
)
SELECT
  support.shape_hash,
  support.normalized_sql,
  support.source_tables,
  support.users,
  support.user_days,
  support.runs,
  support.active_days,
  support.last_seen,
  support.p50_duration_ms,
  dominance.dominant_user_runs,
  ROUND(dominance.dominant_user_runs / support.runs, 3) AS dominant_user_share,
  support.representative_statement_id
FROM support
JOIN dominance USING (shape_hash)
WHERE support.users >= :min_users
  AND support.user_days >= :min_user_days
  AND support.runs >= :min_runs
ORDER BY support.users DESC, support.user_days DESC, support.runs DESC, support.last_seen DESC;
