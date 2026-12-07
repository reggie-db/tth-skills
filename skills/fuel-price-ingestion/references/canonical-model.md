# Canonical model

Use this model as the proposal baseline for fuel price data. It extends the shared provenance fields and run-audit tables from `external-ingestion`, so do not redefine those here. Remove tables that do not apply, and get approval for every field before deployment.

## Grain

`fuel_price_observation` has one row per source observation of one price, as the source delivered it. Its grain is:

> source, source record, site or geography, canonical grade, price type, and the observation or effective time the source states.

Rows are append-only. A correction is a new row that points to the row it supersedes. Current-state views are derived from the append-only table.

Do not mix price types in one measure. Street posted, rack, and retail survey averages answer different questions and need separate aggregates.

## Price types

| `price_type` | Meaning | Typical source | Grain |
|---|---|---|---|
| `street_posted` | Price a site posted or charged to the public at a given time | Own price sign, POS export | Site, grade, effective time |
| `retail_survey_average` | Average of surveyed or published retail prices over a period | Public government series, licensed survey | Geography (PADD, state, metro), period |
| `rack` | Wholesale price at a supply terminal, before retail margin | Licensed rack feed | Terminal, product, posting time |

Store the price type on every row. Never average across types.

## `fuel_price_observation`

| Column | Type | Notes |
|---|---|---|
| `observation_id` | STRING | Stable per source record and revision. |
| `source_slug` | STRING | Contract key. |
| `source_record_id` | STRING | Source's record identifier. |
| `price_type` | STRING | Controlled vocabulary above. |
| `site_key` | STRING | Internal site identifier from the crosswalk. Null for geography-level series. |
| `terminal_key` | STRING | Internal terminal identifier for rack rows. Null otherwise. |
| `padd` | STRING | Controlled PADD code when known. |
| `state` | STRING | Two-letter state code when known. |
| `h3_cell` | STRING | H3 cell at the approved resolution, when coordinates are licensed and approved for use. |
| `grade` | STRING | Canonical: `regular`, `midgrade`, `premium`, `diesel`, `e85`. |
| `grade_source_code` | STRING | Source's code, preserved. |
| `source_unit` | STRING | `usd_per_gallon`, `usd_per_liter`, or `cents_per_gallon`. |
| `source_price` | DECIMAL(18,6) | Value as delivered. |
| `tax_basis` | STRING | `included`, `excluded`, or `unknown`. Unknown blocks cross-type comparison. |
| `price_usd_per_gallon` | DECIMAL(18,6) | Derived with a versioned conversion. Never overwrites `source_price`. |
| `observed_at_utc` | TIMESTAMP | Time the source states the price was observed, posted, or effective. |
| `observed_at_semantics` | STRING | Source-stated meaning. Does not default to collection time. |
| `effective_at_utc` | TIMESTAMP | Nullable. Use for posted-price changes. |
| `received_at_utc` | TIMESTAMP | Time the row landed. Used for watermarks and point-in-time reads. |
| `logical_key` | STRING | Cross-source identity; see below. |
| `supersedes_observation_id` | STRING | Nullable. Set on corrections. |
| `dedup_status` | STRING | `current`, `duplicate`, `superseded`, `conflict`. `current` is the only status `fuel_price_current` returns. See [Current state and status terms](#current-state-and-status-terms). |
| `quality_status` | STRING | `accepted`, `warning`, `quarantined`. |
| `contract_version`, `mapping_version`, `conversion_version` | STRING | Provenance. |
| `raw_record_ref` | STRING | Pointer to the raw landing record. |
| `is_synthetic` | BOOLEAN | True only for generated fixtures. Must be false in production. |

## Crosswalks (effective-dated)

`site_crosswalk`: maps `(source_slug, source_site_id)` to `site_key` with `valid_from`, `valid_to`, `match_method` (`explicit`, `deterministic`, `reviewed`), and `reviewed_by`. Similarity scores may rank candidates but never auto-merge a site.

`grade_crosswalk`: maps `(source_slug, grade_source_code)` to `grade` with effective dates, plus `mapping_basis` (`source_documentation`, `sample_payload`, or `name_inferred`), `mapping_status` (`proposed` or `approved`), `approved_by` (a role), `valid_from`, and `valid_to`. Example source codes that must be verified per source: a survey code such as `REG`, a rack code such as `Unleaded`, and a register code such as `87`. These are not equivalent by name. Map each one explicitly. A grade code with no mapping is quarantined.

A name-based match is `mapping_basis = name_inferred`. Examples: `Super` to `premium`, or `Unleaded` to `regular`. It is always `mapping_status = proposed` until the data owner approves it. Show it as inferred in every output and table. Never write it as `match_method = 'explicit'`, and never describe it as confirmed. The contract validator rejects a deployable contract with any grade mapping that is not approved.

`geography_reference`: maps state to PADD with effective dates. Use the PADD table in [provider-patterns.md](provider-patterns.md). Do not infer PADD from city names or coordinates without an approved rule.

## Unit conversion

`unit_conversion` lists `from_unit`, `to_unit`, `factor`, `effective_from`, and `effective_to`. Conversions are versioned.

| From | To | Factor | Notes |
|---|---|---|---|
| `usd_per_liter` | `usd_per_gallon` | 3.785411784 | Liters per U.S. gallon. Multiply. |
| `cents_per_gallon` | `usd_per_gallon` | 0.01 | Divide by 100. |

Check the tax basis separately. A conversion changes units, not tax treatment. A rack price excluding tax cannot be compared with a street price including tax without an approved adjustment.

## Identity and deduplication

Use deterministic keys first:

1. **Per-source identity:** `(source_slug, source_record_id)`. A revision keeps the identity and gets a new `observation_id`.
2. **Logical identity across sources:** `logical_key`. For retail rows: `site_key | grade | price_type | observed_at_utc truncated to the approved precision`. For geography series: `padd | grade | price_type | period`.
3. **Exact payload hash:** detects re-delivery of the same content. It does not replace business identity.

The logical key deliberately excludes the price amount. If two sources report different prices for the same logical key, that is a conflict to resolve by policy, not a difference to hide by merging. A contract that puts a price field in the logical key is rejected by `validate_price_feed_contract.py`.

### Conflict policy

Write precedence as data with an owner and an effective date. Typical inputs:

- authoritative source for that price type, for example the retailer's own posting for own-site posted prices;
- latest correction that supersedes an earlier row;
- direct observation over republished or derived observation;
- steward decision recorded with a reason.

Losing rows stay in the table with `dedup_status` of `duplicate`, `superseded`, or `conflict`. Never delete them.

## Corrections and revisions

- A correction arrives as a new row with `supersedes_observation_id` set to the row it replaces.
- A correction is not a duplicate. It takes effect in the current view, but the original row remains for audit.
- A full-snapshot provider that republishes history yields many rows with the same logical key. Treat the latest snapshot as current only if the contract says `prefer_latest_snapshot`, and keep the earlier snapshots.
- A source that revises a price silently, without a correction marker, is a contract issue. Raise it with the provider and quarantine the change until the semantics are known.

### Syndicated copies of a superseded observation

A syndicated copy is another source's re-delivery of an observation. When the original has since been corrected, the copy may still carry the superseded price. That copy is not a duplicate of the current row, and it is not a merge candidate. Classify it this way:

| Copy's price | Original's state | Status of the copy | Notes |
|---|---|---|---|
| Equals the current correction | Superseded | `duplicate` of the `current` row | Same value; nothing to review. |
| Equals the superseded value | Superseded | Set by `deduplication.superseded_copy_policy` | See the two options below. |
| Matches neither | Any | `conflict` | Route to the conflict policy. Never merge. |

For a copy that equals the superseded value, the contract must name one treatment before deployment:

- `treat_as_superseded`: `dedup_status = superseded`, with `supersedes_observation_id` set to the correction that replaced the original. The copy never becomes `current` and is not counted as a conflict.
- `route_to_conflict`: `dedup_status = conflict`, with the correction referenced in the review queue. A steward decides.

Until the contract names one, treat such a copy as `conflict`. That is the safe default because nothing is merged and nothing is hidden. The validator blocks a deployable contract that leaves `superseded_copy_policy` unresolved. The data owner approves the choice.

### Current state and status terms

- `current` is the one term for "the row the current view returns". It is not a result of a duplicate contest. A correction chain's latest row is `current` too. Do not use `winner` or any other synonym in tables, views, or docs.
- `duplicate`: a syndicated copy of a `current` row with the same price. Excluded from the current view.
- `superseded`: a row replaced by a correction, or a copy of one that the contract treats as superseded. Excluded from the current view.
- `conflict`: rows with the same logical key and different prices, with no approved precedence. Excluded from the current view until a steward decides. Counted and shown in monitoring.
- `fuel_price_current` returns `dedup_status = 'current'` only, one row per logical key.

## Late and out-of-order arrivals

- `received_at_utc` is always later than or equal to `observed_at_utc`. A row where it is earlier goes to quarantine as a timestamp error.
- Incremental processing uses `received_at_utc` as the watermark. Rows that arrive late are still included, because the watermark follows arrival, not observation.
- Point-in-time questions ("what did the feed say on the Monday of week 36?") filter on `received_at_utc <= as_of`. Current-state questions use the correction chain.
- Late rows from a prior period can change a benchmark. Recompute dependent aggregates for the affected period and log the recompute in run audit.

## Quarantine

Quarantine rather than drop:

- unmapped site, grade, or PADD;
- unknown source unit or missing conversion;
- missing or unparseable observed time;
- `received_at_utc` before `observed_at_utc`;
- negative or zero price, or a value outside the approved domain range;
- a correction whose target does not exist;
- an extreme value flagged for review (an outlier flag is a review signal, not an automatic rejection).

Retain the raw reference, rule name, rule version, reason code, and review status, as in `external-ingestion`.

## Synthetic fixtures

The generator in `scripts/generate_synthetic_fuel_prices.py` produces rows with `is_synthetic = true`, syndicated duplicates, corrections, unit variants, and late arrivals. Use those rows only in tests, demos, and evals. Production tables must reject `is_synthetic = true` with an expectation.
