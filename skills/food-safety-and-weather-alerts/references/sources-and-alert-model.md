# Sources and canonical alert model

Use this reference when choosing alert sources, writing an alert-source contract, or mapping source fields into the canonical model. Verification dates are point-in-time; recheck each endpoint before a production contract is approved.

## Source inventory

| Source | Agency | Delivery | Use | Verified in this skill | Notes |
|---|---|---|---|---|---|
| [openFDA food enforcement](https://open.fda.gov/apis/food/enforcement/) | FDA | JSON API at `https://api.fda.gov/food/enforcement.json` | Food recalls with classification, status, distribution, and codes | Endpoint and query syntax confirmed from openFDA pages; searchable field list confirmed | Public records from 2004 to present, updated weekly. Maximum 1,000 records per request. Query with `search`, `limit`, `skip`, and `count`. Rate limits and key guidance are not confirmed here. |
| [USDA FSIS recall API](https://www.fsis.usda.gov/science-data/developer-resources/recall-api) | USDA FSIS | JSON at `https://www.fsis.usda.gov/fsis/api/recall/v/1` | Meat, poultry, and processed egg recalls and public health alerts | Endpoint and field names from search results only; direct fetch returned HTTP 403 | Expect 403 for some automated clients. Confirm access and a descriptive User-Agent with the owner before enabling. |
| [FDA recalls, market withdrawals, and safety alerts](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts) | FDA | HTML table and XLSX export | Human-review feed for press notices | Page structure confirmed | No API and no classification column. Use the XLSX export or manual review. Do not scrape automatically. |
| [NWS API](https://www.weather.gov/documentation/services-web-api) | NWS | JSON at `https://api.weather.gov` | Active alerts by state, point, zone, and event; point-to-zone lookup | Base URL, User-Agent requirement, and `/points` fields confirmed; alert filter names confirmed from the OpenAPI spec | Rate limit is not public. On a limit error, back off and retry; the docs say retries typically succeed within about 5 seconds. Proxies hit limits sooner than direct clients. |
| [AirNow web services](https://docs.airnowapi.org/webservices/) | EPA and partners | JSON, requires API key | Current AQI and forecast by reporting area, ZIP, or coordinates | Key requirement and service names confirmed | Observations are preliminary. Store the key as a secret reference. Thresholds are not set in this skill. |

Not in scope for this skill: non-public or licensed recall feeds, retailer-restricted notices, and any feed whose terms prohibit the store use. Add them through `external-ingestion` after rights review.

## Fields by source

### openFDA food enforcement

Confirmed searchable and returned fields: `recall_number`, `event_id`, `classification`, `status`, `recalling_firm`, `product_description`, `product_type`, `product_code`, `reason_for_recall`, `code_info`, `more_code_info`, `product_quantity`, `distribution_pattern`, `voluntary_mandated`, `initial_firm_notification`, `recall_initiation_date`, `center_classification_date`, `report_date`, `termination_date`, `address_1`, `address_2`, `city`, `state`, `country`, `openfda`.

Mapping cautions:

- `product_code` is an FDA product classification code, not a GTIN or UPC. Never match it to item master GTIN.
- `code_info` is free text that often holds lot and code lists. Keep the raw text. Extract tokens only with reviewed patterns, and mark them as candidates.
- `distribution_pattern` is free text. Derive state codes only when the text names states explicitly; otherwise record `distribution_scope = unparsed` and treat it as a product-level scope.
- Status values are source-provided. Map them through a versioned crosswalk stored in the source contract. Do not hard-code a status list from memory.

### USDA FSIS recall API

Field names from search results (verify before use): `field_title`, `field_recall_number`, `field_recall_date`, `field_recall_url`, `field_summary`, `field_risk_level`, `field_recall_classification`, `field_recall_reason`, `field_product_items`, `field_states`, `field_establishment`, `field_processing`, `field_active_notice`, `field_last_modified_date`.

Filter names from search results: `field_states_id`, `field_year_id`, `field_closed_year_id`, `field_risk_level_id`, `field_recall_classification_id`, `field_recall_type_id`.

FSIS risk levels and classifications are a different scale from FDA Class I to III. Keep `source_classification_scale` in the canonical record and never sort mixed agencies on the raw value.

### NWS alerts and points

- Alerts: `https://api.weather.gov/alerts/active` with the filter parameters named in the spec, including `area`, `point`, `zone`, `event`, `severity`, `urgency`, and `certainty`.
- Point lookup: `https://api.weather.gov/points/{latitude},{longitude}`. Response properties used here: `forecastZone`, `county`, `gridId`.
- Alert response properties used here: `id`, `event`, `severity`, `headline`, `areaDesc`, `effective`, `expires`, `sent`.
- The gridpoint forecast (hourly temperature and humidity) is the likely source for a store-level heat index forecast. Its field names were not confirmed in this skill. Verify them against the spec before implementing; do not assume a `heatIndex` property.
- Unit codes use SI namespaces in the API. Convert Celsius to Fahrenheit with a versioned, explicit rule and store both values.

## Canonical alert model

One row per source alert version. Grain: `(source_agency, source_record_id, source_version)`.

| Field | Type | Meaning and rule |
|---|---|---|
| `alert_key` | string | Deterministic hash of `source_agency`, `source_record_id`, and `source_version`. |
| `source_agency` | string | `FDA`, `USDA_FSIS`, `NWS`, or `AIRNOW`. |
| `source_record_id` | string | `recall_number`, `event_id`, FSIS recall number, or NWS alert `id`. |
| `source_url` | string | Official URL to the record or notice. Required for every row. |
| `alert_family` | string | `food_recall`, `food_alert`, `weather_alert`, or `air_quality`. |
| `source_classification` | string | Raw classification as published, such as `Class I` or the FSIS risk level text. |
| `source_classification_scale` | string | Scale name, such as `FDA_CLASS` or `FSIS_RISK_LEVEL`. |
| `canonical_severity` | int | Derived by a versioned crosswalk; null when no crosswalk exists. Never a guess. |
| `status_source` | string | Status as published. |
| `status_canonical` | string | `active`, `terminated`, `completed`, `expired`, or `unknown`, from the versioned crosswalk. |
| `product_description` | string | Source text, retained. |
| `brand_names` | array | Parsed only when the source provides a separate field. |
| `reason_text` | string | Source reason text, retained. |
| `recalling_firm_raw` | string | Source firm name. |
| `recalling_firm_key` | string | Normalized key: uppercase, punctuation and spacing collapsed, trailing legal suffixes removed per [assets/supplier-suffixes.json](../assets/supplier-suffixes.json). Store that file's version with the key. |
| `codes_raw` | string | Source code text (openFDA `code_info`, FSIS establishment). |
| `lot_candidates` | array | Lot tokens extracted by reviewed pattern, each tagged with its extraction rule. |
| `gtin_candidates` | array | GTIN values from a structured field or reviewed pattern, with check-digit validation. |
| `distribution_scope_raw` | string | Source distribution text. |
| `distribution_states` | array | Two-letter states parsed deterministically, or empty. |
| `distribution_scope_basis` | string | `explicit_states`, `nationwide_text`, `unparsed`, or `not_provided`. |
| `recall_initiation_date` | date | Source date. |
| `report_date` | date | Source report date. |
| `source_published_at` | timestamp | When the source published or last changed the record. |
| `collected_at` | timestamp | When this pipeline fetched it. |
| `zone_ids` | array | NWS forecast zone IDs for weather alerts. |
| `area_desc` | string | NWS `areaDesc`. |
| `effective_at`, `expires_at` | timestamp | NWS `effective` and `expires`. |
| `payload_hash` | string | Hash of the canonical raw payload. |
| `raw_ref` | string | Landing table and row reference. |
| `contract_version`, `mapping_version` | string | Source contract and mapping versions in force. |

Quarantine any row missing `source_url`, `source_record_id`, or a usable date, and keep the reason code.

## Versioning and corrections

- Agencies revise recall records. Each revision becomes a new `source_version`; the earlier row stays.
- A termination or closeout is a new version, not a delete.
- NWS alerts are superseded by updates and cancellations with the same event lineage. Keep each alert `id` as delivered and derive the current state in a view.
- Keep `contract_version` and `mapping_version` on every row so a later rule change does not rewrite history.
