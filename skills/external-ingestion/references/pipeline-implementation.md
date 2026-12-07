# Pipeline implementation

Use this reference after the source contract and schema proposal are approved.

## Ingestion decision

Choose one collection path:

| Source | Recommended path |
|---|---|
| Supported SaaS or database connector | Lakeflow Connect into source-faithful raw tables. |
| Object storage or delivered files | Auto Loader in a Lakeflow Declarative Pipeline. |
| Ordinary rate-limited REST or GraphQL API | Scheduled Python task writes immutable JSON/VARIANT or files, then triggers the normalization pipeline. |
| High-volume API with safe independent partitions | Custom Spark Python data source, after proving distributed execution will respect quotas and ordering. |
| Signed webhook | Authenticated receiver writes append-only raw events, followed by the same normalization pipeline. |
| Email, HTML, PDF, image, or irregular text | Land original content; deterministic parse first, then approved AI extraction. |

Avoid distributed API calls when the provider has a shared low quota, strict ordering, or a single cursor. A driver-side bounded collector is usually safer and easier to replay.

## Generated bundle shape

```text
external-source-ingestion/
|-- databricks.yml
|-- resources/
|   |-- external_ingestion.job.yml
|   |-- external_ingestion.pipeline.yml
|   `-- external_ingestion.dashboard.yml
|-- dashboards/
|   `-- external_ingestion_reliability.lvdash.json
|-- src/
|   |-- collector/
|   |   |-- client.py
|   |   |-- checkpoint.py
|   |   |-- models.py
|   |   `-- main.py
|   `-- pipeline/
|       |-- bronze.py
|       |-- staging.py
|       |-- normalize.py
|       |-- deduplicate.py
|       `-- quality.py
|-- sql/
|   `-- external_ingestion_source_health.sql
|-- contracts/
|   `-- <source>.source-contract.json
`-- tests/
    |-- test_client.py
    |-- test_mapping.py
    |-- test_deduplication.py
    `-- fixtures/
```

Use environment variables or runtime secret references for credential reference names only. Parameterize catalog, schema, source slug, contract path, cadence, and backfill boundary.

## Collector requirements

Generate the smallest adapter that satisfies the documented contract:

- explicit connect and read timeouts;
- documented pagination and stable sort order;
- inclusive/exclusive cursor tests;
- bounded backfill windows;
- retry only for approved transient failures;
- exponential backoff with jitter and `Retry-After` support;
- circuit breaker or stop condition for persistent failures;
- rate-limit metrics and concurrency caps;
- response-size and content-type validation;
- TLS verification and approved host allowlist;
- request and run correlation IDs;
- redacted structured logging;
- checkpoint commit only after durable raw landing;
- idempotent raw record identifiers;
- tombstone/correction support;
- schema fingerprint and unknown-field capture.

Do not let a successful empty response advance the checkpoint until the source's empty-page semantics are known.

## Raw landing

Prefer append-only files in a Unity Catalog Volume when responses need exact replay, or an append-only Delta raw table when the source record is naturally row-oriented. Keep the complete source response or record plus collection metadata.

If the collector lands files, partition the path by source and collection date, not by high-cardinality entity values. Use Auto Loader without manually setting checkpoint or schema-location paths inside a managed pipeline.

## Pipeline layers

1. `bronze_raw`: ingest raw records and rescue unexpected fields.
2. `staging_typed`: deterministic type conversion and source-specific field names.
3. `entity_resolution`: join the approved crosswalk; quarantine unknown entities.
4. `normalized_observations`: convert timestamps, units, currencies, categories, and rating scales while retaining originals.
5. `deduplicated_current`: select the approved winner per logical event and retain decision metadata.
6. `quarantine`: malformed, ambiguous, conflicting, unauthorized, or low-confidence rows.
7. Optional materialized aggregates: only after canonical observations are stable.
8. `external_ingestion_source_health`: a governed monitoring view over run audit, quarantine aggregates, and approved contract targets.

Use a temporary view for reusable preprocessing, streaming tables for incremental raw and normalized rows, and materialized views for full-scan aggregates. When multiple sources feed one canonical streaming table, use separate append flows rather than a streaming `UNION`.

## Expectations

At minimum, measure or enforce:

- non-null source, source record ID or approved natural key, collection time, and raw reference;
- parseable observation/update timestamps;
- accepted timezone and locale;
- known canonical entity or quarantine;
- record type and, when applicable, observation name in the approved catalog;
- unit and currency in controlled vocabularies;
- rating within the original scale;
- normalized rating within its named scale;
- price amount non-negative and within an approved domain range;
- payload hash and contract version present;
- no plaintext secret-shaped fields in normalized output.

Use warning expectations to measure soft quality, drop only records proven unusable and retained in quarantine, and fail the update for critical contract violations that would corrupt downstream state.

## AI fallback

Use AI only after landing the original content. For document input, parse first, then extract. For text or HTML, remove deterministic markup and boilerplate before extraction.

The extraction schema must come from the approved source mapping. Persist:

- source content reference and hash;
- extraction schema and instruction version;
- function/model version;
- response payload;
- error message;
- citations and confidence when available;
- review decision and corrected value when reviewed.

Call AI once per unique content hash and schema version. Never invoke AI from every downstream dashboard or query.

## Validation sequence

1. Contract validation.
2. Unit tests with recorded synthetic fixtures.
3. Dry-run request that does not advance the checkpoint.
4. Bounded sample landing.
5. Mapping, expectation, and deduplication reconciliation.
6. Idempotent rerun of the same window.
7. Schema-drift fixture.
8. Failure and retry fixture.
9. Bundle validation in the selected target.
10. Dashboard dataset-query validation through the selected SQL warehouse.
11. User-approved deploy and dashboard publish.
12. Dashboard filter, freshness, run-count, and quarantine-count reconciliation.
13. Bounded backfill, then recurring trigger.
