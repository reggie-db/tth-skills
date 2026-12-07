-- Read-only count of Genie audit events by action, to show existing Genie coverage.
-- Required binding: :lookback_days.
-- Returns event counts and distinct-user counts only. No user identities are returned.
SELECT
  action_name,
  COUNT(*) AS event_count,
  COUNT(DISTINCT user_identity.email) AS distinct_users
FROM system.access.audit
WHERE service_name = 'aibiGenie'
  AND event_date >= dateadd(DAY, -1 * :lookback_days, current_date())
GROUP BY action_name
ORDER BY event_count DESC;
