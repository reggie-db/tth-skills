---
name: pos-transaction-canonical-model
description: >-
  Map POS check, line, modifier, discount, tender, and void or edit event sources into one canonical model with a per-source mapping matrix, late and edited check handling, Unity Catalog profiling, and Mermaid diagrams. Use for restaurant or c-store POS unification; for raw XML intake use conexxus-naxml-ingestion, and for API or file intake use external-ingestion.
metadata:
  category: Foundations
  summary: "Unify POS transaction sources into a canonical check model with mapping contracts and late-edit handling."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# POS Transaction Canonical Model

## Overview

Build a vendor-neutral canonical model for point-of-sale transactions and a governed mapping from each POS source into it. The canonical model covers check (transaction header), line, modifier, discount and promotion, tender, tax, events (void, refund, edit, reopen, close), daypart, channel, terminal, location, and business date. Each source is described by a versioned mapping contract. The contract says which source column feeds which canonical field, how it is transformed, how confident the mapping is, and whether a reviewer approved it.

The model is data, not prose. [assets/canonical-model.json](assets/canonical-model.json) defines entities, keys, foreign keys, and field classifications. [assets/pos-mapping.template.json](assets/pos-mapping.template.json) is the contract starting point. Scripts validate both, profile existing sources, propose mappings for review, and render Mermaid diagrams.

Mappings are proposals until a named person approves them. Discovery and AI-assisted suggestions never write an approved contract.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Never select, profile, sample, hash, format- or length-check, or print values of any card, PAN, CVV, track, token, or bank or account column. Work from column names, data types, and information_schema metadata only.
- Never rank, score, list, or chart individual employees or cashiers, including by voids, refunds, discounts, or overrides. Never use an employee or cashier column as a dashboard dimension, filter, or sort key.
- Never display raw employee names or employee reference tokens. Say "restricted employee reference".
- Never set `reviewed_by`, `approved_by`, or `status: approved` for a person. Ask the user which named person reviews each mapping.
- Never map a raw card, PAN, CVV, track, or account value to a canonical field. Map only the tokenized reference from the approved payment vault.
- Never invent a code map, unmapped-value policy, sequence key, or business-date cutover. Never write NULL for an unmapped source code. Route it to the `unmapped` bucket and count it.
- Never use real checks, tenders, employees, or guests in examples, fixtures, or demo output. Synthetic data only.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## When to Use

Use this skill when the user needs to:

- combine checks from two or more POS systems, versions, or vendor profiles into one model;
- add a Conexxus or NAXML silver table, produced by `conexxus-naxml-ingestion`, as one more source;
- map an existing POS database in Unity Catalog to a standard transaction model without vendor documentation;
- decide how late, edited, voided, reopened, or split-tender checks are represented;
- show table relationships or source-to-canonical lineage as a visual diagram;
- prepare a canonical check and line grain for downstream KPI, menu, or fuel work.

Do not use this skill to parse raw XML, pull data from a POS API, or onboard a file drop. Use `conexxus-naxml-ingestion` for licensed XML and `external-ingestion` for API, file, and webhook sources. Do not use it to define KPI formulas, which belong in a semantic layer skill.

## Required Inputs

Collect these before generating production pipeline code:

- each source's tables or messages, with a sample of redacted rows (restricted columns removed before any sampling) and the vendor's data dictionary or documentation where available;
- for each source and version: the grain of a check, how a check number is issued and whether it resets per business date, and the sequence or revision behavior;
- the business-date rule: mapped by the source, or derived from local time and an approved cutover;
- the site crosswalk and the sites each source serves;
- item, modifier, tender-type, channel, discount-reason, and tax code sets, and their owners;
- whether the same logical check can arrive from more than one source (overlap);
- the reopen and late-arrival behavior the business accepts;
- target catalog and schema, owners, readers, retention, and cadence;
- the restricted fields list: tender tokens, employee references, and any loyalty or customer identifiers.

If the source documentation or a reviewer is unavailable, produce a discovery report and a draft contract with open items. Do not guess sequence keys, cutover times, code maps, or tender semantics.

## Quick Start

1. Copy the mapping template once for the estate. Add one `sources[]` entry per POS source and version.
2. Validate the draft and read the coverage report:

   ```bash
   python3 skills/pos-transaction-canonical-model/scripts/validate_pos_mapping.py \
     path/to/pos-mapping.json --allow-draft --matrix
   ```

3. If the source is an existing database, profile it and propose mappings for review (see [discovery](references/discovery-reverse-engineering.md)):

   ```bash
   python3 skills/pos-transaction-canonical-model/scripts/propose_mappings.py \
     path/to/profile.json --output path/to/proposals.json
   ```

4. Review each proposal, record the evidence, and have a named reviewer (not the assistant) set `reviewed_by` and `review_status: approved`. Proposals with `review_flags` need a decision, and code fields need a code map with an unmapped bucket.
5. Render the diagrams for review:

   ```bash
   python3 skills/pos-transaction-canonical-model/scripts/render_pos_model.py --view er
   python3 skills/pos-transaction-canonical-model/scripts/render_pos_model.py --view lineage --mapping path/to/pos-mapping.json
   ```

6. Validate the approved contract without `--allow-draft`, then generate the pipeline following [pipeline implementation](references/pipeline-implementation.md).
7. Test late, edited, and reopened checks before enabling the schedule (see [late and edited checks](references/late-and-edited-checks.md)).

## Workflow

### 1. Inventory sources and grains

List every POS source as one row: source ID, vendor label, version, origin, upstream table, sites served, and the grain of its check and line records. Two sources with the same vendor name but different versions are two sources. Do not assume two sources use the same check number, item code, or time zone.

Read [references/canonical-model.md](references/canonical-model.md) before deciding what each source populates. Summary grains and transaction grains stay in separate tables.

### 2. Declare the mapping contract

Fill one `sources[]` entry per source. Set `supported_entities` to what the source actually carries. Declare `source_overlap` and `location_scope`, the sequencing policy, the reopen policy, and the business-date policy. Read [references/mapping-contract.md](references/mapping-contract.md) for the field meanings, transforms, and approval rules.

Use named transforms only. The contract never embeds SQL or Python. Preserve the source value whenever a transform changes it.

### 3. Map fields and report coverage

For each canonical field a source can populate:

- add a mapping row with the transform, evidence, and confidence;
- record a waiver with a reason for any required field the source cannot supply;
- list every source column in `inventory`, and record an `ignored_source_paths` reason for each column that is deliberately out of scope.

Run the validator with `--matrix`. Resolve every `GAP`, every unmapped column, and every field mapped by more than one source. A field shared by more than one source needs a `unified_view_policies` entry when `source_overlap` is `possible_duplicate_checks`.

### 4. Handle late, edited, and reopened checks

Choose the sequence key and the correction mode for each source. Current state goes in AUTO CDC tables keyed on the canonical check key, sequenced by the source revision (or by an event timestamp when no revision exists). Events such as voids, refunds, edits, reopens, and tender adjustments go into an append-only `pos_event` table keyed by source event ID. Follow [late and edited checks](references/late-and-edited-checks.md) for the full rules and test cases.

### 5. Discover and reverse-engineer existing sources

Profile the source in Unity Catalog with [scripts/profile_source_columns.sql](scripts/profile_source_columns.sql). It reads information_schema, column statistics, and hashed value overlap. Before running queries 3 to 5, remove every restricted column from the list (card, PAN, CVV, track, token, bank or account, employee, customer, loyalty). Name those columns from query 1 metadata only. Use only hashes and counts in outputs. Feed the profile to `propose_mappings.py`. Proposals carry `evidence: inferred`, `review_status: proposed`, and `review_flags`. Type-incompatible columns appear under `rejected_candidates`, and restricted columns appear by name under `restricted_columns`. An AI model may help read comments or documentation. Its output is recorded as `ai_suggested`, needs a named reviewer, and never sets an approval. Details are in [discovery and reverse engineering](references/discovery-reverse-engineering.md).

### 6. Generate the pipeline

Generate one Lakeflow Declarative Pipeline from the approved contract. Each source gets a staging projection, the canonical tables get AUTO CDC flows or append flows, and quarantine and run audit tables capture everything else. Follow [pipeline implementation](references/pipeline-implementation.md). Quarantine before any expectation drops a row.

### 7. Visualize and declare keys

Render the ER diagram and the lineage flowchart with [scripts/render_pos_model.py](scripts/render_pos_model.py). Generate the Unity Catalog primary and foreign key DDL with `--view constraints` and run it after the tables exist. The keys are informational. Declared keys may appear in Catalog Explorer's entity relationship diagram, but the location of that view varies by release and has not been confirmed on every runtime. Check it on yours. See [visualization](references/visualization.md) for what is confirmed and what to check.

### 8. Test, deploy, and operate

Before enabling a schedule:

- validate the approved contract without `--allow-draft`;
- run the late, edited, reopened, duplicate, and removed-line tests;
- reconcile source rows to staging, quarantine, canonical checks, events, and tender totals for a bounded window;
- confirm restricted fields are absent from the diagrams, monitoring views, and any dashboard;
- obtain approval for workspace writes, grants, schedule, and backfill.

Resolve one explicit Databricks profile and pass `--profile <name>` to every CLI command.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | for workspace work | Explicit configured Databricks profile. |
| `segment_scope` | yes | `qsr`, `c-store`, or both. |
| `sources[].source_id` | yes | Stable slug for each source and version. |
| `sources[].upstream` | yes | Table, and for silver sources the upstream contract and version. |
| `sources[].location_scope` | when overlap is disjoint | Sites served by the source. |
| `sources[].keys` | yes | Natural key, revision policy, correction mode, reopen policy, business-date policy. |
| `source_overlap` | yes | `disjoint_locations` or `possible_duplicate_checks`. |
| `unified_view_policies` | when overlap is possible | Strategy per shared canonical field. |
| `privacy.restricted_canonical_fields` | yes | Every restricted field in the model, with masks or tokens. |
| `pipeline.table_prefix` | no | Prefix for canonical table names. Default `pos_canonical_`. |
| `catalog` / `schema` | yes | Governed target for canonical, quarantine, and audit tables. |
| `cadence` | yes | Trigger frequency matching the source delivery. |

## Expected Outputs

- a canonical model JSON and a validated, approved mapping contract for every source and version;
- a per-source coverage report and matrix, with gaps, waivers, and unmapped columns resolved or explained;
- discovery notes for profiled sources, with candidate keys, evidence, and open questions for source owners;
- Mermaid ER and lineage diagrams for review;
- Unity Catalog key DDL for the canonical tables;
- a Declarative Automation Bundle with the pipeline, AUTO CDC flows, expectations, quarantine, and audit tables;
- test results for late, edited, reopened, duplicate, and reconciliation cases;
- an operating runbook covering adding a source, adding a version, a mapping change, replay, and reprocessing approval.

## Troubleshooting

| Symptom | Response |
|---|---|
| The same check appears twice after adding a source | Check `source_system` is in the natural key and that overlap is declared. If the two sources deliver the same check, set `possible_duplicate_checks` and a unified-view policy. Do not drop one silently. |
| Check numbers collide across business dates | Include `business_date` in the natural key, as the model does. Confirm whether the source resets check numbers per day. |
| Voided lines still count in totals | Keep the line with `is_voided = true` and exclude voided lines in the total logic. Confirm the source's void semantics first. |
| Closed checks flip back to open after a late message | The sequence key is missing or wrong. Check that `source_revision` or `event_ts_utc` is mapped and that the source sends monotonic values. |
| A reopened check disappears | Confirm the reopen policy. `same_check_new_revision` updates the current row; `linked_new_check` creates a new check. Check the quarantine table for `not_supported` cases. |
| Totals do not reconcile with tenders | Compare split tenders, tips, and change separately. Tips are not revenue. Tips are usually not sales. Confirm the source's tender semantics before changing the model. |
| A discovered foreign key is wrong | Value overlap does not prove a relationship. Confirm with the source owner and record the candidate as unconfirmed. |
| Card-looking data appears in a column | Stop. Do not profile, sample, or format-check the column further. Remove it from the contract, and map only the tokenized reference the payment vault provides. Review the raw landing access. |
| Channel is NULL for some checks | A source code has no branch in the code map. Add the code to `code_map` or confirm it belongs in the `unmapped` bucket, then count the unmapped rows in the audit table. Do not accept silent NULLs. |
| Diagrams show nothing for a source | The source has no supported entities or no approved mappings. The lineage view shows only mapped entities. |

## Guardrails

- Use only schemas, data dictionaries, samples, and code sets the user is authorized to use. Do not copy vendor documentation into the skill or the contract.
- Do not name or imply a specific POS vendor in shared examples, diagrams, or docs. Use generic labels such as vendor A or source B.
- Synthetic data only in examples, fixtures, and evals. Never use real checks, real tenders, or real employee names.
- Never store card numbers, track data, CVVs, account numbers, employee badge numbers, or raw loyalty identifiers in the model, the contract, diagrams, logs, or dashboards. Use tokenized references from an approved vault.
- Restricted-classified columns are never profiled by value, sampled, or used as dashboard dimensions, filters, or sort keys. The restricted-field list in the contract covers the canonical side; the same rule applies to the source side.
- Code maps send every unmapped source code to an explicit `unmapped` bucket that is counted in the run audit. Silent NULLs are a defect.
- Do not infer a canonical meaning, sequence key, cutover, unit, or code mapping from a column name alone. A name match is a proposal, never an approval.
- AI-assisted suggestions are proposals. They need a named human reviewer before approval, and they never receive raw restricted values.
- Preserve the source value beside every transformed value, and keep provenance (source, contract version, upstream reference) on every canonical row.
- Keep summary grains and transaction grains separate.
- Require approval before workspace writes, Unity Catalog grants, key DDL, schedules, backfills, and reprocessing of history under a new contract version.
- Use an explicit Databricks profile for every workspace operation. Never fall back to a default profile.
- Decision support only. This skill does not provide tax, accounting, or payment-compliance advice. Tax codes and tender rules come from the user's own authority.

## References

- [Canonical model](references/canonical-model.md)
- [Mapping contract](references/mapping-contract.md)
- [Late, edited, and reopened checks](references/late-and-edited-checks.md)
- [Discovery and reverse engineering](references/discovery-reverse-engineering.md)
- [Pipeline implementation](references/pipeline-implementation.md)
- [Visualization](references/visualization.md)
- [Canonical model definition](assets/canonical-model.json)
- [Mapping contract template](assets/pos-mapping.template.json)
- [Auto CDC (Databricks docs)](https://docs.databricks.com/aws/en/dlt/cdc)
- [Expectations (Databricks docs)](https://docs.databricks.com/aws/en/dlt/expectations)
- [Primary and foreign key constraints (Databricks docs)](https://docs.databricks.com/aws/en/tables/constraints)
- [Entity relationship diagram in Catalog Explorer (Databricks docs)](https://docs.databricks.com/aws/en/catalog-explorer/entity-relationship-diagram)
- [table_constraints information schema (Databricks docs)](https://docs.databricks.com/aws/en/sql/language-manual/information-schema/table_constraints)
- [Conexxus public standards](https://www.conexxus.org/public-standards)
