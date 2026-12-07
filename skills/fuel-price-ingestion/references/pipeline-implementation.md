# Pipeline implementation

Use this reference after the contract and canonical model are approved. It describes the fuel-specific layers. Collection, run audit, credentials, bundle layout, and deployment follow `external-ingestion`:

- [external-ingestion pipeline implementation](../../external-ingestion/references/pipeline-implementation.md)
- [external-ingestion security and operations](../../external-ingestion/references/security-and-operations.md)

## Collection path by provider

| Provider pattern | Collection path |
|---|---|
| Public government API | Scheduled Python task calls the approved route, lands the raw JSON, then triggers the pipeline. Respect the API key and rate guidance. |
| Licensed survey or rack feed delivered as files | Files land in an approved Unity Catalog Volume. Auto Loader picks them up inside the pipeline. |
| Licensed feed delivered by API | Same as the public API path, with the license's rate and use limits written into the contract. |
| Retailer POS or price-sign export | Files land in a Volume from the store systems or back office. Auto Loader picks them up. Conexxus or NAXML XML follows `conexxus-naxml-ingestion`. |

Land raw content first and parse afterward. Do not write normalization logic into the collector.

## Layers

1. **`fuel_price_bronze`.** Streaming table over the raw landing location. Auto Loader reads new files and keeps unexpected fields in `_rescued_data`. Store the raw payload as received.
2. **`fuel_price_typed`.** Typed staging view or streaming table. It applies only the source-specific field names and types from the contract.
3. **`fuel_price_mapped`.** Joins the approved `site_crosswalk`, `grade_crosswalk`, `geography_reference`, and `unit_conversion`. Unmapped rows go to quarantine.
4. **`fuel_price_observation`.** Append-only canonical table. Each row keeps `source_price`, `source_unit`, `tax_basis`, and the derived `price_usd_per_gallon`.
5. **`fuel_price_current`.** Derived view. Applies the correction chain, the duplicate and syndicated-copy rules, and the conflict policy, and sets `dedup_status`. It returns `dedup_status = 'current'` rows only. The status vocabulary is defined in [canonical-model.md](canonical-model.md#current-state-and-status-terms).
6. **`fuel_price_quarantine`.** Rows that failed a rule, with the rule name, reason code, and review status.
7. **Aggregates.** PADD and state medians with an approved minimum site count, materialized only after the canonical rows are stable.
8. **Monitoring views.** Described in [monitoring-and-use-cases.md](monitoring-and-use-cases.md).

Use append flows when several sources feed one canonical streaming table. Do not write a streaming `UNION` across sources.

Pipeline concepts (streaming tables, materialized views, and flows) are described in the Databricks pipeline concepts page. Append flows are among the flow types listed there.

## Auto Loader

Auto Loader uses the `cloudFiles` source. With Lakeflow pipelines, the pipeline manages the schema and checkpoint, so the job does not pass a `cloudFiles.schemaLocation` for managed pipeline tables. Unexpected fields go to `_rescued_data`, and the pipeline keeps them rather than dropping them. Monitor `_rescued_data` as a schema-drift signal.

Example shape. Replace the path with the approved volume. Confirm the exact SQL form against the current pipeline SQL reference before deploying, because this example was not checked verbatim.

```sql
CREATE OR REFRESH STREAMING TABLE fuel_price_bronze
AS SELECT *
FROM STREAM read_files(
  '<approved-landing-volume-path>',
  format => 'json'
);
```

## Expectations

Expectations are declared on the table with `CONSTRAINT ... EXPECT (...)` and an action. The three actions are `WARN` (the default), `ON VIOLATION DROP ROW`, and `ON VIOLATION FAIL UPDATE`, per the pipeline expectations documentation.

Use these rules as a baseline. Thresholds come from the approved contract. Do not invent them.

| Rule | Action | Notes |
|---|---|---|
| `source_record_id` and `observed_at_utc` not null | `DROP ROW` to quarantine | Without them the row cannot be placed. |
| `received_at_utc >= observed_at_utc` | `DROP ROW` to quarantine | Timestamp order error. |
| `grade` in the canonical list | `DROP ROW` to quarantine | Unmapped grades are not silently kept. |
| `source_unit` has a conversion | `DROP ROW` to quarantine | Missing conversion. |
| `price_usd_per_gallon` within approved domain | `DROP ROW` to quarantine, plus a warning metric | Domain bounds come from the contract. |
| `is_synthetic = false` for production tables | `FAIL UPDATE` | Keeps generated fixtures out of production. |
| `_rescued_data` is null | `WARN` | Schema-drift signal, not a rejection. |
| Contract version and mapping version present | `FAIL UPDATE` | Provenance is required. |

Example of the expectation syntax, using the verified form:

```sql
CONSTRAINT observed_at_present EXPECT (observed_at_utc IS NOT NULL) ON VIOLATION DROP ROW,
CONSTRAINT not_synthetic_in_production EXPECT (is_synthetic = false) ON VIOLATION FAIL UPDATE
```

Use `WARN` for soft quality checks, `DROP ROW` only for rows proven unusable and kept in quarantine, and `FAIL UPDATE` for a contract violation that would corrupt downstream state.

## Conversions and derived values

- Convert with the `unit_conversion` table, joined on the effective date of the observation, never with a constant in code.
- Keep `source_price` and `source_unit` next to `price_usd_per_gallon`.
- Keep the conversion version on each row, so a changed factor can be traced and reprocessed.

## Tests

Run these before any bounded sample:

1. Contract validation without `--allow-draft`.
2. Unit tests for the grade crosswalk, unit conversion, PADD mapping, and correction chain, using synthetic fixtures from `scripts/generate_synthetic_fuel_prices.py`.
3. A duplicate fixture. Two sources, same logical key, same price. Expect one `current` row and one `duplicate` row.
4. A conflict fixture. Two sources, same logical key, different prices. Expect `dedup_status = conflict` and no merge.
5. A correction fixture. Expect the superseded row to leave the current view with `dedup_status = superseded`, and to stay in the table.
6. A late-arrival fixture. Expect the row to appear in point-in-time reads for its received date.
7. A rack unit fixture. Dollars per liter converted to dollars per gallon matches the factor.
8. A superseded-copy fixture. A mirror copy of a corrected original carries the superseded price. Expect the status the contract's `superseded_copy_policy` names (`superseded`, or `conflict` until approved), and never `current`. The generator does not produce this case, so write this fixture by hand from a copy of a corrected row.

## Operating notes

- Collection and pipeline runs use separate identities. Give the pipeline read access to raw landing and write access only to its target schema.
- Recompute aggregates for an affected period after a late correction, and record the recompute in run audit.
- A dashboard query that touches the canonical table must use the monitoring views, not raw rows.
