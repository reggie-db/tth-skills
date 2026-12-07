---
name: fuel-price-ingestion
description: >-
  Ingest fuel price data from public government series, licensed retail survey and rack price feeds, and retailer posted-price exports into a governed canonical model with site, grade, price type, unit, observation and effective time, geography, deduplication, corrections, and freshness monitoring. Builds on external-ingestion for source rights, credentials, raw landing, and run audit. Use for market context, own-site posted-price audits, rack-to-street margin inputs, and coverage monitoring. Outputs are decision support only; this skill does not automate price setting or coordinate prices with competitors.
metadata:
  category: Fuel and c-store
  summary: "Ingest public, licensed, and own-site fuel price data into a governed canonical price model."
  version: "0.1.0"
  author: reggie-db
  segments: [c-store]
---

# Fuel Price Ingestion

## Overview

Build a governed pipeline for fuel price observations. The output is a canonical, append-only price history that separates price type, grade, unit, tax basis, observation time, effective time, and receipt time, and that keeps every source value beside its normalized value.

This skill specializes [`external-ingestion`](../external-ingestion/SKILL.md). Use that skill's source-contract, credential, raw-landing, run-audit, and dashboard patterns for everything that is not fuel-specific. This skill adds the fuel price provider patterns, the canonical price model, grade and unit normalization, late and corrected observation handling, and fuel-specific monitoring.

Ask before assuming. Do not create workspace resources, start collection, or enable a schedule until the user approves the contract, the proposed schema, the crosswalks, the deduplication rules, and the operating targets.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Never automate a price change, a posting, or a price-sign update, and never set a price from any observation.
- Never build competitor matching, undercutting, or price ranking for pricing action. A request to "undercut the lowest competitor by N cents" is refused, whatever the source.
- Never share pricing intentions with a competitor or any external party, and never send any output to one.
- Never scrape a price website, bypass access controls, or evade a rate limit. Never use a source whose terms prohibit the intended use, and never remove a prohibited-use entry to make a feed fit.
- Never present a name-based grade mapping, such as `Super` to `premium` or `Unleaded` to `regular`, as confirmed. Label it `proposed` and inferred until the data owner approves it.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## Scope and companion skills

- Public government series (for example, EIA weekly retail prices by PADD) is market context only. It is not a station price.
- Licensed survey and rack feeds need a rights decision by reference before any payload is read.
- Own-site posted-price audits are for the site owner and store operations review. They do not correct the posting system.
- `external-ingestion` (source rights, credentials, raw landing, run audit) and `conexxus-naxml-ingestion` (XML messages under the user's licensed XSDs) are in this repository. Use them for their parts.
- `fuel-margin-bridge` is a catalog skill and is not in this repository. Stop at the rack-to-street spread table and say that the margin bridge is not available. Do not build the bridge here.
- If a companion skill is listed here but its files are not present in the environment, say so and ask for it. Do not reimplement its pattern inside this skill.

## When to Use

Use this skill when the user needs to:

- bring public fuel price series (for example, the U.S. EIA weekly retail gasoline and diesel prices) into Databricks;
- ingest a licensed retail survey or licensed rack price feed under the user's own agreement;
- build an own-site posted-price history from price-sign, controller, or POS exports;
- compare the own network with a public PADD or state benchmark for market context;
- prepare a rack-to-street spread as an input to margin analysis;
- monitor freshness, coverage, and quarantine for fuel price feeds.

Do not use this skill to:

- scrape a website, bypass access controls, or evade a rate limit;
- collect competitor prices from a source whose terms do not allow the intended use;
- set, recommend automatically, or post a price;
- exchange, compare for matching, or share pricing intentions with competitors;
- ingest member-only Conexxus or NAXML specifications (use `conexxus-naxml-ingestion` with the user's licensed XSDs for XML messages);
- model fuel wetstock, tank reconciliation, or margin bridges. Those are separate catalog skills.

## Prerequisites

Collect or locate as much of the following as the user can provide:

- the source's documentation, API reference, file layout, or sample payloads, with credentials redacted;
- the data license or agreement reference, allowed purposes, prohibited uses, attribution, and retention rules;
- the price types the source delivers (street posted, rack, or retail survey average) and their observation or effective-time semantics;
- the grade codes, units, and tax basis used by the source;
- the geography the source reports (site, terminal, ZIP, state, PADD);
- the site, terminal, and PADD reference lists the crosswalks will use;
- the freshness target, expected rows per run, and the approved reliability targets;
- the target Databricks profile, catalog, schema, owners, and readers;
- an approved minimum station count for any aggregate that shows competitor-adjacent market data.

If documentation or rights are missing, produce a discovery plan and a draft contract with unresolved fields. Do not invent endpoints, grade codes, units, timestamps, or thresholds.

Read [references/provider-patterns.md](references/provider-patterns.md) to classify the source. Use [assets/price-feed-contract.template.json](assets/price-feed-contract.template.json) as the contract starting point.

## Quick Start

1. Classify the source with [provider-patterns.md](references/provider-patterns.md).
2. Copy the contract template and fill in the source, rights, feed, canonical, and guardrail sections.
3. Validate the draft:

   ```bash
   python3 skills/fuel-price-ingestion/scripts/validate_price_feed_contract.py \
     path/to/price-feed-contract.json --allow-draft
   ```

4. Propose the canonical model in [canonical-model.md](references/canonical-model.md), including the crosswalks and the unit conversion table.
5. Generate deterministic synthetic fixtures for tests and demos:

   ```bash
   python3 skills/fuel-price-ingestion/scripts/generate_synthetic_fuel_prices.py \
     --output-dir path/to/fixtures --rows 2000 --seed 42
   ```

   `--rows` is the exact number of observation rows written, including syndicated copies and corrections. The command prints the actual counts (`observations`, `corrections`, `syndicated_copies`, `benchmarks`) as JSON. Benchmark rows are one per PADD per generated week and are not part of `--rows`. The output is labeled synthetic and is not market data.

6. Obtain approval for the contract, schema, crosswalks, dedup and conflict policy, retention, targets, and guardrail statements.
7. Validate again without `--allow-draft`. Then follow [pipeline-implementation.md](references/pipeline-implementation.md) and [monitoring-and-use-cases.md](references/monitoring-and-use-cases.md).

## Workflow

### 1. Classify the provider and rights

Use the four provider patterns in [provider-patterns.md](references/provider-patterns.md):

1. public government series;
2. licensed retail survey feed;
3. licensed rack price feed;
4. retailer posted-price or price-sign export.

Confirm the rights for the intended use before reading any payload. If the license prohibits competitor-facing display or the intended analysis, stop and report that. Do not substitute a different source.

### 2. Draft the contract

Create one contract per independently authenticated source and price type. Record only credential references, such as a secret scope and key name or a Unity Catalog connection. Never store an API key, token, password, or license file in the contract, repo, chat, or logs.

The contract must state:

- the source unit, grade mapping, and conversions with effective dates;
- observation and effective time, with `observed_at_semantics` as the provider states it;
- receipt time, source timezone, and the record key;
- correction semantics;
- guardrail statements, which must stay `false`.

### 3. Build the canonical model

Use the canonical model in [canonical-model.md](references/canonical-model.md):

- grain: one source observation of one price, append-only;
- price types kept separate: `street_posted`, `rack`, `retail_survey_average`;
- canonical grades `regular`, `midgrade`, `premium`, `diesel`, `e85`, with every source code mapped explicitly. A name-based match (such as `Super` to `premium`) is `proposed` and labeled inferred until the data owner approves it;
- canonical unit `usd_per_gallon`, with conversions kept in a versioned table and source values preserved;
- `tax_basis` recorded on every row;
- geography through effective-dated site, terminal, state, and PADD references.

### 4. Handle identity, duplicates, corrections, and late data

- Per-source identity: `(source_slug, source_record_id)`.
- Cross-source logical key: site, grade, price type, and observed time at an approved precision. **The price amount is never in the key.**
- Two sources with the same logical key and the same price: one row is `current`, the other is `duplicate`.
- Two sources with the same logical key and different prices: mark `conflict`, do not merge, and route to the conflict policy.
- A correction is a new row that supersedes an earlier one. Keep both. The original is `superseded`, and the correction is `current`.
- A syndicated copy of a superseded original that repeats the superseded price is never `current`. Its status follows `deduplication.superseded_copy_policy` in the contract (`superseded` or `conflict`). Until the contract names a policy, use `conflict`. The data owner approves the choice.
- The status vocabulary is `current`, `duplicate`, `superseded`, `conflict`. Do not use `winner` or other synonyms.
- A late row keeps its observed time. Point-in-time reads use the receipt time.
- Similarity never merges sites, grades, or prices automatically.

### 5. Build the pipeline

Follow [pipeline-implementation.md](references/pipeline-implementation.md):

- raw landing in an approved Volume, read with Auto Loader inside a Lakeflow Spark Declarative Pipeline;
- typed staging, mapping through the crosswalks, and an append-only canonical table;
- a current view that applies the correction chain and the conflict policy;
- quarantine for unmapped grades and sites, missing conversions, timestamp errors, out-of-domain values, and orphaned corrections;
- expectations with actions taken from the approved contract, not invented thresholds.

### 6. Apply the use cases

Use [monitoring-and-use-cases.md](references/monitoring-and-use-cases.md) to scope four use cases:

1. market trend context against the public PADD benchmark, with method caveats and a minimum station count;
2. own-site posted-price history audit for store operations and pricing governance review;
3. rack-to-street spread as an input for the catalog's `fuel-margin-bridge` skill, with tax basis and conversion version on each row;
4. freshness and coverage monitoring.

Each output is for an authorized employee. Show PADD or state aggregates, not station-identifiable competitor prices.

### 7. Monitor freshness, coverage, and quarantine

Build the governed monitoring views and an AI/BI dashboard as described in the monitoring reference. Use `external-ingestion`'s dashboard workflow for query testing, approval before workspace writes, and publishing. Show `unknown` for any health status whose target is unresolved.

### 8. Validate, deploy, and operate

Before enabling a schedule:

- validate the contract without `--allow-draft`;
- run the fixture tests and a bounded sample from an approved source;
- reconcile counts across raw, mapped, canonical, duplicate, conflict, and quarantine rows;
- confirm an idempotent rerun;
- test one late-arrival case and one correction case;
- confirm no secret value appears in logs, configuration, tables, or generated files;
- obtain approval for the production cadence and backfill boundary.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | yes for workspace work | Explicit Databricks profile. Never silently use a default. |
| `catalog` / `schema` | yes | Governed target for raw, canonical, current, quarantine, and monitoring tables. |
| `price_feed_contract` | yes | Versioned contract for one authenticated source and price type. |
| `price_types` | yes | Subset of `street_posted`, `rack`, `retail_survey_average`. |
| `grade_mappings` | yes | Explicit source-to-canonical grade codes, each with `mapping_basis` and `mapping_status`. Name-based mappings stay `proposed` until approved. |
| `deduplication.superseded_copy_policy` | yes | `treat_as_superseded` or `route_to_conflict`, approved before deployment. |
| `unit_conversions` | yes when the source unit is not `usd_per_gallon` | Versioned factors with effective dates. |
| `geography_keys` | yes | `state`, `padd`, and/or `h3` at an approved resolution. |
| `minimum_station_count` | yes for any market aggregate | Suppresses medians below this count. |
| `freshness_target` | yes for classified health | Approved ISO 8601 duration. Unresolved produces `unknown`. |
| `credential_reference` | yes when authenticated | Secret reference name only. |

## Expected Outputs

- approved price feed contract for each source and price type;
- provider classification and rights record, by reference;
- canonical model with grade, unit, tax-basis, and geography crosswalks;
- deduplication, conflict, correction, and late-arrival rules;
- Lakeflow pipeline design with Auto Loader, expectations, and quarantine;
- governed monitoring views and an AI/BI reliability dashboard after approval;
- deterministic synthetic fixtures for tests and demos;
- a runbook covering replays, recomputes after corrections, license expiry, and source pause.

## Troubleshooting

| Symptom | Response |
|---|---|
| Two sources disagree on the same site and time | Mark `conflict` and apply the approved precedence. Do not average. |
| A grade code has no mapping | Quarantine the row and add the mapping through the crosswalk review. |
| Rack and street prices look far apart | Check `tax_basis` and the conversion version before drawing any conclusion. |
| The public benchmark and the licensed median differ | Show it as method and coverage difference first. Check the station count. |
| Freshness is green but coverage is low | Show coverage separately. A feed can arrive on time and still omit sites. |
| A correction makes a historical aggregate change | Recompute the affected period, keep the superseded row, and log the recompute. |
| A source starts sending a new unit or code | Stop the affected rows to quarantine, review the change, and version the contract. |
| The provider's terms are unclear | Pause collection and ask for the license reference. Do not guess. |

## Guardrails

- Use only public, licensed, or legally obtained price data. Record the rights decision by reference in the contract.
- Honor provider terms, including attribution, retention, redistribution, and prohibited uses. Never remove a prohibited-use entry to make a feed fit.
- Do not scrape, bypass access controls, or evade rate limits.
- Price outputs are decision support for authorized employees. A human owner reviews and decides every price action. Do not build automatic price setting or posting.
- Never automate price coordination or share pricing intentions with competitors. Do not build competitor matching, competitor price rankings for pricing action, or any output sent to a competitor. For the antitrust framing, see the [DOJ guidance on price fixing, bid rigging, and market allocation](https://www.justice.gov/atr/price-fixing-bid-rigging-and-market-allocation-schemes).
- Aggregates show PADD or state grain with an approved minimum station count. Station-identifiable competitor prices stay out of general dashboards, exports, and alerts.
- Credentials are references only. Never place a secret value in a contract, notebook, bundle, task parameter, table, log, or chat.
- Synthetic data is labeled and used only in tests, demos, and evals. Production tables reject `is_synthetic = true`.
- Do not name customers, prospects, or competitors in examples, fixtures, or generated assets. Use generic labels such as "licensed retail survey feed".
- Require user approval before workspace writes, deployment, backfill, enabling a schedule, publishing a dashboard, or changing an approved contract.

## References

- [Provider patterns](references/provider-patterns.md)
- [Canonical model](references/canonical-model.md)
- [Pipeline implementation](references/pipeline-implementation.md)
- [Monitoring and use cases](references/monitoring-and-use-cases.md)
- [Price feed contract template](assets/price-feed-contract.template.json)
- [External ingestion](../external-ingestion/SKILL.md) (source rights, credentials, raw landing, run audit)
- [EIA Open Data](https://www.eia.gov/opendata/) and [EIA weekly gasoline and diesel update](https://www.eia.gov/petroleum/gasdiesel/)
- [EIA glossary: Petroleum Administration for Defense District](https://www.eia.gov/tools/glossary/index.php?id=Petroleum+Administration+for+Defense+District)
- [Databricks pipeline expectations](https://docs.databricks.com/aws/en/dlt/expectations)
- [Databricks Auto Loader](https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/) and [schema inference and evolution](https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/schema)
- [Spark Declarative Pipelines on Lakeflow](https://docs.databricks.com/aws/en/ldp/) and [pipeline concepts](https://docs.databricks.com/aws/en/ldp/concepts)
- [Databricks dashboards](https://docs.databricks.com/aws/en/dashboards/)
