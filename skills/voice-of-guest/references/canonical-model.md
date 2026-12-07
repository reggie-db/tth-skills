# Canonical model and operational linkage

Use these tables as a proposal baseline. Remove fields that do not apply and add domain fields only after their definitions and retention are approved.

## Restricted feedback

`guest_feedback_restricted` preserves source evidence and direct identifiers under restricted access.

| Column | Type | Notes |
|---|---|---|
| `feedback_id` | STRING | Stable internal key. |
| `source_slug` / `source_record_id` | STRING | Source namespace and stable source ID. |
| `source_record_version` | STRING | Nullable source edit/version value. |
| `source_type` / `channel` | STRING | Controlled source and channel values. |
| `source_location_id` | STRING | Original source location identifier. |
| `canonical_location_id` | STRING | Effective-dated crosswalk result. |
| `occurred_at` / `received_at` / `updated_at` | TIMESTAMP | UTC with source offset retained separately. |
| `business_date` / `shift_id` | DATE / STRING | Derived by the approved local operating calendar. |
| `rating_value` / `rating_scale_min` / `rating_scale_max` | DECIMAL | Preserve the original scale. |
| `language` | STRING | Source language when supplied or separately detected. |
| `feedback_text_raw` | STRING | Restricted original text. |
| `author_reference_hash` | STRING | Optional governed keyed hash; omit unless linkage is required. |
| `guest_contact_reference` | STRING | Optional secure system reference, never contact details. |
| `source_status` / `is_deleted` | mixed | Update and deletion state. |
| `raw_record_ref` / `contract_version` | STRING | Ingestion provenance. |

Do not overwrite a prior source version. Append the new evidence and derive current state downstream.

## Analysis feedback

`guest_feedback_analysis` is the broader governed surface.

| Column | Type | Notes |
|---|---|---|
| `feedback_id` | STRING | Joins to the restricted record. |
| source, location, and time fields | mixed | Only fields approved for the audience. |
| `feedback_text_masked` | STRING | Minimized and redacted analysis text. |
| `text_hash` | STRING | Stable hash used to avoid repeated inference. |
| `rating_normalized_5` | DECIMAL | Separately derived; never replaces the source rating. |
| `topic_ids` | ARRAY<STRING> | Approved taxonomy labels. |
| `sentiment` | STRING | `positive`, `negative`, `neutral`, or `mixed`. |
| `severity` | STRING | Approved severity label. |
| `service_recovery_recommended` | BOOLEAN | Review signal, not an automatic action. |
| `mentioned_items` / `requested_resolution` | mixed | Optional structured extraction. |
| `safety_indicator` | STRING | Optional extracted evidence category. |
| `classification_status` / `review_status` | STRING | Processing and human-review state. |
| `taxonomy_version` / `instruction_version` / `function_version` | STRING | Reproducibility fields. |
| `classification_result_raw` | VARIANT | Raw AI Function response without restricted input text. |
| `classification_error` | STRING | Stable redacted error category. |
| `processed_at` | TIMESTAMP | Enrichment time. |
| `is_synthetic` | BOOLEAN | Required on generated samples. |

Keep human corrections as separate reviewed fields or a decision-history table. Do not silently overwrite the original AI result.

## Daily or shift aggregate

`guest_feedback_operational_summary` should use one row per approved location and period, plus optional channel or topic dimensions.

Include:

- feedback count and distinct feedback count;
- negative and positive counts and rates;
- topic counts and rates with explicit denominator;
- high and critical severity counts;
- average normalized rating and rating distribution;
- response coverage, open action count, time to first action, resolution time, and service-level attainment;
- source/channel coverage and missing-location count;
- the approved operational measures used for comparison.

Keep operational measures in their governed owner or Metric View. The summary may reference them, but it must not redefine sales, transactions, speed, accuracy, availability, refund, labor, or equipment metrics locally.

## Closed-loop action

`guest_feedback_action`:

| Column | Type | Notes |
|---|---|---|
| `action_id` | STRING | Stable action key. |
| `feedback_id` | STRING | Nullable when an action addresses an aggregate theme. |
| `canonical_location_id` / `topic_id` | STRING | Approved scope. |
| `severity_at_creation` | STRING | Snapshot used for prioritization. |
| `owner_group` / `owner_reference` | STRING | Governed assignment; avoid unnecessary personal data. |
| `status` | STRING | Approved controlled state. |
| `created_at` / `due_at` / `completed_at` | TIMESTAMP | Workflow timing. |
| `resolution_category` | STRING | Controlled outcome. |
| `guest_contact_allowed` | BOOLEAN | Consent and policy result. |
| `source_response_reference` | STRING | Optional source-system reference, not credentials. |
| `created_by_rule` | STRING | Human or approved deterministic rule identifier. |

Use an append-only action-history table for assignments, status transitions, comments, and reopen events.

## Operational linkage

1. Resolve the source location through an effective-dated crosswalk.
2. Convert source time to UTC and derive the approved local business date or shift.
3. Aggregate feedback to the operational grain before joining unless record-level context is required and approved.
4. Join to governed operational facts or Metric Views using the canonical location and period.
5. Track missing crosswalks, late feedback, and source coverage separately.

Compare patterns across time, peer groups, channels, and operational states. A join can show association and timing; it does not prove causality.
