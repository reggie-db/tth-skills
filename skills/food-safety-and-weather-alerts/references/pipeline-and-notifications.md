# Pipeline, action queue, and notifications

Use this reference after the source contracts, canonical model, matching rules, and rules matrix are approved. Build the workload with Declarative Automation Bundles and Lakeflow, and keep every workspace write behind explicit approval.

## Pipeline layers

| Layer | Contents | Rule |
|---|---|---|
| Landing | Raw NWS responses, openFDA and FSIS JSON pages, XLSX exports, manual review files | Immutable. Store payload and hash, one row per received record. Do not normalize here. |
| Source staging | Typed views per source (`openfda_enforcement`, `fsis_recalls`, `nws_alerts`) | Explicit schemas. Unknown fields go to rescued data. |
| Canonical | `food_alert` and `weather_alert` per the canonical model | Expectations for source URL, record ID, and date. Failures quarantine with reason codes. |
| Matching | `alert_item_candidate`, `alert_lot_link`, `alert_supplier_candidate` | Deterministic keys first. AI candidates in a separate table with score or rule version. |
| Store exposure | `store_alert_exposure` from confirmed links and weather zone lookups | Restricted to operations and food-safety roles. |
| Action queue | `store_action_queue` | Human-owned. Written only from matrix rules and approved alert rows. |

Use streaming tables for landed and canonical records, materialized views for dashboard and exposure slices, and temporary views for normalization. Quarantine invalid rows; do not drop them.

## Collection cadence

Cadence is a contract decision, not a constant. The skill does not invent polling rates.

- NWS alerts and points: polling interval set in the contract. Point-to-zone lookups are cached and refreshed on the owner's schedule, since store zones change rarely.
- openFDA food enforcement: the endpoint updates weekly, so a daily incremental pull is usually enough for a recall feed, plus a manual check when a recall is reported in the press channel. Confirm the cadence with the owner.
- FSIS recall API: poll on the cadence the contract approves; cache responses; avoid repeated full-archive pulls.
- FDA press listing: manual review or the approved XLSX export only.

## Store action queue

One row per store, rule, and source alert version. The queue is the single place a person acknowledges a recommendation.

| Column | Meaning |
|---|---|
| `action_id` | Stable ID for the recommendation |
| `store_id` | Store from the approved store master |
| `alert_key` or `matrix_rule_id` | Link to the source alert or the rule version |
| `matrix_version` | Matrix version in force |
| `recommended_actions` | Array of action IDs from the matrix |
| `severity_level` | From the matrix |
| `status` | `open`, `acknowledged`, `in_progress`, `completed_by_manager`, `superseded`, `not_applicable_with_reason` |
| `assigned_role` | Role responsible, such as store manager or ops manager |
| `due_at` | `created_at` plus the contract's acknowledgment target |
| `acknowledged_by`, `acknowledged_at` | Person reference (employee ID or directory key), not an email address |
| `response_note` | Free text, limited length, reviewed by the owner before any broad report |

Rules for the queue:

- A row never changes state to closed without a person. There is no automatic closure, including when an alert expires. An expired alert moves the row to `superseded` for review, with the reason.
- Overdue rows escalate to the next role on the contract's escalation list. Escalation does not change store status.
- Manager notes are operational. Do not use them for staff performance or discipline.
- Re-running the pipeline creates new rows only for new source versions or matrix versions. It does not duplicate open rows.

## Notifications

Use Databricks SQL alerts for scheduled checks against the queue and exposure tables. Confirmed facts from the docs:

- an alert owns its query, which you write in the alert editor;
- alerts run on a schedule and evaluate a condition against the result, with states `OK`, `TRIGGERED`, and `ERROR`;
- notification destinations include webhooks, with a JSON payload sent after a state change;
- alerts can run as tasks in Lakeflow Jobs, where downstream tasks branch on the result.

Email and Slack destinations are not confirmed in this skill. Check the workspace's notification destination options before designing around them.

Suggested alert checks, each with an owner and a documented threshold in the contract:

- a confirmed `lot_exact` recall link has open queue rows with no acknowledgment after the target;
- a `TRIGGERED` extreme heat band exists for a store with no acknowledgment;
- a source has not delivered within its freshness target (`ERROR` or stale);
- an NWS source returns an unexpected status pattern or rate-limit stop.

Keep the payload to store ID, action ID, and alert key. Do not put recall narrative text or personal names in the webhook body.

## Dashboard specification

Build the dashboard with the `databricks-aibi-dashboards` skill. Use governed views only.

Pages and content:

1. **Recall exposure.** Open recalls by source, classification, and status; confirmed versus candidate links by `scope_basis`; stores with open lot-exact rows; age of unacknowledged rows.
2. **Weather actions.** Current band or alert by store zone; open rows by severity and role; acknowledgment age against target; overdue escalations.
3. **Source health.** Freshness age against target, last success, quarantine count, rate-limit stops, and contract or matrix version in force.
4. **Review queue.** Candidate matches awaiting steward decision, with rule or score and evidence reference.

Filters: time range, source agency, region or state, store (restricted audience), and status. Show `unknown` when a target is unresolved, rather than assigning healthy or unhealthy. Pair color with text labels.

Test every dataset query through the Databricks CLI with the explicitly resolved profile and warehouse before deployment. Deploy or publish only after approval.

## Operating checks before go-live

- Validate each source contract without `--allow-draft`.
- Validate the rules matrix without `--allow-draft`, and confirm every active rule cites its source and owner.
- Run a bounded sample: fetch a few days of each source, reconcile counts (received, normalized, quarantined, duplicate), and check that source URLs resolve.
- Run a synthetic store-zone lookup and confirm the zone IDs against the point response.
- Test one rate-limit response, one transient failure, one schema change, and one correction (a superseding alert version).
- Walk through one synthetic recall end to end: match, scope, queue rows, acknowledgment, escalation, and expiry.
- Confirm no secret values appear in logs, tables, or task parameters, and no personal contact details appear in the contract or the User-Agent.

## Retention and access

Set raw and canonical retention in the contract. Keep acknowledgment history and matching decisions for the period the owner approves. Restrict exposure tables to the operations and food-safety audience. Use row filters or governed views for regional access. Do not expose raw payloads to dashboards.
