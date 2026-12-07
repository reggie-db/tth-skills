---
name: fsma-204-traceability-records
description: >-
  Design and validate FSMA 204 traceability records for receiving, shipping, and transformation events, including traceability lot genealogy, KDE quality controls, and request-scoped FDA sortable-spreadsheet exports. Use for compliance-support data models and Databricks implementations; applicability and exemptions require legal and food-safety owner approval.
metadata:
  category: Supply chain and food safety
  summary: "Build reviewable FSMA 204 event records, lot genealogy, and 24-hour export controls."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# FSMA 204 Traceability Records

## Overview

Model receiving, shipping, and transformation records so each key data element (KDE) remains linked to the relevant traceability lot code (TLC), source evidence, and corrections. Produce request-scoped electronic sortable spreadsheets from reviewed records and retain a manifest that proves what was exported.

This skill supports compliance work. It does not determine legal applicability, exemptions, Food Traceability List (FTL) status, record-retention obligations, or whether an implementation complies with 21 CFR Part 1 Subpart S. Require named legal and food-safety owners to approve those decisions.

The FDA page currently describes the original January 20, 2026 compliance date, a proposed extension to July 20, 2028, and a Congressional direction not to enforce before July 20, 2028. Recheck the official rule page and record the verification date before using any date in a plan or contract.

## When to Use

Use this skill when the user asks to:

- model receiving, shipping, or transformation CTE records and KDEs;
- link incoming and outgoing TLCs through production, repacking, or other transformations;
- assess missing or ambiguous traceability data without dropping source evidence;
- generate or rehearse an FDA electronic sortable-spreadsheet response;
- design Lakeflow pipelines, Jobs, lineage, or controlled partner exchange for traceability records;
- validate a traceability implementation contract before deployment.

Do not use this skill to declare an entity exempt, infer FTL status from product names, assign or rewrite TLCs without an approved policy, or certify regulatory compliance.

## Required Inputs

Collect or mark unresolved:

- legal entity, facilities, business roles, and covered supply-chain activities;
- legal and food-safety owners for applicability, exemptions, FTL scope, and retention;
- current regulatory sources and the date they were checked;
- source systems, documents, identifiers, correction behavior, and event grain;
- approved TLC assignment and preservation policy;
- receiving, shipping, and transformation KDE mappings;
- transformation recipes or production evidence sufficient to link input and output lots;
- export owner, response service level, request filters, reviewer, and delivery control;
- data classifications, access groups, retention policy, and approved partner-sharing scope.

Unresolved legal scope is valid in a draft contract. It blocks a deployable contract and any claim that the design is complete.

## Workflow

### 1. Establish the regulatory snapshot

Record the rule citation, FDA rule URL, FTL URL, sortable-spreadsheet URL, verification date, and the owners who will approve applicability and retention. Capture uncertainty explicitly. Do not copy a compliance date from this skill without rechecking the FDA source.

The FDA workbook is illustrative rather than mandatory. Use its current headers when the organization selects it, or document an approved equivalent that is electronically sortable and contains the requested records. Verify the workbook version and header fingerprint before each production export.

### 2. Decide scope with accountable owners

List facilities, activities, products, and counterparties in scope. Legal and food-safety owners decide:

- whether the rule applies to each entity and activity;
- whether an exemption or modified requirement applies;
- whether each food is on the FTL or contains an FTL food in the covered form;
- which records and retention periods are required;
- when receiving-from-exempt or restaurant/RFE-specific records apply.

Do not infer these decisions with AI, source-system labels, product descriptions, or customer segment.

### 3. Define the canonical model

Read [CTE and KDE model](references/cte-kde-model.md). Use immutable event and evidence identifiers, explicit event-to-lot rows, and many-to-many genealogy edges for transformations. Preserve received TLCs exactly. Represent corrections as new versions or superseding records instead of erasing prior evidence.

Keep product, location, lot, reference-document, and event data separate enough to preserve source values and resolve duplicates without rewriting history. GS1 EPCIS may be an interchange mapping, but it does not replace the approved canonical contract or FDA KDE review.

### 4. Create the traceability contract

Copy `assets/traceability-contract.template.json` and complete it with the owners. Every CTE in scope needs a mapping from source evidence to canonical KDE fields. Transformation mappings must identify incoming TLC, incoming quantity and unit, outgoing TLC, output quantity and unit, transformation date, location, and the evidence that supports each genealogy edge.

Validate the draft:

```bash
python3 skills/fsma-204-traceability-records/scripts/validate_traceability_contract.py \
  path/to/traceability-contract.json --allow-draft
```

Validate an approved, deployable contract without `--allow-draft`. Do not deploy while validation errors remain.

### 5. Design ingestion and quality controls

Read [pipeline and export](references/pipeline-and-export.md). Land source files, messages, and document images immutably. Use deterministic EDI, XML, JSON, CSV, barcode, or application mappings first. Use `ai_parse_document` only for approved document fallbacks, retain the source document, record extraction provenance, and route uncertain results to human review.

AI must not infer TLCs, quantities, units, dates, locations, transformations, exemptions, or FTL status. A missing KDE is a data-quality state, not permission to synthesize a value.

Use modern Lakeflow Spark Declarative Pipelines. Prefer streaming tables for incremental events, temporary views for normalization, and materialized views for request or recall slices. Expectations should quarantine missing, invalid, or ambiguous records with reason codes. Do not use drop behavior unless the rejected record is already preserved in a reconciled quarantine.

### 6. Reconcile lots and transformations

For each event, reconcile source records to parsed, accepted, quarantined, corrected, and exported counts. For transformations:

- create one genealogy edge per input-lot/output-lot relationship;
- preserve source quantities and units before conversion;
- record conversion rules and their versions;
- flag negative, impossible, duplicated, or unlinked quantities;
- do not force mass balance when yield, trim, waste, or unit conversion is unknown;
- prevent graph cycles unless an approved business process and evidence explain them.

Quarantine broken genealogy. Do not invent a parent lot or silently attach it to a likely batch.

### 7. Build and rehearse the export

Use a Lakeflow Job with request parameters and explicit task boundaries: freeze scope, build CTE extracts, reconcile counts, populate the selected workbook or equivalent, review, generate checksums and a manifest, and deliver through an approved channel.

Use `assets/fda-export-columns.json` as a checked snapshot of the core FDA workbook sheets, not as proof that the workbook is still current. Compare sheet names, header counts, and header hashes against the downloaded official workbook before generation.

The export must be reproducible from an immutable request record and include only the requested scope. Test that an authorized operator can produce, review, and deliver it within the approved response target, which must not exceed 24 hours when the rule requires that response window.

### 8. Govern sharing and deployment

Read [governance and response](references/governance-and-response.md) before persisting curated records, enabling Delta Sharing, scheduling an export Job, or delivering a response. Delta Sharing may expose an approved KDE subset to an approved partner. It must not grant broader access or substitute for counterparty, retention, and correction controls.

Prefer Declarative Automation Bundles for maintained pipelines and Jobs. Resolve an explicit Databricks profile and pass `--profile <name>` for every workspace call. Validation and planning are read-only; deployment, grants, schedules, live exports, and deliveries require explicit approval.

## Expected Outputs

- regulatory snapshot with unresolved issues and named decision owners;
- validated traceability contract and field-level source mappings;
- canonical CTE, KDE, lot, genealogy, evidence, quarantine, and correction model;
- Lakeflow pipeline and expectation design with reconciliation controls;
- request-scoped export design, workbook/header check, test results, checksum, and manifest;
- access, retention, partner-sharing, incident, and correction procedures;
- DAB resources only when implementation is approved.

## Guardrails

- Treat the work as compliance decision support, not legal advice or certification.
- Reverify the FDA rule, FTL, workbook, compliance timing, and any enforcement discretion before relying on them.
- Require legal and food-safety approval for applicability, exemptions, FTL scope, receiving-from-exempt handling, and retention.
- Preserve source documents, source values, TLCs, event identifiers, mappings, corrections, and export manifests.
- Do not infer or fabricate TLCs, lots, quantities, units, dates, locations, transformations, exemptions, or FTL status.
- Do not automatically reassign a TLC. Only an approved, legally reviewed policy may allow assignment in a specific covered scenario.
- Quarantine incomplete or ambiguous records and reconcile them; do not silently drop them.
- Keep credentials out of contracts and source control. Use secret references at runtime.
- Do not deploy, grant, schedule, share, export, or deliver without explicit approval for that mutation.

## References

- [CTE and KDE model](references/cte-kde-model.md)
- [Pipeline and export implementation](references/pipeline-and-export.md)
- [Governance and 24-hour response](references/governance-and-response.md)
- [FDA FSMA 204 rule page](https://www.fda.gov/food/food-safety-modernization-act-fsma/fsma-final-rule-requirements-additional-traceability-records-certain-foods)
- [FDA Food Traceability List](https://www.fda.gov/food/food-safety-modernization-act-fsma/food-traceability-list)
- [21 CFR Part 1 Subpart S](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-1/subpart-S)
