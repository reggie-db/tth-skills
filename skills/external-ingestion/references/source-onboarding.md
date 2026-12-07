# Source onboarding and approval

Use this reference while discovering a source and preparing the proposal that the user approves before implementation.

## Evidence to request

Ask for available artifacts rather than asking the user to restate them:

- OpenAPI or AsyncAPI document;
- official developer documentation and changelog;
- Postman collection or official SDK reference;
- webhook signing and replay documentation;
- redacted example payloads for success, pagination, update, delete, error, and rate-limit responses;
- file layouts, naming conventions, manifests, delivery cadence, and checksums;
- data license, terms, retention and attribution rules, and allowed downstream uses;
- a source contact or escalation path for ambiguous fields.

Do not infer an undocumented endpoint, limit, identifier, or field meaning. Mark it unresolved.

## Business and semantic questions

Capture:

- the business process, dataset, decision, or measure the source supports;
- intended users and downstream products;
- canonical entity grain: enterprise, brand, location, product, fuel grade, day, review, survey response, or another approved grain;
- observation grain and whether records are snapshots, events, corrections, or aggregates;
- source and enterprise identifiers and available crosswalk keys;
- event, observation, publication, update, collection, and business-date semantics;
- source timezone, daylight-saving behavior, locale, unit, currency, tax, and rounding behavior;
- whether a value is current, historical, forecast, sampled, estimated, or user-reported;
- backfill boundary, freshness target, cadence, tolerated delay, expected volume, and approved reliability thresholds;
- deletion, redaction, correction, and replay semantics;
- source authority and conflict precedence relative to existing feeds.

## Technical questions

Record:

- source type: managed connector, REST, GraphQL, webhook, SFTP, object storage, database, email, HTML, or document;
- authentication flow and credential reference name;
- network allowlists, private connectivity, TLS, and certificate requirements;
- endpoints/resources, API version, pagination, filters, sort order, and maximum page size;
- incremental cursor or high-watermark field and its inclusive/exclusive behavior;
- rate-limit headers, quota windows, retry guidance, and concurrency limits;
- request timeout, idempotency keys, conditional requests, compression, and content encoding;
- schema evolution guarantees and deprecation policy;
- update/delete representation and late-arriving behavior;
- provider request IDs and audit or usage endpoints.

## Approval proposal

Present one compact proposal with these sections:

1. Source purpose, rights, and owner.
2. Interface and authentication plan.
3. Collection mode, cadence, backfill, and estimated volume/cost.
4. Raw landing schema and retention.
5. Canonical table schemas and grains.
6. Field mapping and normalization rules.
7. Identity crosswalk, deduplication keys, and conflict precedence.
8. Data quality expectations, quarantine rules, and reliability thresholds.
9. Dashboard audience, warehouse, parent path, access model, and operational views.
10. Personal-data handling, deletion, grants, and audit requirements.
11. Unresolved decisions and explicit user approvals needed.

Do not hide uncertainty in prose. Use `decision_required`, `unresolved`, and `not_applicable` labels.

## Contract lifecycle

- Keep source contracts in version control.
- Published contract versions are immutable.
- Fingerprint the canonical JSON representation.
- Change field semantics, keys, mappings, retention, or precedence only in a new version.
- Store the contract version and mapping version on every normalized row.
- A documentation-only clarification can be a patch version; a schema or behavior change requires a minor or major version according to compatibility.
- Re-run bounded contract tests before promoting a new version.
