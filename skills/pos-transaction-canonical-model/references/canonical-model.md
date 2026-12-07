# Canonical POS model

The model is vendor-neutral. It is a target shape, not a copy of any POS vendor's schema or any member-only standard. Its machine-readable form is [assets/canonical-model.json](../assets/canonical-model.json). Change the JSON and bump `model_version` when a field, key, or grain changes.

## Entities and grains

| Entity | Grain | Key | Notes |
|---|---|---|---|
| `location` | site | `location_id` | Enterprise site from an approved crosswalk. Carries time zone. |
| `business_date` | operating day | `business_date` | Reporting day. Not always the calendar date (see cutover below). |
| `daypart` | site, daypart code, effective interval | `location_id, daypart_code` | Effective-dated operating periods. |
| `channel` | channel code | `channel_code` | `in_store`, `drive_thru`, `kiosk`, `delivery_marketplace`, `forecourt`, `mobile_order`, `pickup`, `phone`, `other`, `unmapped`. Source order-type codes reach this list only through a code map with an `unmapped` bucket. |
| `terminal` | site and source terminal | `location_id, terminal_source_id` | Register, kiosk lane, handheld, or pump controller. |
| `check` | source check per business date | `check_id` (derived) | Transaction header. One current row per source check. |
| `check_line` | check and line number | `check_line_id` (derived) | Sold item, combo component, fee, or fuel line. |
| `line_modifier` | line and modifier sequence | `line_modifier_id` (derived) | Option attached to a line. Price delta is separate from the line price. |
| `promotion` | source system and source promotion | `promotion_id` (derived) | Definition as seen on the check. |
| `check_discount` | discount application | `check_discount_id` (derived) | Scope is `check` or `line`. Links to a promotion when one exists. |
| `tender` | check and tender sequence | `tender_id` (derived) | A split tender is one row per sequence. Tips and change are columns here. |
| `tax_line` | check or line, jurisdiction, tax type | `tax_line_id` (derived) | Tax included or added is a flag, not a separate entity. |
| `pos_event` | source event | `event_id` (derived) | Void, refund, edit, reopen, close, tender adjust, reprint, no-sale. Append-only. |

## Keys and link keys

Source systems rarely give one global identifier for a check, so the model derives surrogate keys from natural keys:

- `check` natural key: `source_system`, `location_id`, `business_date`, `source_check_id`. A source check number can reset each business date, so `business_date` belongs in the key.
- Child rows (`check_line`, `line_modifier`, `tender`, `check_discount`, `tax_line`, `pos_event`) carry the parent natural key as link keys (`location_id`, `business_date`, `source_check_id`, plus `line_number` where relevant). The pipeline derives `check_id` and the child IDs from those keys. A source does not need to supply canonical IDs.
- `source_system` is always carried. Two sources can both issue check 1001, and they must not collide.
- Items use `item_source_id`. Do not assume a PLU, SKU, or item code is globally unique. Map it to an item master in a separate skill (for example `menu-item-master-data`) rather than inventing one here.

## Segment notes

- **QSR:** dayparts, drive-thru and kiosk channels, combo parent and component lines, and modifiers are the common cases. Modifier price deltas and combo pricing are the usual source of mismatches.
- **C-store:** `forecourt` channel and `fuel` lines add `fueling_position_source` and `fuel_grade_source`. Fuel grade maps to a canonical fuel product through a crosswalk owned by a fuel skill. Taxes can be per-gallon excise rather than percentage, so keep `tax_line.tax_type` explicit. Prepared food inside the store uses the same line and modifier model as QSR.
- Both segments: tender types that carry card data are represented only as tokenized references. See the restricted field list in the contract.

## Business date and cutover

A business date is the operating day, not the clock date. Many sites close after midnight. Two policies are supported:

- `mapped`: the source supplies the business date. Use this when the POS states it.
- `derived_from_cutover`: derive it from local event time and an approved cutover time such as `04:00`. The contract must state the cutover. Never guess it.

Store `event_ts_utc` in UTC. Keep local time only if it is needed to reproduce the derivation.

## Provenance columns

Every canonical row keeps:

- `source_system` and `source_check_id` (or source event ID);
- the mapping contract ID and version that produced it;
- the upstream table or file reference;
- event time (UTC) and ingestion time;
- the sequence value used for sequencing (see [late-and-edited-checks.md](late-and-edited-checks.md)).

## Relationship to NAXML and Conexxus silver

A Conexxus or NAXML silver table produced by [conexxus-naxml-ingestion](../../conexxus-naxml-ingestion/SKILL.md) is one more source. Treat it as a source with `origin: conexxus_naxml_silver`, and pin it to that skill's `contract_id` and `mapping_version`. Its silver grains (for example transaction or journal events) map onto `check`, `check_line`, `tender`, and `pos_event`. Do not re-parse the raw XML here, and do not map summary report grains onto transaction grains. The conexxus skill's domain guidance keeps summary and transaction grains apart. Keep that separation.
