---
name: conexxus-naxml-ingestion
description: >-
  Build governed Databricks ingestion for authorized Conexxus or NAXML XML messages, including POS/back-office movement and pricebook data, motor-fuel documents, and loyalty messages. Use when user-supplied XSD bundles and versioned field mappings must become validated bronze, quarantine, and typed silver tables with Auto Loader and Lakeflow. Do not use this skill to obtain, reproduce, or infer member-only specifications.
metadata:
  category: Fuel and c-store
  summary: "Ingest authorized Conexxus and NAXML XML with XSD validation and versioned mappings."
  version: "0.1.0"
  author: reggie-db
  segments: [c-store]
---

# Conexxus and NAXML Ingestion

## Overview

Build a Lakeflow Spark Declarative Pipeline that ingests authorized Conexxus or NAXML XML files from object storage or a Unity Catalog Volume. The pipeline must validate each configured record against the exact user-supplied XSD version, preserve source evidence and parsing failures in bronze, route invalid or unmapped records to quarantine, and publish typed silver tables only through approved versioned mappings.

Conexxus publishes public summaries and a limited set of public standards. Full POS/back-office, motor-fuel, and loyalty specifications can require membership or another license. Never download restricted material on the user's behalf, reconstruct schemas from memory, copy member specifications into reusable assets, or infer field semantics from element names. Treat the user's XSD bundle, implementation guide, trading-partner agreement, and mapping decisions as authoritative inputs.

## When to Use

Use this skill for XML messages such as:

- POS/back-office configuration and reporting, including movement reports and pricebook or item configuration;
- motor-fuel purchasing documents, such as pricing, purchase orders, bills of lading, deliveries, or invoices;
- loyalty request, response, settlement, or reconciliation messages;
- a mixed estate where multiple Conexxus/NAXML versions or vendor profiles arrive concurrently;
- migration from an existing XML landing process to governed bronze and silver Delta tables.

Use `external-ingestion` first when the delivery channel, credentials, authorization, or immutable raw landing process has not been established. This skill begins with an approved file delivery and authorized schema package.

## Required Inputs

Collect these before generating production code:

- an authorized XSD bundle for each message type and standard version, including every imported or included XSD;
- at least one redacted valid sample and one invalid or edge-case sample per message type and version;
- the root record element (`rowTag`), namespace behavior, encoding, and expected file naming or routing convention;
- a completed mapping contract based on [assets/message-mapping.template.json](assets/message-mapping.template.json);
- the business grain, deterministic key, correction or replacement semantics, event timestamps, timezone, units, and code lists;
- trading-partner rules that are not expressed by the XSD, including required fields, document sequencing, acknowledgements, and duplicate handling;
- source path, target catalog/schema, owners, readers, retention, cadence, backfill boundary, and expected volume;
- explicit classification and masking decisions for loyalty identifiers, employee data, tender data, tax identifiers, or other sensitive fields.

If the XSD or implementation agreement is unavailable, produce a gap list and draft contract only. Do not generate guessed silver mappings.

## Quick Start

1. Copy the mapping template once per `(message_type, standard_version, vendor_profile)` combination.
2. Record relative XSD paths and SHA-256 fingerprints; keep the licensed XSD files outside this reusable skill repository.
3. Complete and validate the draft:

   ```bash
   python3 skills/conexxus-naxml-ingestion/scripts/validate_message_mapping.py \
     path/to/message-mapping.json --allow-draft
   ```

4. Verify the approved contract against the supplied XSD directory:

   ```bash
   python3 skills/conexxus-naxml-ingestion/scripts/validate_message_mapping.py \
     path/to/message-mapping.json --xsd-root path/to/xsd-bundle
   ```

5. Generate a Python Lakeflow pipeline using [references/pipeline-implementation.md](references/pipeline-implementation.md).
6. Run contract, parser, mapping, quarantine, replay, and upgrade tests with non-production fixtures.
7. Resolve an explicit Databricks profile, validate the bundle, run a bounded sample, and reconcile file and record counts before enabling the schedule.

## Workflow

### 1. Inventory message variants

Create a matrix with one row per supported combination of source, message type, standard version, vendor profile, namespace, XSD entrypoint, `rowTag`, and mapping version. Do not assume that two partners using the same named standard populate optional elements, identifiers, timestamps, or code lists the same way.

Route files deterministically from an approved path convention or an inspected document discriminator. Do not route only from a filename if the sender can rename files. Unknown versions or profiles go to quarantine; they must not fall through to the newest mapping.

Read [references/mapping-contract.md](references/mapping-contract.md) before finalizing this matrix.

### 2. Register immutable schema and mapping versions

Store the XSD bundle in a restricted Unity Catalog Volume or other approved location readable by the pipeline identity. Record relative paths and fingerprints in the mapping contract. Preserve the original supplied bundle; do not edit it in place to make parsing succeed.

Treat a published mapping version as immutable. Create a new mapping version when any of these change:

- XSD files or imports/includes;
- XML routing, namespace, attribute, value-tag, encoding, or date/time behavior;
- source-to-target field paths, types, transforms, code maps, units, or null rules;
- keys, sequence fields, correction semantics, or business expectations.

Persist `contract_id`, `mapping_version`, `xsd_bundle_sha256`, and a mapping-content fingerprint on every bronze, quarantine, and silver record.

### 3. Land source files immutably

Keep the original XML file or an immutable raw reference with file path, size, modification time, content hash, sender or source identifier, arrival time, and pipeline run identifier. Never make the typed bronze row the only replay source.

Restrict raw XML and XSD access to the pipeline identity and authorized support roles. Do not put licensed XSDs, real messages, partner names, or customer data in this repository, generated examples, tests, or evals.

### 4. Build validated bronze and quarantine

Use Auto Loader XML in a modern Python Lakeflow pipeline:

- `spark.readStream.format("cloudFiles")` with `cloudFiles.format = "xml"`;
- the approved `rowTag` and `rowValidationXSDPath`;
- an explicit schema generated and reviewed from the authorized XSD or samples, with `_rescued_data STRING` and the configured corrupt-record field included;
- `cloudFiles.schemaEvolutionMode = "rescue"` and a configured rescued-data column;
- `PERMISSIVE` parsing so invalid records remain observable;
- `_metadata.file_path`, modification time, source hash, arrival time, contract identifiers, and routing evidence.

XSD validation marks a failing row as corrupt; it does not derive the Spark schema and it does not enforce trading-partner business rules. Keep separate statuses for malformed XML, XSD-invalid XML, rescued fields or type mismatches, unknown routing, and business-rule violations.

Never set `cloudFiles.schemaLocation` or streaming checkpoints inside a Lakeflow pipeline; Lakeflow manages them. Never use `ignoreNamespace = true` unless the contract explicitly proves that local-name collisions cannot occur.

### 5. Generate mapping-driven silver tables

Generate silver projections from the approved contract, not from hand-written field selections scattered across pipeline files. For every target column, retain the source path, source value when required, target type, transform identifier, null rule, unit/code mapping, and mapping version.

Silver tables must have an explicit grain and deterministic key. Preserve source document and record identifiers even when an enterprise crosswalk adds canonical site, item, tank, supplier, or loyalty identifiers. Quarantine unresolved crosswalks unless the approved model permits a source-only record.

Use streaming tables for append-only facts and reports. For sequenced corrections or current-state configuration, use Auto CDC only when the contract defines a stable key, ordering field, delete behavior, and tie-breaker. Use SCD Type 2 for effective-dated pricebook or configuration history only when the user requires history; do not infer it from the document name.

Read [references/domain-models.md](references/domain-models.md) for safe table-grain guidance that does not depend on restricted field names.

### 6. Apply business expectations

Measure or enforce, as approved:

- contract, mapping, and XSD fingerprints are present and registered;
- source file, message type, standard version, and record key are present;
- XSD validation, corrupt-record, and rescued-data status is explicit;
- source timestamps are parseable with the approved timezone and precision;
- configured units, currencies, tax codes, tender codes, fuel grades, and status codes are recognized or quarantined;
- totals reconcile within an approved tolerance when the message supplies both detail and summary;
- referenced site, item, tank, supplier, employee, or loyalty identifiers resolve according to the approved crosswalk policy;
- restricted payment or personal fields are absent from ordinary silver and monitoring tables.

Use expectations to measure soft quality. Quarantine bad records before dropping them. Fail an update only for conditions that would make the entire batch unsafe, such as an unregistered schema fingerprint or ambiguous routing across mapping versions.

### 7. Test version coexistence and replay

Test at least:

- valid, malformed, XSD-invalid, rescued-field, missing-required-business-field, and unknown-version messages;
- namespace-qualified elements and attributes;
- duplicate delivery, exact replay, late arrival, and approved correction behavior;
- concurrent old and new standard versions without changing historical interpretation;
- a mapping-only upgrade and an XSD upgrade;
- source identifiers that fail enterprise crosswalk resolution;
- sensitive loyalty or tender fields remaining restricted;
- reconciliation from source files to bronze records, quarantine records, and each silver table.

Do not use production XML or licensed schema content as checked-in fixtures. Generate minimal structural fixtures from a schema the organization is authorized to use, or keep fixtures in a restricted test location.

### 8. Deploy and operate

Package the pipeline as a Declarative Automation Bundle. Use serverless pipeline compute when supported, a triggered schedule by default for file exchange, and managed file events for high-volume storage when appropriate.

Before workspace operations, resolve one explicit Databricks profile and pass `--profile <name>` to every CLI command. Validate and deploy only after the user approves the catalog/schema, source path, schema location, grants, cadence, backfill boundary, retention, and mappings.

Monitor file freshness, files discovered, records parsed, XSD failures, malformed records, rescued records, unknown versions, business-rule failures, crosswalk misses, duplicates, silver counts, and processing latency by message type and version. Alert on an unregistered XSD fingerprint or mapping version before processing it into silver.

Read [references/security-and-operations.md](references/security-and-operations.md) before deploying loyalty, tender, employee, tax, or supplier data.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | for workspace work | Explicit configured Databricks profile. |
| `source_path` | yes | Approved landing path; do not embed credentials. |
| `xsd_root` | yes | Restricted location containing the exact authorized XSD bundle. |
| `mapping_contracts` | yes | One approved immutable contract per supported message/version/profile. |
| `catalog` / `schema` | yes | Governed targets for bronze, quarantine, silver, and audit outputs. |
| `raw_retention` | yes | Retention for original XML and replay evidence. |
| `cadence` | yes | Trigger frequency matching the file-exchange agreement. |
| `backfill_boundary` | for history | Explicit approved path or timestamp boundary. |
| `crosswalk_policy` | when normalized IDs are required | Approved source-to-enterprise identity behavior. |
| `correction_policy` | yes | Append, replace, Auto CDC Type 1, or SCD Type 2 with keys and ordering. |
| `sensitive_fields` | yes | Classification, masks, exclusions, and retention for personal or payment-adjacent data. |

## Expected Outputs

- authorized XSD registry with fingerprints and access controls;
- validated versioned mapping contracts;
- immutable raw XML landing or replay references;
- validated bronze streaming tables and separate quarantine outputs;
- typed silver tables with explicit grains, keys, provenance, and mapping versions;
- mapping-generated code or projections, plus unit and reconciliation tests;
- bundle resources, grants, schedule, and monitoring views;
- an operating runbook for onboarding a partner, adding a version, replaying files, correcting a mapping, and handling schema drift.

## Troubleshooting

| Symptom | Response |
|---|---|
| XSD-valid rows have unexpected nulls | XSD validation and Spark schema are separate. Compare the explicit Spark schema, namespaces, attribute prefix, `valueTag`, case sensitivity, and source XML. |
| Every row is corrupt | Verify that `rowTag` names the record element validated by the XSD, the XSD entrypoint is executor-readable, imports/includes resolve, and the correct version was routed. |
| New fields appear only in `_rescued_data` | Stop silver promotion, register the observed schema/version, update the approved mapping if authorized, and replay from immutable raw input. |
| Two namespaces collapse into one field | Restore namespace-aware parsing and map qualified structures explicitly; do not solve collisions with `ignoreNamespace`. |
| Duplicate files create duplicate silver rows | Use file content hash plus the contract's record key and correction semantics; verify replay idempotency. |
| Old messages change after a mapping release | Historical rows were not pinned to an immutable mapping version. Restore versioned projections and reprocess only under an approved correction plan. |
| `XSDToSchema` omits or flattens expected constructs | It supports only a subset of XSD functionality. Supply and review an explicit Spark schema instead of weakening XSD validation. |
| Loyalty data appears in monitoring | Remove direct identifiers and raw payloads from monitoring views, apply masks, and restrict drilldown to approved roles. |

## Guardrails

- Use only schemas, implementation guides, samples, and code lists the user is authorized to use.
- Do not bundle or quote member-only Conexxus/NAXML specifications in reusable files, fixtures, prompts, logs, or generated documentation.
- Do not infer business meaning, keys, units, requiredness, or correction semantics from XML element names alone.
- Preserve the original XML or immutable reference, content hash, source path, contract version, mapping version, XSD fingerprint, and processing result.
- Never silently promote unknown schema versions, rescued fields, corrupt records, or unresolved crosswalks into clean silver tables.
- Never place secrets, storage keys, payment credentials, full account numbers, or unrestricted loyalty identifiers in code, bundle parameters, tables, or logs.
- Do not automate fuel prices, offers, loyalty awards, settlement, invoicing, or acknowledgements from ingested data unless the user separately authorizes that downstream action.
- Require approval before workspace writes, deployment, backfill, schedule enablement, mapping replacement, or reprocessing historical data.

## References

- [Mapping contract and versioning](references/mapping-contract.md)
- [Lakeflow pipeline implementation](references/pipeline-implementation.md)
- [Safe domain table grains](references/domain-models.md)
- [Security and operations](references/security-and-operations.md)
- [Message mapping template](assets/message-mapping.template.json)
- [Conexxus public standards](https://www.conexxus.org/public-standards)
- [Databricks XML format](https://docs.databricks.com/aws/en/query/formats/xml)
- [Databricks Auto Loader](https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/)
