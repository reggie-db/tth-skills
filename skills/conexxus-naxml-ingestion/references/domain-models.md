# Safe domain table grains

These models are neutral targets, not representations of a licensed Conexxus/NAXML specification. Populate them only from user-approved field mappings and trading-partner semantics. Keep source-specific silver when a canonical meaning is not agreed.

## Movement and sales reports

Potential grains:

- one reported summary per site, reporting period, merchandise/fuel category, and source document;
- one transaction or journal event per source transaction and event sequence;
- one line or tender fact per source transaction plus line/tender sequence.

Do not combine summary and transaction grains in one table. Preserve source totals and separately named calculated totals so reconciliation differences remain visible. Business date, transaction time, report period, and ingestion time are distinct.

## Pricebook and configuration

Potential grains:

- one item configuration version per source site/item/effective interval;
- one price version per source site/item/price type/effective interval;
- one category or code hierarchy edge per source hierarchy/version.

Choose current-state Type 1 or effective-dated Type 2 explicitly. Preserve source item identifiers and approved crosswalk identifiers. Do not assume a PLU, GTIN, SKU, POS code, or vendor item number is globally unique.

## Motor fuel documents

Keep document header and detail grains separate when one document contains multiple products, compartments, tanks, prices, taxes, or charges.

Potential tables:

- document header: one source document revision;
- product/detail line: one document plus source line sequence;
- quantity: one line, quantity type, unit, and temperature basis;
- charge or tax: one document/line plus charge type and jurisdiction;
- party reference: one document plus approved party role;
- tank or grade crosswalk: source identifier to canonical identifier with effective dates.

Never convert gross/net quantities, temperatures, densities, money, or tax values without approved units, precision, rounding, and effective-dated conversion rules.

## Loyalty messages

Separate protocol exchange from analytical facts:

- message exchange: one request or response with correlation, status, timing, and restricted raw reference;
- transaction reward event: one earning, redemption, discount, reversal, or adjustment event;
- reconciliation summary: one reporting period, program/account scope, and measure;
- prompt or preference response: retain only when the approved purpose and privacy policy require it.

Use tokenized or workspace-approved identifiers in ordinary silver. Keep direct member identifiers, contact data, authentication material, and unrestricted payloads out of broad analytical tables. A request and response can have different grains and should not be flattened solely because they share a correlation ID.

## Provenance columns

Every target should retain or reference:

- source system and trading-partner profile;
- source document/message and record identifiers;
- source standard and version;
- contract and mapping version;
- XSD bundle and source-content fingerprints;
- source event/effective time and ingestion time;
- source file path or restricted raw reference;
- validation, mapping, crosswalk, and correction status.

## Crosswalks

Keep crosswalks versioned and effective-dated when identifiers can be reused or reassigned. Common domains include site, item, category, fuel product/grade, tank, supplier, buyer, employee, tender type, tax jurisdiction, promotion, and loyalty program.

An unresolved crosswalk is not necessarily invalid source data. Route it according to the approved policy: source-specific silver, steward queue, or quarantine. Never invent a canonical identifier.
