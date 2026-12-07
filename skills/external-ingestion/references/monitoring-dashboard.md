# Monitoring and reliability dashboard

Use this reference after the source contract, run-audit schema, and reliability targets are approved. Build the dashboard with the `databricks-aibi-dashboards` skill and include it in the same Declarative Automation Bundle as the ingestion workload.

## Data contract

Use governed monitoring views. Do not query raw payloads from the dashboard.

Create `external_ingestion_source_health` with one current row per source. Derive it from `external_source_run`, quarantine aggregates, and a queryable projection of the approved non-secret operations contract. Include:

- `source_slug`, `as_of`, `latest_run_at`, `last_success_at`, and `freshness_age_minutes`;
- `freshness_target_minutes`, `is_stale`, `latest_status`, and `health_status`;
- rolling `run_success_rate` and `run_duration_p95_seconds`;
- requested, received, normalized, duplicate, quarantined, deleted, retry, request-error, authentication-error, and rate-limit-event counts;
- duplicate, quarantine, retry, and request-error rates with safe zero-denominator behavior;
- `rate_limit_remaining`, `schema_fingerprint`, `contract_fingerprint`, and change indicators;
- the latest stable `error_class` without raw exception text.

Use `unknown` for health fields when a required target or observation is missing. Treat source-contract targets as configuration, not dashboard constants.

Keep a run-grain monitoring dataset for trends and a restricted quarantine summary for drilldown. Aggregate quarantine details by source, time, reason code, retryability, and review status. Do not expose raw records or sensitive human-readable details.

## Required dashboard content

Create a `Reliability` page with global time-range and source filters. Add status as a filter when it has a stable controlled vocabulary.

Apply the source filter to every dashboard dataset. Apply the time-range filter to run and quarantine trends; do not hide the current source-health state merely because its `as_of` timestamp falls outside a historical window.

Show four top-level KPIs for the selected period:

1. healthy sources or stale sources, depending on the operating audience;
2. run success rate;
3. normalized record count with received-count context;
4. quarantine rate.

Add these operational views:

- run outcome and duration over time;
- requested, received, and normalized volume over time;
- duplicates and quarantines over time;
- retries, request errors, authentication errors, and rate-limit events over time;
- a current source-health table with last success, freshness age and target, latest status, rolling success rate, p95 duration, latest error class, and fingerprint changes;
- a recent failed-run table or quarantine summary with enough identifiers for an operator to continue in logs or the governed table.

Use semantic colors consistently: failure and stale states must be distinguishable without relying on red versus green alone. Use text labels or status icons in tables in addition to color.

## Query and deployment rules

Resolve the Databricks profile explicitly before any workspace command and pass `--profile <name>`. Use the approved SQL warehouse.

Before generating or deploying the dashboard:

1. Discover the monitoring-view schemas and representative values.
2. Check the cardinality of source, status, and error-class dimensions.
3. Test every dataset query through the Databricks CLI.
4. Reconcile dashboard totals with the bounded sample's run-audit and quarantine counts.
5. Verify that filters apply to every intended dataset.

Package the serialized dashboard and bundle resource with the ingestion workload. Creating, updating, publishing, or granting access to the dashboard is a workspace write and requires user approval. After deployment, return the dashboard ID and published URL or workspace path, then verify:

- the default time window contains the bounded sample;
- source and date filters change all intended widgets;
- stale and failed sources appear with the expected status;
- counts and rates match direct validation queries;
- viewers cannot access raw or sensitive source data through the dashboard datasets.
