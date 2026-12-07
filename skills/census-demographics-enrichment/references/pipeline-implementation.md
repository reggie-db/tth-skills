# Pipeline implementation

Use this reference after the request contract and catalog are approved. Source governance, raw landing, run audit, and the monitoring dashboard follow [`external-ingestion`](../../external-ingestion/SKILL.md). This file adds the Census-specific parts.

## Order of work

1. Validate the approved catalog and contract without `--allow-draft`.
2. Create the Census source contract through `external-ingestion`: one contract, one credential reference, one set of stop conditions.
3. Land a bounded pull: one state, one geography level, one table group. Reconcile counts.
4. Build silver with MOE and sentinel handling. Test the sentinel and MOE rules on the bounded sample.
5. Join to H3 and allocate. Check the reconciliation checks in [location-joining-and-h3.md](location-joining-and-h3.md).
6. Add UC comments, then propose the metric view. Deploy only after approval.
7. Schedule refreshes only at a new vintage or on an owner-approved cadence.

## API calls

The Census Data API takes a `get` list of variables and a `for` and optional `in` geography. The user guide describes this form. Source: https://www.census.gov/data/developers/guidance/api-user-guide.html (fetched 2026-12-04). Example shape, with the key left as a runtime value:

```text
https://api.census.gov/data/2024/acs/acs5?get=NAME,B19013_001E,B19013_001M&for=zip%20code%20tabulation%20area:*&key=<RESOLVED_AT_RUNTIME>
```

Rules for every call:

- Resolve the key from the approved secret store at runtime. Never write it to a file, a table, a log line, or a URL that is stored.
- Log the URL with the `key` parameter removed. Store only the redacted URL in raw landing.
- Request only the variable IDs listed in the approved metric IDs. Take the estimate and MOE IDs from the catalog, and add their `M` pairs for every estimate.
- Split large requests by state and by geography level to stay within the request limits. The limits were not verified in this build; check the user guide before choosing the batch size.
- Treat an HTML response, a redirect to a `missing_key` page, or a non-JSON body as an authentication error, not as an empty result.
- Treat an empty array or a sentinel as data, not as failure. Record the count of sentinel values per run.
- Retry only transient HTTP errors, with exponential backoff and jitter, and stop after an approved maximum. Record the retry count in the run audit.

## Table layers

### Bronze: raw responses

`census_acs_raw`

| Column | Type | Notes |
|---|---|---|
| `raw_record_id` | STRING | Generated identifier. |
| `run_id` | STRING | Shared with the run audit. |
| `dataset`, `vintage_year` | STRING, INT | For example `acs5`, 2024. |
| `geography_level`, `geography_filter` | STRING | Level and the state or county filter used. |
| `request_url_redacted` | STRING | URL without the `key` parameter. |
| `http_status` | INT | Response status. |
| `payload` | VARIANT | The JSON array of rows as returned. |
| `payload_hash` | STRING | Detects a re-delivered response. |
| `collected_at` | TIMESTAMP | UTC. |

Do not update a raw row. Append a new one for each pull.

### Silver: one row per area, vintage, and variable

`census_acs_estimate`

| Column | Type | Notes |
|---|---|---|
| `geography_level` | STRING | `zcta`, `tract`, `block_group`, `county`. |
| `geography_id` | STRING | GEOID as returned, typed as a string to keep leading zeros. |
| `geography_vintage` | STRING | Boundary year. |
| `vintage_year`, `dataset` | INT, STRING | Pinned vintage. |
| `metric_id` | STRING | Catalog metric. |
| `variable_id` | STRING | Estimate ID from the catalog. |
| `estimate_raw` | STRING | Original value, so sentinels stay visible. |
| `moe_raw` | STRING | Original MOE value. |
| `estimate` | DECIMAL(18,4) | Null for sentinel estimates. |
| `moe` | DECIMAL(18,4) | Null when the MOE is unavailable. Zero for controlled estimates. |
| `sentinel_flags` | ARRAY<STRING> | Flags from `clean_value`. |
| `cv_percent` | DOUBLE | Null when not computable. |
| `reliability` | STRING | `high`, `medium`, `low`, or `unknown`, using the approved cut-offs. |
| `universe` | STRING | From the catalog. |
| `run_id`, `catalog_version` | STRING | Provenance. |

Metrics that are sums or shares get one additional row per metric with the derived MOE. Keep the derivation method in a column, `moe_method`.

### Gold: trade-area metrics

`trade_area_demographics`

| Column | Type | Notes |
|---|---|---|
| `site_id` | STRING | From the approved site table. |
| `h3_resolution` | INT | Recorded parameter. |
| `k_ring` | INT | Recorded parameter. |
| `allocation_method` | STRING | `area_weighted`, `population_weighted`, or `none`. |
| `metric_id` | STRING | Catalog metric. |
| `value` | DECIMAL(18,4) | Allocated count, recomputed share, or a flagged published statistic. |
| `moe` | DECIMAL(18,4) | Derived or published, with the rule in `moe_method`. |
| `cv_percent`, `reliability` | DOUBLE, STRING | As above. |
| `covered_weight_share` | DOUBLE | Share of the trade area with a matching area. |
| `vintage_year`, `geography_vintage`, `catalog_version` | mixed | Provenance. |
| `approximation_note` | STRING | Standard text that describes the approximation. |

Keep site coordinates in the site table, not in the gold table, unless the owner approves them for that output.

### Quarantine

`census_enrichment_quarantine`

Retain the raw reference, the reason code (for example `missing_coordinate`, `unknown_geography`, `auth_error`, `non_numeric_value`), the run ID, and the review status. Do not drop rows silently.

## Unity Catalog comments

Add a table comment that states the source (U.S. Census Bureau, ACS 5-year), the vintage, the MOE meaning (90 percent confidence), the area-only use restriction, and the attribution text from the contract. Add column comments for `moe`, `reliability`, `sentinel_flags`, and `allocation_method`. Keep comments free of secrets, customer names, and workspace identifiers.

## Metric view

A metric view for trade-area KPIs is optional. Create it only after the owner approves, and follow the `databricks-metric-views` skill for the definition. Expose the reliability and MOE alongside each measure, and do not expose a measure that has no MOE rule.

## Tests

Keep tests offline. Use recorded synthetic fixtures for responses, not live API output. The tests in this skill cover:

- MOE arithmetic and the handbook sum example (`tests/test_census_moe.py`);
- sentinel mapping, `Varies` handling, and controlled MOE zero;
- catalog and contract validation, including secret and placeholder rejection (`tests/test_validate_census_enrichment.py`).

Add pipeline tests in the target project for:

- the redaction of the `key` parameter in logs and raw rows;
- idempotent reload of the same vintage and geography;
- join coverage for a synthetic set of sites with known cells;
- allocation totals against a hand-computed example;
- a vintage change, where the label check must fail the run.

## Monitoring

Publish run-level metrics through the `external-ingestion` monitoring view: rows requested and received, sentinel counts by flag, authentication errors, unmatched sites, and the share of metrics in each reliability class. Do not publish raw payloads or any site-level detail in the dashboard. Set freshness and error targets with the owner. Until then, show the metric without a healthy or unhealthy label.

## Operations

- Refresh when a new ACS 5-year vintage is published, after checking the latest vintage in the metadata.
- Freeze a vintage once it is used in a published output. Do not overwrite it. Add the new vintage as a new set of rows.
- When the catalog changes, bump `catalog_version` and rerun the validator. Old gold rows keep the old version.
- Rotate the Census key through the secret store. Test the new key with one small data call, and redact the key from any logged response.
- Stop the run on repeated authentication errors, an unexpected redirect host, a label change for an approved variable, or an unexplained drop in row count.
