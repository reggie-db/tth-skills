# Canonical model and deduplication

Use these schemas as a proposal baseline. Remove tables that do not apply and add domain fields only after the user approves their definitions.

## Shared metadata

Every raw and normalized record should retain:

- `source_slug`
- `source_account_id` when the source is tenant-scoped
- `source_record_id`
- `source_record_version` when supplied
- `source_observed_at`
- `source_updated_at`
- `collected_at`
- `collection_run_id`
- `contract_version`
- `mapping_version`
- `raw_record_ref`
- `raw_payload_hash`
- `is_deleted`
- `ingestion_status`

Store timestamps as UTC while preserving the source timezone or offset needed to reproduce the conversion.

## Raw records

`external_source_raw`

| Column | Type | Notes |
|---|---|---|
| `raw_record_id` | STRING | Stable generated identifier. |
| shared metadata | mixed | Source lineage fields above. |
| `endpoint_or_object` | STRING | API resource, webhook event, file type, or object. |
| `http_status` | INT | Nullable for non-HTTP delivery. |
| `provider_request_id` | STRING | Redacted provider correlation identifier. |
| `payload` | VARIANT | Source-faithful record or envelope. |
| `rescued_data` | VARIANT | Fields not covered by the approved typed mapping. |
| `payload_size_bytes` | BIGINT | Operational and cost monitoring. |
| `received_date` | DATE | Derived UTC collection date for clustering/filtering. |

Do not update a raw row to match a later source version. Append the later version and mark supersession downstream.

## Collection runs

`external_source_run`

| Column | Type | Notes |
|---|---|---|
| `collection_run_id` | STRING | Correlation ID shared by logs and rows. |
| `source_slug` | STRING | Source contract key. |
| `contract_version` | STRING | Contract used for the run. |
| `started_at` / `ended_at` | TIMESTAMP | UTC. |
| `checkpoint_start` / `checkpoint_end` | STRING | Opaque, redacted cursor representation. |
| `records_requested` / `received` / `normalized` | BIGINT | Reconciliation counts. |
| `duplicates` / `quarantined` / `deleted` | BIGINT | Outcome counts. |
| `request_count` / `retry_count` | BIGINT | Operational metrics. |
| `request_error_count` / `authentication_error_count` | BIGINT | Stable failure counts; do not store raw credential-bearing errors. |
| `rate_limit_event_count` | BIGINT | Requests delayed or rejected because of source quotas. |
| `rate_limit_remaining` | BIGINT | Nullable and never a credential. |
| `schema_fingerprint` / `contract_fingerprint` | STRING | Stable hashes used to detect unapproved changes. |
| `status` / `error_class` | STRING | Stable operational categories. |

## Source health view

Create `external_ingestion_source_health` as a governed view over collection runs, approved non-secret contract targets, and quarantine aggregates. Use one current row per source and include:

- latest run time, latest status, last successful run, and freshness age;
- approved freshness target and a nullable stale indicator;
- rolling run success rate and p95 run duration;
- requested, received, normalized, duplicate, quarantine, deletion, retry, and error counts;
- duplicate, quarantine, retry, and request-error rates with zero-denominator handling;
- remaining rate-limit value and recent rate-limit events when supplied;
- current schema and contract fingerprints plus change indicators;
- latest stable error class and a derived health status.

Derive health status only from approved targets. Use `unknown` when required targets or observations are missing. Keep raw exception text, payload content, credential references, and personal data out of this view.

## Entity crosswalk

`external_entity_crosswalk`

| Column | Type | Notes |
|---|---|---|
| `source_slug` | STRING | Source namespace. |
| `source_entity_type` | STRING | Source's entity category. |
| `source_entity_id` | STRING | Stable source entity identifier. |
| `canonical_entity_type` | STRING | Approved enterprise entity type. |
| `canonical_entity_id` | STRING | Enterprise identifier. |
| `match_method` | STRING | `explicit`, `deterministic`, or `reviewed`. |
| `match_rule_version` | STRING | Reproducible rule version. |
| `match_score` | DOUBLE | Nullable; never sufficient by itself for an automatic merge. |
| `valid_from` / `valid_to` | TIMESTAMP | Effective dating. |
| `review_status` / `reviewed_by` / `reviewed_at` | mixed | Steward workflow fields. |

Do not overwrite old crosswalks. Effective-date identity changes.

## Normalized records

Prefer a domain-specific typed table when the source represents orders, locations, products, inventory, events, documents, or another established entity. Do not force unrelated data into one universal schema.

When a stable cross-source envelope is useful, use `external_record`:

| Column | Type | Notes |
|---|---|---|
| `record_id` | STRING | Stable canonical record or logical-event identifier. |
| `record_type` | STRING | Approved controlled record type. |
| `canonical_entity_type` / `canonical_entity_id` | STRING | Approved subject. |
| `event_at` / `effective_at` | TIMESTAMP | Nullable, with documented semantics. |
| `record_status` | STRING | Current, corrected, deleted, or another controlled state. |
| `attributes` | VARIANT | Approved normalized attributes that do not yet justify a dedicated table. |
| `quality_status` | STRING | `accepted`, `warning`, `quarantined`, or `deleted`. |
| shared metadata | mixed | Provenance fields. |

Treat `external_record` as an interchange layer, not a permanent excuse to avoid modeling. Promote stable, frequently queried attributes into a typed domain table.

## Measurement observations

Use `external_observation` only when the source genuinely represents measurements, metrics, or named observations:

| Column | Type | Notes |
|---|---|---|
| `observation_id` | STRING | Stable canonical logical-event identifier. |
| `canonical_entity_type` / `canonical_entity_id` | STRING | Approved subject. |
| `observation_name` | STRING | Controlled canonical name. |
| `value_number` | DECIMAL | Nullable when text/boolean. |
| `value_text` | STRING | Nullable. |
| `value_boolean` | BOOLEAN | Nullable. |
| `source_value` | VARIANT | Original value before normalization. |
| `unit` / `source_unit` | STRING | Canonical and original unit. |
| `currency` / `source_currency` | STRING | Canonical and original currency. |
| `observed_at` / `business_date` | TIMESTAMP / DATE | Approved semantics. |
| `quality_status` | STRING | `accepted`, `warning`, `quarantined`, or `deleted`. |
| shared metadata | mixed | Provenance fields. |

Use a controlled observation catalog. A source field name is not automatically a canonical business measure.

## Price observations

`external_price_observation`

| Column | Type | Notes |
|---|---|---|
| `price_observation_id` | STRING | Canonical logical-event ID. |
| `canonical_location_id` | STRING | Crosswalked location. |
| `product_code` | STRING | Approved product or grade code. |
| `price_amount` | DECIMAL(18,6) | Canonical amount. |
| `currency` | STRING | ISO currency code. |
| `unit_basis` | STRING | For example volume or item basis; controlled vocabulary. |
| `service_level` | STRING | Nullable controlled value. |
| `payment_condition` | STRING | Nullable controlled value. |
| `tax_inclusion` | STRING | `included`, `excluded`, or `unknown`. |
| `observation_method` | STRING | Licensed survey, public report, user report, sensor, or another approved value. |
| `observed_at` / `expires_at` | TIMESTAMP | Preserve freshness and validity. |
| `source_price_amount` / `source_unit_basis` | mixed | Original values. |
| shared metadata | mixed | Provenance fields. |

Do not treat collection time as observation time when the source does not say so. Do not fill a missing price time with a guessed timestamp.

## Reviews

`external_review`

| Column | Type | Notes |
|---|---|---|
| `review_id` | STRING | Canonical logical review ID. |
| `canonical_location_id` | STRING | Crosswalked location or business entity. |
| `source_review_id` | STRING | Source identifier. |
| `published_at` / `updated_at` | TIMESTAMP | Source timestamps. |
| `rating_value` | DECIMAL(9,4) | Original rating. |
| `rating_scale_min` / `rating_scale_max` | DECIMAL(9,4) | Preserve original scale. |
| `rating_normalized_5` | DECIMAL(9,4) | Separately derived rating; never overwrite original. |
| `review_title` / `review_text` | STRING | Potentially sensitive user-generated text. |
| `review_language` | STRING | Source language code when supplied. |
| `author_reference_hash` | STRING | Optional keyed hash; omit when unnecessary. |
| `owner_response_text` / `owner_responded_at` | mixed | Nullable. |
| `review_status` | STRING | Published, updated, hidden, deleted, or unresolved. |
| shared metadata | mixed | Provenance fields. |

Avoid storing profile URLs, author names, or other personal data unless the approved use requires them.

## Quarantine

`external_ingestion_quarantine`

Retain `raw_record_ref`, source identifiers, rule name, rule version, reason code, human-readable detail with secrets removed, first/last seen timestamps, retryability, review status, and resolution reference.

Quarantine rather than drop records with unknown identity, invalid units, ambiguous timestamps, unsupported rating scales, extraction errors, or unresolved conflicts.

## Deduplication hierarchy

### Per-source identity

Prefer a compound key of source, tenant/account, record type, and stable source record ID. If absent, use an approved natural key made only from stable business fields. Payload hashes detect re-delivery but do not replace business identity because a corrected record changes its hash.

### Cross-source logical identity

Define a separate logical-event key for records that may be syndicated across sources. It can include canonical entity, canonical record or observation identity, observation time at an approved precision, product/category, and another stable event discriminator.

Do not include normalized numeric values in the key unless the business has confirmed that corrected values are new events rather than revisions.

### Conflict resolution

Write precedence as data with an effective date and owner. Common inputs are:

- authoritative source designation;
- source observation time and update time;
- direct measurement versus republished observation;
- source completeness and approved quality status;
- manual steward decision.

Retain losing records and the selected winner's decision reason. Do not erase provenance.

### Similarity

Similarity may rank candidate entity or duplicate matches. Require steward review below the deterministic threshold, and record the reviewed outcome so the rule can be evaluated later. Never merge solely on similar text, nearby coordinates, or equal prices.
