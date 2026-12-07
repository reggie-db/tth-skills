# CTE and KDE Model

Read this reference when defining tables, field mappings, TLC behavior, or transformation genealogy.

## Modeling principles

Store business events separately from their lots, products, locations, documents, and corrections. Preserve the source representation and the normalized value. Every accepted record must retain enough provenance to identify the source object, source record, contract version, parser version, ingestion time, and correction chain.

Recommended tables:

| Table | Grain | Required purpose |
|---|---|---|
| `traceability_event` | one version of one CTE occurrence | Event type, event date, business location, source identity, status, and correction lineage. |
| `traceability_event_lot` | one event-role-lot row | Connect an event to incoming, outgoing, received, or shipped TLCs with quantity and unit. |
| `traceability_lot` | one source-scoped TLC | Preserve the TLC exactly, its assigning party and location/reference, product, and lifecycle status. |
| `traceability_lot_genealogy` | one input-lot/output-lot transformation edge | Represent many-to-many transformation lineage, source quantity, unit, conversion rule, and evidence. |
| `traceability_location` | one versioned location description | Preserve business name, phone, street/geographic coordinates, city, region, postal code, country, and source identifiers. |
| `traceability_product` | one versioned product description | Product name, brand, commodity, variety, packaging size, packaging style, and source identifiers. |
| `traceability_reference_document` | one event-document association | Document type, number, immutable source reference, checksum, and extraction provenance. |
| `traceability_quarantine` | one failed record or relationship | Failure stage, reason code, observed values, evidence reference, owner, and disposition. |
| `traceability_export_request` | one authorized request | Requester, legal scope, filters, clock start, response target, approver, and status. |
| `traceability_export_manifest` | one generated export attempt | Request, query/version identifiers, row counts, workbook fingerprint, file checksum, reviewer, delivery record, and timestamps. |

Use stable surrogate identifiers internally, but never replace the preserved source TLC or source event identifier with the surrogate in evidence or exports.

## Common event fields

Each event should include:

- `event_id`, `event_version`, `event_type`, `event_date`, and `recorded_at`;
- `business_location_id` and the role it played;
- source system, source object, source record ID, source document ID, and content checksum;
- contract, mapping, parser, and code-set versions;
- acceptance or quarantine state and correction/supersession links;
- extraction method and human-review state when a document parser was used.

Each event-lot row should include the preserved TLC, event role, quantity, unit, product, and source fields. Quantity and unit may be absent only when the approved rule and mapping permit it; absence must remain explicit.

## Receiving

Map at least:

- TLC;
- quantity and unit of measure;
- product description components;
- immediate previous source location description;
- receiving location description;
- receiving date;
- TLC source location description or TLC source reference;
- reference document type and number.

Receiving from an exempt entity has different requirements and may require TLC assignment in some circumstances. Model it as `receiving_from_exempt` only after legal and food-safety owners approve its use and the TLC policy for the affected facility type.

## Shipping

Map at least:

- TLC;
- quantity and unit of measure;
- product description components;
- immediate subsequent recipient location description;
- shipping-from location description;
- shipping date;
- TLC source location description or TLC source reference;
- reference document type and number.

The transporter is not substituted for the immediate previous source or immediate subsequent recipient unless the approved legal interpretation requires it.

## Transformation

Map at least:

- each incoming TLC, incoming product, quantity, and unit used;
- each new outgoing TLC;
- transformation location and TLC source reference when applicable;
- transformation completion date;
- each output product, quantity, and unit;
- reference document type and number.

One transformation may consume several lots and produce several lots. Create explicit genealogy edges rather than storing comma-separated TLCs or a single parent pointer. Preserve source units and store any normalized quantity separately with a versioned conversion rule.

Do not infer genealogy from temporal proximity, shared product, shared work order prefix, or quantity similarity. These may identify a review candidate but cannot create an accepted edge.

## TLC controls

- Store TLC text exactly as received, including leading zeros and source formatting.
- Scope uniqueness by the approved assigning party or location when the TLC is not globally unique.
- Preserve the supplier TLC through receiving and shipping.
- Record the assignment authority, assignment event, and TLC source.
- Reject automatic TLC reassignment.
- Permit a new TLC only under an approved transformation or other legally reviewed assignment scenario.
- Keep aliases or barcode encodings separate from the authoritative TLC value.

## Corrections

Append a corrected event version or a superseding record. Retain the original source, previous normalized values, correction reason, approving owner, effective time, and downstream replay boundary. Rebuild affected genealogy and exports through a controlled correction run. Never rewrite an old export manifest to make it appear that the corrected data was supplied earlier.
