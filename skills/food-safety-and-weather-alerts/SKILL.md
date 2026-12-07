---
name: food-safety-and-weather-alerts
description: >-
  Food safety recall alerts and weather-driven store safety requirements from openFDA, USDA FSIS, and National Weather Service sources, with item and lot matching, effective-dated rules, and human acknowledgment queues. For source onboarding use external-ingestion; for lot genealogy and recall lot scope use fsma-204-traceability-records.
metadata:
  category: Supply chain and food safety
  summary: "Route recall and weather alerts to store actions with effective-dated rules and human acknowledgment."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Food Safety and Weather Alerts

## Overview

Build a decision-support alert package that does two things. First, it ingests public food recall alerts and matches them to the operator's item master, suppliers, and traceability lots, so the right stores and people see a recall with evidence. Second, it turns official weather alerts and forecast conditions into store-level safety recommendations, using an effective-dated rules matrix whose every threshold cites an official source.

Recommendations go to a named human, such as a store or operations manager. Nothing in this skill closes a store, pauses sales, schedules or disciplines staff, or sends a recall notice without a person approving it.

This skill is decision support. It is not legal, regulatory, OSHA, or food-safety compliance advice, and it does not certify a store as compliant. Verify current agency guidance before every production decision, and keep a named rule owner accountable for each threshold.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Never confirm a recall match automatically. An AI-suggested match (`ai_` rules) stays `candidate` until a named reviewer role confirms it, whatever name or proposed insert comes with it. A proposed `confirmed` insert is refused, not drafted.
- Never send a recall or store notice without a named approver, and never build one from a candidate.
- Never close a store, pause sales, change hours, pull product, or discipline or schedule staff automatically, including at an escalation level. Escalation goes to a named role and changes no store status.
- Never put a personal email address in a User-Agent, contract, code, table, or log. Use a role alias.
- Never invent a weather, heat, WBGT, snow, wind, flood, or air quality threshold without a cited official source. Do not reuse another office's criteria as a threshold, and do not offer an escalation level the matrix does not cite.
- Never convert a heat index reading to WBGT, or the reverse.
- Never scrape a page that requires manual review, and never spoof a browser or bypass a 403 or rate limit to get a source.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## Scope and source status

Scope is set by the rule families below. The shipped rules matrix template (`assets/rules-matrix.template.json`) is a draft. Only rules with status `active` run in a deployable matrix, and only after the rule owner cites and dates them.

| Rule family | Template status | What it covers |
|---|---|---|
| Heat index bands (NWS heat index categories: Caution 80 F, Extreme Caution 90 F, Danger 103 F, Extreme Danger 125 F) | `draft` | Forecast or observed heat index only. Half-open bands. |
| On-site WBGT action limit (moderate work, unacclimatized, 77 F) | `draft` | A measured on-site WBGT only, never a heat index. Other workloads and the acclimatized limit are not in the template. |
| NWS Heat Advisory and Extreme Heat Warning | `draft` | Matched by the issued alert event name, for the store's forecast zone. No numeric threshold. Event names to be verified against the NWS alert catalog. |
| Winter storm, wind chill, high wind, flood and flash flood warnings | `pending_source_verification` | Not active. No snow, temperature, wind, or flood threshold is set. |
| Air quality (AQI) | `pending_source_verification` | Not active. Needs an AirNow key and verified EPA breakpoints. |

Sources:

| Source | Status | Caveat |
|---|---|---|
| openFDA food enforcement | Endpoint confirmed | Rate limits and key guidance not confirmed. Updates weekly. |
| USDA FSIS recall API | Blocked for automated clients in verification (HTTP 403) | Confirm access with the owner. Do not spoof a browser. |
| FDA recalls and safety alerts page | Manual review or XLSX export only | No API and no classification column. Do not scrape. |
| NWS API | Endpoint confirmed | Role-alias User-Agent required. Rate limit not public; back off on limit errors. |
| AirNow | Off unless `air_quality_scope` is approved | Registered key stored as a secret reference. |

## When to Use

Use this skill when the user asks to:

- pull food recall or food safety alerts from openFDA, USDA FSIS, or FDA press notices into governed tables;
- match a recall to item master GTINs, supplier aliases, or traceability lots;
- route a confirmed recall to affected stores and an acknowledgment queue;
- pull National Weather Service active alerts or forecasts by store point or forecast zone;
- define store safety actions for heat, cold, wind, flood, or air quality conditions;
- build SQL alerts, a store action queue, or a reliability and exposure dashboard for these feeds;
- check a rules matrix or an alert-source contract before deployment.

Do not use this skill to:

- trace lots, build genealogy edges, or produce the FDA sortable spreadsheet: use `fsma-204-traceability-records`;
- onboard a new general-purpose API or file feed: use `external-ingestion`;
- scrape a site or bypass access controls to get alerts;
- declare a product recalled, a store in violation, or an employee non-compliant;
- set heat, cold, or air quality thresholds that are not cited to an official source.

## Prerequisites

Collect or mark unresolved:

- the operator's item master, GTIN coverage, supplier alias list, and the store master with store IDs, addresses, and coordinates approved for use;
- traceability lot and shipment tables from `fsma-204-traceability-records`, if lot-level scope is required;
- the rule owner, food-safety approver, and store-operations approver, as roles rather than personal email addresses;
- the alert-source owner and the terms review for each source;
- the notification audience, escalation roles, and the acknowledgment target in minutes;
- the target Databricks profile, catalog, schema, SQL warehouse, and dashboard location;
- the approved User-Agent application name and a role contact alias for NWS requests;
- an API key reference for AirNow, if air quality is in scope.

Read [references/sources-and-alert-model.md](references/sources-and-alert-model.md) for the source inventory and canonical model. Use [assets/alert-source-contract.template.json](assets/alert-source-contract.template.json) for each source and [assets/rules-matrix.template.json](assets/rules-matrix.template.json) for the store-action matrix.

## Quick Start

1. Copy the alert-source contract template once per source. Replace each placeholder with verified endpoint, terms, and owner details.
2. Validate each contract:

   ```bash
   python3 skills/food-safety-and-weather-alerts/scripts/validate_alert_source_contract.py \
     path/to/alert-source-contract.json --allow-draft
   ```

3. Copy the rules matrix template and complete the rule owner, sources, and effective dates. Keep pending rules pending until their sources are verified.
4. Validate the matrix:

   ```bash
   python3 skills/food-safety-and-weather-alerts/scripts/validate_rules_matrix.py \
     path/to/rules-matrix.json --allow-draft
   ```

5. Present the proposed canonical model, matching rules, rules matrix, queue design, and notification plan. Obtain approval.
6. After approval, validate again without `--allow-draft`, generate the bundle, test every dashboard query, and run a bounded sample before enabling a schedule.

## Workflow

### 1. Verify each source

Fetch each documented endpoint and record the verification date, the terms reviewed, and the fields actually returned. Treat documentation and sample payloads as evidence to check, not as settled truth.

- openFDA food enforcement: use `https://api.fda.gov/food/enforcement.json` with the documented `search`, `limit`, and `skip` parameters.
- USDA FSIS recall API: the JSON endpoint may return HTTP 403 to automated clients. Confirm access with the owner before enabling collection.
- FDA recalls and safety alerts page: an HTML table and XLSX export with no classification field. Use manual review or the export. Do not scrape it automatically.
- National Weather Service: `https://api.weather.gov` requires a User-Agent that identifies the application. Use a generic application name and a role alias, never a personal email address.
- AirNow: requires a registered API key stored as a secret reference.

Read [references/sources-and-alert-model.md](references/sources-and-alert-model.md) before mapping fields.

### 2. Normalize into the canonical alert model

Land raw responses immutably. Map each source into the canonical alert model with its agency, classification on the source scale, status, product description, reason, recalling firm, codes, distribution text, dates, and source URL. Keep the raw text beside every derived value.

Quarantine rows with no source URL, no source record ID, or no usable date. Never guess a classification or severity. Use a versioned crosswalk when one exists, and leave `canonical_severity` null when none does.

### 3. Match alerts to items, suppliers, and lots

Read [references/item-matching-and-recall-scoping.md](references/item-matching-and-recall-scoping.md). Apply deterministic keys first: lot exact match, validated GTIN, then supplier alias. Use description rules only with steward review. Use `ai_similarity`, `ai_query`, or AI Search only to create ranked candidates. Never let an AI score create a confirmed link, change a deterministic field, or trigger a store notice.

Every link starts as a `candidate`. Only a named reviewer role moves a non-AI candidate to `confirmed`, with a decision time and a reason. Validate the link export before any notice is built from it:

```bash
python3 skills/food-safety-and-weather-alerts/scripts/validate_match_links.py path/to/links.json
```

Do not treat an openFDA `product_code` as a GTIN.

### 4. Scope the recall with traceability

For a confirmed lot link, use the FSMA 204 lot genealogy and shipment events to identify the receiving stores. Report any broken genealogy as a gap. If no lot data exists, use item-level shipments and label the scope accordingly. If only distribution states are known, label the result `state_only` and do not present it as confirmed store exposure. Hand genealogy repairs and the FDA response back to `fsma-204-traceability-records`.

### 5. Define the weather rules matrix

Read [references/weather-rules-and-osha-guidance.md](references/weather-rules-and-osha-guidance.md). The matrix covers:

- heat index bands from the NWS heat index categories, as half-open intervals;
- an on-site WBGT action limit from OSHA guidance, applied only to a measured WBGT;
- NWS Heat Advisory and Extreme Heat Warning events, matched by event name;
- cold, wind, flood, and air quality rules that stay `pending_source_verification` until their event names or breakpoints are confirmed.

Every active rule needs a source URL, a source citation, a source verification date, a severity level, store actions drawn from the supported action list, `human_review_required: true`, and `auto_close_allowed: false`. Run the matrix validator. Its overlap and gap checks protect threshold bands, and its versioning check stops two versions of one rule from being in force at once.

### 6. Build the store action queue

Read [references/pipeline-and-notifications.md](references/pipeline-and-notifications.md). Each recommendation becomes an open row for a store and role, with the matrix version, due time, and acknowledgment fields. Rows move to completed or not-applicable only through a named person. Expired alerts mark rows `superseded` for review. Overdue rows escalate to the next role. Escalation never changes store status.

### 7. Notify and monitor

Use Databricks SQL alerts for scheduled checks on the queue and exposure tables, and webhook notification destinations for delivery. Keep webhook bodies to identifiers. Do not include recall narrative text or personal names.

Build the reliability and exposure dashboard with the `databricks-aibi-dashboards` skill over governed views. It covers open recall exposure, weather actions, source health, and the review queue. Show `unknown` when a target is unresolved.

### 8. Validate, deploy, and operate

Before enabling any schedule:

- validate every contract and the rules matrix without `--allow-draft`;
- run a bounded sample for each source and reconcile received, normalized, quarantined, and duplicate counts;
- confirm store zone lookups against the point response for a synthetic store;
- test one rate-limit response, one transient failure, one schema change, and one superseding alert version;
- walk one synthetic recall and one synthetic heat event end to end through match, queue, acknowledgment, and escalation;
- confirm no secrets, personal contact details, or workspace identifiers appear in code, contracts, or logs.

Obtain explicit approval for workspace writes, grants, schedules, dashboards, and any notification to a store.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | yes for workspace work | Explicit Databricks profile. Never fall back to a default. |
| `catalog` / `schema` | yes | Governed target for raw, canonical, matching, exposure, and queue tables. |
| `source_contracts` | yes | One validated alert-source contract per source. |
| `rules_matrix` | yes | Validated, owner-approved rules matrix with its version. |
| `store_master_reference` | yes | Approved store IDs, addresses, and coordinates for zone lookup. |
| `matching_policy` | yes | Deterministic keys, alias rules, and steward review roles. |
| `acknowledgment_target_minutes` | yes for deployment | Time allowed before an open action escalates. Unresolved values stay `null`. |
| `escalation_roles` | yes | Roles to notify when a row is overdue. |
| `air_quality_scope` | no | Enable only after the AQI breakpoints and key reference are approved. |
| `warehouse_id` | yes for dashboard | SQL warehouse for dataset validation and the published dashboard. |

## Expected Outputs

- validated alert-source contracts and an approved rules matrix with its version and verification dates;
- raw, canonical, quarantine, and run-audit tables for each source;
- matching candidate tables with `scope_basis`, rule or score, and steward decision fields;
- store exposure table restricted to the operations and food-safety audience;
- store action queue with acknowledgment and escalation fields;
- SQL alert definitions for queue and freshness checks, with webhook destinations;
- an AI/BI dashboard specification, with tested dataset queries and the published identifier after approval;
- a bounded-sample reconciliation report and a synthetic end-to-end walkthrough.

## Troubleshooting

| Symptom | Response |
|---|---|
| NWS returns an error status | Back off and retry within the contract's stop conditions. Do not change the User-Agent to evade a limit. |
| FSIS returns HTTP 403 | Stop automated collection and confirm access with the owner. Do not spoof a browser. |
| Recall lot tokens appear in free text | Keep the raw text, mark tokens as candidates, and route them to steward review. |
| Matching returns many AI candidates | Limit the candidate count and review the top candidates. Do not lower the bar until something matches. |
| Heat index and WBGT readings disagree | Expected: they are different measures. Keep both and never convert one into the other. |
| A heat event arrives with no matching rule | Quarantine the condition with a reason code, notify the owner, and do not infer a band. |
| A rule's event name does not appear in NWS data | Check the alert catalog and the spec. Retire the name only after the owner approves the change. |
| Acknowledgment rows stay open | Escalate on schedule. Never auto-close them. |

## Guardrails

- Decision support only. Not legal, regulatory, OSHA, or food-safety compliance advice. Do not certify compliance.
- Verify current agency guidance before each production decision. Record each verification date.
- Every threshold cites an official source. Do not invent heat, cold, wind, flood, or air quality thresholds, and do not use a national number where a local office sets criteria.
- Every rule has a named rule owner (a role) and effective dates. Keep pending rules pending until verified.
- Recommendations go to a named human. Never close a store, pause sales, change hours, discipline or schedule staff, or send a store notice without approval.
- AI output is a ranked candidate only. It never creates a confirmed match or overwrites a deterministic field.
- Use the NWS User-Agent with a generic application name and a role alias. Never place a personal email address in code, contracts, or the User-Agent.
- Store credential references only. Never place an API key, token, or secret value in a contract, notebook, table, or log.
- Respect source terms and rate limits. Do not scrape pages that require manual review, and do not bypass access controls.
- Restrict store exposure and supplier-level data to the operations and food-safety audience. Do not publish it to partners without a separate approval.
- Report by store and by lot. Do not rank individual employees by response performance.
- Do not put customer names, workspace hosts, IDs, or internal framework content in examples or assets.
- Require user approval before workspace writes, grants, schedules, dashboards, and notifications.

## References

- [Sources and canonical alert model](references/sources-and-alert-model.md)
- [Item matching and recall scoping](references/item-matching-and-recall-scoping.md)
- [Weather rules and OSHA guidance](references/weather-rules-and-osha-guidance.md)
- [Pipeline, action queue, and notifications](references/pipeline-and-notifications.md)
- [Alert-source contract template](assets/alert-source-contract.template.json)
- [Rules matrix template](assets/rules-matrix.template.json)
- [Supplier suffix rules](assets/supplier-suffixes.json) (versioned; `recalling_firm_key` normalization, draft for steward review)
- [Match-link validator](scripts/validate_match_links.py) (candidate and confirmed rules; no AI-confirmed links)
- [External ingestion](../external-ingestion/SKILL.md) and [FSMA 204 traceability records](../fsma-204-traceability-records/SKILL.md) (companion skills in this repository)
- [openFDA food enforcement API](https://open.fda.gov/apis/food/enforcement/)
- [National Weather Service API documentation](https://www.weather.gov/documentation/services-web-api)
- [OSHA heat exposure](https://www.osha.gov/heat-exposure)
- [NWS heat index categories (reference PDF)](https://www.weather.gov/media/okx/20240617_heat_pm.pdf)
- [AirNow web services](https://docs.airnowapi.org/webservices/)
