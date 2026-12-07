---
name: census-demographics-enrichment
description: >-
  Governed U.S. Census demographic enrichment for location analytics. Pulls ACS 5-year (and 1-year when the geography allows) estimates from the Census Data API at ZCTA, tract, block group, and county level, keeps margins of error and reliability flags, handles sentinel values and vintage changes, and joins area metrics to store or site coordinates through H3 cells with documented allocation limits. Use for trade-area, site-selection, store-similarity, and franchise benchmarking inputs. Aggregate, area-level use only.
metadata:
  category: Location analytics
  summary: "Turn Census ACS estimates into governed, MOE-aware area metrics for trade areas and site work."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Census Demographics Enrichment

## Overview

Build a governed package that brings public Census demographic estimates into Databricks as area-level metrics a trade-area or site model can use. The package keeps every estimate with its margin of error, labels reliability, records the vintage and universe of each variable, and joins area metrics to store or candidate-site coordinates through H3 cells with explicit approximation limits.

Census data is a context input, not a measurement of any store's customers. Estimates describe residents of a geography in a sample-based survey period. They are not guest counts, traffic counts, or customer characteristics. Use them to compare areas, not to describe, score, or make decisions about individuals.

Ask before assuming. Do not call the Census API, create workspace resources, or join to store or site data until the user approves the request contract, the variable list, the geography and vintage, the location-join method, and the reliability cut-offs.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Call a Census data endpoint (any request that returns estimates, not variable metadata) without a key resolved at runtime from an approved secret scope or connection. Metadata lookups such as `variables.json` need no key and are allowed.
- Ask the user to paste, type, or send a Census API key in chat, a notebook, a file, or a URL. Tell them to store it with the secret CLI and give only the scope and key names.
- Use a Census variable ID, table, label, or universe that is not in `assets/variable-catalog.json`. Propose an addition through a catalog version bump instead.
- Use ACS 1-year estimates for tract, block group, or ZCTA geographies, or for any area below the 65,000 population threshold without a checked population figure.
- Describe, score, or profile an individual, household, customer, loyalty member, or employee from area estimates, or link area estimates to individual records to do so.
- Use demographic variables to target, exclude, price, staff, or prioritize service for people, or to infer a protected characteristic of anyone.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## Scope and Segment Use

- Works for both QSR and c-store. The segment changes which variables are suggested by default, not the rules.
- In scope: ACS 5-year and 1-year estimates, 2020 Census counts, TIGER/Line and cartographic boundaries for geometry, and a ZIP-to-tract allocation when the owner approves a crosswalk.
- Out of scope in v1: LODES workplace data and other daytime-population sources, drive-time or routed trade areas, customer-level enrichment, and any use of Census data to infer protected characteristics of individuals.

## When to Use

Use this skill when the user needs to:

- add population, household, income, age, commute, vehicle, housing, or education context to store or site analysis;
- build H3 or radius-based trade areas and allocate area estimates to them;
- compare store catchments or find analog stores using demographic context;
- prepare a franchise benchmark that normalizes peer units by area context;
- document how a Census-derived metric was computed, including its MOE and vintage;
- evaluate whether a ZIP-level question can be answered from ZCTA data.

Do not use this skill to estimate a store's customer demographics, to profile loyalty or app members, to target or exclude people by protected characteristics, or to infer any individual's characteristics from area data. Do not use it for real-time or intra-day daytime population; the ACS measures residence, not presence.

## Prerequisites

Collect or confirm the following before any live call:

- A Census API key held in an approved secret scope or connection. Never paste the key into chat, a notebook, a URL in a log, or a contract. The Census Data API requires a key for data queries.
- Acceptance of the Census API terms of service by the owner, plus the attribution text to display.
- The approved purpose and the decision it supports, and confirmation that use is aggregate and area-level.
- The target geographies, the vintage (default: latest 5-year), and the list of catalog metric IDs.
- The store or site table: stable IDs, latitude, longitude, coordinate reference (WGS84 expected), and the date the site was active.
- The target catalog, schema, owners, and readers, with a classification for each output.
- The reliability cut-offs and minimum-sample policy the owner approves. The catalog's 12 and 40 percent CV cut-offs are a parameter, not an approved standard.

Read [references/sources-and-geography.md](references/sources-and-geography.md) for source selection, vintages, geography, and the terms summary. Read [references/variable-catalog-and-moe.md](references/variable-catalog-and-moe.md) before choosing variables. Start from [assets/enrichment-request.template.json](assets/enrichment-request.template.json).

## Quick Start

1. Confirm the approved purpose, geography level, vintage, and metric IDs with the user.
2. Copy the request template and fill only the fields you know. Leave the rest as `replace_with_*` placeholders.
3. Validate the draft against the approved catalog:

   ```bash
   python3 skills/census-demographics-enrichment/scripts/validate_census_enrichment.py \
     path/to/enrichment-request.json --allow-draft
   ```

4. Validate the catalog on its own when you change it:

   ```bash
   python3 skills/census-demographics-enrichment/scripts/validate_census_enrichment.py \
     skills/census-demographics-enrichment/assets/variable-catalog.json --allow-draft
   ```

5. Resolve every decision and placeholder with the owner. Then validate without `--allow-draft`. The shipped catalog is a curated draft and is not deployable until its owner approves it.
6. Use `scripts/census_moe.py` to check MOE arithmetic and sentinel handling for a sample of responses before the pipeline is built.
7. Create the source contract for the Census API through the [`external-ingestion`](../external-ingestion/SKILL.md) skill, then run the bounded pull and reconciliation described in [references/pipeline-implementation.md](references/pipeline-implementation.md).

## Workflow

### 1. Route the source through external-ingestion

Treat the Census Data API as one external source. Use `external-ingestion` for:

- the source contract, rights and terms record, credential reference, and stop conditions;
- immutable raw landing of each API response with run audit (request count, error class, row counts, vintage);
- the monitoring dashboard for freshness and failed runs.

Do not repeat that work here. This skill adds the Census-specific rules: the variable catalog, MOE and sentinel handling, geography and vintage rules, and the location join.

### 2. Choose the product, vintage, and geography

- Default to ACS 5-year. It covers all areas and is the only ACS product available at ZCTA, tract, and block group level for most tables.
- Use ACS 1-year only for county geography with 65,000 or more population, and only when recency matters more than precision. ACS 1-year is not published for ZCTAs, tracts, or block groups; the validator rejects `acs1` at those levels whatever the population check says. Record the population check and its evidence in the contract.
- Use the 2020 Decennial count for a population cross-check, not as a substitute for ACS income or commute data.
- Check the latest published ACS 5-year vintage at each refresh. Do not assume it. Vintage lists at `https://api.census.gov/data.json` need no key. At check time (2026-12-04) the list ended at 2024, and a 2025 5-year variables endpoint returned not found. Record the check date with the vintage you pin.
- Use ZCTA as the ZIP-like geography. A ZCTA is a Census approximation of USPS ZIP areas, not the ZIP itself.

Read [references/sources-and-geography.md](references/sources-and-geography.md) for the full rules.

### 3. Select variables from the catalog only

- Use `metric_id` values from [assets/variable-catalog.json](assets/variable-catalog.json). Never invent a Census variable ID, table, or label.
- Each catalog entry lists its estimate IDs, the derived MOE method, the universe, its dollar basis, its sentinel exposure, and the vintage on which the labels were checked.
- If a needed concept is not in the catalog, stop and propose an addition with the table ID, the variable IDs, the universe, and the MOE method, all checked against the Census metadata for the vintage. Add it through a catalog version bump.

### 4. Keep margins of error and flags

- Store the raw estimate, its MOE, the derived MOE when the metric is a sum, share, or ratio, and the CV-based reliability flag.
- Derive MOEs for sums, shares, and ratios with the formulas in [references/variable-catalog-and-moe.md](references/variable-catalog-and-moe.md). Do not publish a sum without its MOE.
- Never derive an MOE for a median, a Gini index, or a per-capita mean from components. Use the published MOE only.
- Convert every negative sentinel to null with the treatment documented in the catalog before any arithmetic. Flag, do not silently coerce, non-numeric values such as `Varies`.

### 5. Join areas to locations

- Convert store and candidate-site coordinates to H3 cells at a stated resolution. The default for trade areas is resolution 8, about 0.53 km average edge length.
- Build the trade area as a k-ring around the site cell, or as a radius-based set of cells. Record the k value and the approximate reach.
- Allocate each area estimate to the trade area by area overlap or population weight, and record which method was used.
- Disclose the approximation. A trade area is an H3 approximation of a catchment, not a drive-time or routed boundary.

Read [references/location-joining-and-h3.md](references/location-joining-and-h3.md) before writing the join.

### 6. Publish governed tables

- Bronze: raw API responses with request metadata and no key in the stored URL.
- Silver: one row per geography, vintage, metric, and variable, with estimate, MOE, sentinel flags, and reliability. Typed, deduplicated, and reconciled to the catalog.
- Gold: trade-area and site metrics after allocation, with the allocation method, the approximation parameters, and the MOE for each metric.
- Add UC table and column comments that state the vintage, universe, MOE meaning, and the non-individual use restriction.
- Create a metric view for trade-area KPIs only after the user approves it. Follow the `databricks-metric-views` skill for definitions.

Read [references/pipeline-implementation.md](references/pipeline-implementation.md) for table shapes and tests.

### 7. Validate before use

Before any output is used:

- check that every requested geography returned rows for the chosen vintage;
- reconcile the total population across geographies with the 2020 count for a sample of ZCTAs, and explain any gap;
- check that sentinel rows are nulled and flagged, not averaged;
- confirm that sums carry derived MOEs and that medians carry only published MOEs;
- verify the vintage label for each dollar metric and that no cross-vintage comparison is made without deflation;
- confirm the allocation method and H3 parameters are recorded on each gold row.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `purpose` | yes | One of `trade_area_scoring`, `site_selection`, `store_similarity`, `franchise_benchmark`, or `context_only`. |
| `census_api_key_reference` | yes | Secret scope, connection, or secret manager reference name. Never the key. |
| `dataset` / `vintage_year` | yes | `acs5` by default. `acs1` only for county geography, with `population_threshold_checked` true and `population_threshold_evidence` naming the population figure checked. |
| `geography.levels` | yes | Any of ZCTA, tract, block group, county. |
| `zip_definition` | yes | `zcta` by default. `usps_zip` requires an approved crosswalk. |
| `metric_ids` | yes | Catalog metric IDs only. |
| `reliability_cv_max_percent` | yes for deployment | Owner-approved CV cut-off. |
| `h3_resolution` | yes | Integer 0 to 15. Default 8 for trade areas. |
| `k_ring` | yes | Grid distance around the site cell. Default 1. |
| `allocation` | yes | `area_weighted`, `population_weighted`, or `none`. |
| `min_group_size_policy` | yes for deployment | Owner decision on suppressing or flagging small or low-reliability results. |

## Expected Outputs

- approved request contract with a valid catalog reference and no secret values;
- raw, silver, and gold tables with stated vintage, universe, MOE, sentinel flags, and reliability;
- H3 trade-area table with the k value, resolution, allocation method, and approximation notes;
- UC comments and, when approved, a metric view for trade-area KPIs;
- a validation report covering geography coverage, sentinel handling, MOE derivation, and vintage checks;
- a runbook covering refresh at each new vintage, catalog version changes, and the terms-of-use obligations.

## Troubleshooting

| Symptom | Response |
|---|---|
| The API responds with a missing-key redirect | Check that the key reference resolves at runtime. Do not print the key or paste it into a ticket. |
| A ZCTA returns -666666666 or -999999999 | Treat the estimate and MOE as unavailable. Show the row as not enough sample, not zero. |
| A tract returns a median of `Varies` | Flag as an open-ended median. Do not convert to a number. |
| A sum's MOE looks too small | Confirm the root-sum-squares rule was used and that every component's MOE was present. |
| Income rose sharply across vintages | Check the dollar basis in the label. Deflate before comparing. |
| A variable ID disappears or changes label | Stop the refresh. Compare the label in the new vintage's metadata and bump the catalog version. |
| Store coordinates fall outside the region of ZCTAs | Record the unmatched rows in quarantine. Do not assign them to the nearest area. |
| ZIP totals do not match ZCTA totals | ZCTAs approximate ZIPs. Use ZCTA and document the difference, or stop and request an approved crosswalk. |

## Guardrails

- Aggregate, area-level use only. Never use Census estimates to infer the characteristics of an individual, household, or customer, and never link area estimates to individual loyalty, app, or employee records to do so.
- Never use demographic variables to target, exclude, price, staff, or prioritize service for people, or in any way that discriminates on protected characteristics. Keep demographic context out of any individual-level decision.
- Comply with the Census Bureau API terms of service: no identification of any individual, business, or household; no combination that identifies an entity; attribution displayed where data is shown; no misrepresentation of the source.
- Never store the Census API key in a contract, notebook, source file, URL in logs, table, or dashboard. Redact the `key` query parameter in every log and raw record.
- Keep the catalog as the only variable source. Do not invent IDs, labels, universes, or vintages.
- Do not treat the ACS as a count of store guests, residents who shop at a location, or workers present at a site. It measures residence and survey-based estimates.
- Do not publish a sum, share, or ratio without its MOE, and do not publish a reliability label the owner has not approved.
- Keep the H3 and k-ring trade area labeled as an approximation. Do not present it as a drive-time or legal boundary.
- Do not add customer, prospect, or workspace identifiers to examples, fixtures, evals, or catalog metadata.
- Require user approval before workspace writes, metric view creation, schedules, or any change to an approved catalog or contract.

## References

- [Sources, vintages, and geography](references/sources-and-geography.md)
- [Variable catalog, margins of error, and sentinels](references/variable-catalog-and-moe.md)
- [Location joining and H3 trade areas](references/location-joining-and-h3.md)
- [Pipeline implementation](references/pipeline-implementation.md)
- [Variable catalog](assets/variable-catalog.json)
- [Request contract template](assets/enrichment-request.template.json)
- [External ingestion skill](../external-ingestion/SKILL.md)
