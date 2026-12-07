# Pipeline and Export Implementation

Read this reference when implementing Lakeflow datasets, quality rules, Jobs, or the sortable-spreadsheet generator.

## Landing and parsing

Land source payloads immutably with path or object ID, byte checksum, source timestamp, ingestion timestamp, and routing metadata. Separate deterministic routing from parsing. Unknown contract versions, ambiguous routes, duplicate content with conflicting metadata, and unsupported encodings go to quarantine.

Prefer deterministic parsers in this order when available:

1. application records and transaction APIs;
2. EDI, XML, JSON, CSV, or barcode mappings with a versioned contract;
3. OCR or `ai_parse_document` for approved document fallback;
4. human entry or review for unresolved fields.

Document extraction must retain the original document and page/bounding evidence where available. Record the model or parser version and confidence, but do not accept an inferred TLC, quantity, date, location, transformation, exemption, or FTL classification.

## Lakeflow shape

Use the modern `pyspark.pipelines` API or current SQL syntax. Do not introduce legacy `dlt` APIs or `LIVE.` references.

- Bronze streaming tables: immutable source payload metadata and parsed source records.
- Temporary views: deterministic normalization, routing, code mapping, and candidate relation construction.
- Silver streaming tables: accepted canonical events, lots, locations, products, documents, and genealogy edges.
- Quarantine streaming tables: parser, KDE, TLC, identity, genealogy, and policy failures with reason codes.
- Materialized views: request-scoped export candidates, recall slices, reconciliation summaries, and operational readiness.

Use append flows for fan-in from independently governed sources. Use Auto CDC only when the source supplies a reliable sequence and correction semantics. Do not use Type 1 updates where they would erase evidence required for traceability.

## Expectations

Expectations should measure and route failures. Suggested reason families include:

- `MISSING_EVENT_ID`, `MISSING_EVENT_DATE`, `UNSUPPORTED_CTE`;
- `MISSING_TLC`, `TLC_POLICY_VIOLATION`, `AMBIGUOUS_TLC_SOURCE`;
- `MISSING_QUANTITY`, `INVALID_QUANTITY`, `MISSING_UNIT`, `UNKNOWN_UNIT`;
- `MISSING_PRODUCT_DESCRIPTION`, `MISSING_LOCATION_ELEMENT`;
- `MISSING_REFERENCE_DOCUMENT`, `UNRESOLVED_SOURCE_RECORD`;
- `MISSING_INPUT_LOT`, `MISSING_OUTPUT_LOT`, `BROKEN_GENEALOGY`, `GENEALOGY_CYCLE`;
- `AI_VALUE_REQUIRES_REVIEW`, `UNRESOLVED_APPLICABILITY`.

Avoid `expect_or_drop` unless the same row is first captured in a durable quarantine and reconciliation proves that no evidence disappeared.

## Reconciliation

For each source, contract version, and processing interval, prove:

```text
routed source records
= accepted canonical records
+ quarantined records
+ documented duplicate records
+ records still pending review
```

Also reconcile event-lot rows, genealogy edges, reference documents, corrections, and export rows. Counts alone are insufficient: retain source checksums and anti-join results for records missing from either side.

## Export request model

Create an immutable `traceability_export_request` before extracting data. It should contain:

- request identifier and authorization record;
- requesting authority and approved recipient;
- request receipt time and response deadline;
- legal entity, facility, product, TLC, event, counterparty, and date filters;
- CTE sheets or equivalent record groups requested;
- reviewer and delivery channel;
- status transitions and cancellation reason.

Do not infer a broad scope from a partial request. Freeze the approved filters before generation and create a new request version for scope changes.

## Lakeflow Job

A maintained export Job should use explicit tasks:

1. validate the request, approvals, regulatory snapshot, and workbook fingerprint;
2. freeze a reproducible data snapshot or version boundary;
3. build receiving, shipping, transformation, and approved special-case extracts;
4. reconcile source events, lots, genealogy, documents, and export rows;
5. populate the approved workbook or equivalent without changing required headers;
6. run structural, content, privacy, and openability tests;
7. obtain the required human review;
8. compute file checksum and write the immutable export manifest;
9. deliver through the approved channel and record confirmation.

Use task values or a request table for non-secret parameters. Use secret scopes or the approved platform secret mechanism for credentials. A schedule may run readiness checks, but it must not deliver an FDA response automatically unless that exact process is approved.

## Workbook controls

The FDA workbook is illustrative. If it is selected:

- download it from the official FDA URL for the controlled build;
- record download time and SHA-256 checksum;
- compare required sheet names, ordered headers, header counts, and header hashes with the reviewed mapping;
- fail closed when the workbook changes;
- preserve exact header text and ordering;
- populate only approved sheets and leave unrelated templates unchanged;
- open the generated workbook with an independent reader and verify row counts and data types;
- never embed an unversioned downloaded workbook in the skill.

`assets/fda-export-columns.json` is a review snapshot for Shipping, Receiving, Receiving From Exempt, and Transformation. It is not a substitute for the current official workbook.

## DAB structure

For a maintained implementation, use a Declarative Automation Bundle with separate pipeline, export Job, variables, and target settings. Parameterize catalog, schema, warehouse, notification destinations, and approved storage locations. Validate with an explicit profile and target. Deployment and run commands remain approval-gated.
