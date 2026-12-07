# Governance and 24-Hour Response

Read this reference before enabling production retention, access, sharing, schedules, exports, or delivery.

## Accountability

Assign named owners for:

- legal applicability, exemptions, modified requirements, and regulatory changes;
- food-safety FTL scope, product interpretation, and CTE operating procedures;
- source-system mappings and data-quality remediation;
- TLC assignment and correction policy;
- export authorization, review, and delivery;
- access, retention, legal hold, and incident response.

The data platform can enforce approved decisions but must not make them implicitly.

## Access and retention

Restrict raw documents, counterparty details, location contacts, request records, and export files to approved groups. Apply row filters, column masks, or ABAC where the approved audience should see only a subset. Test policies as representative identities.

Retention must be documented by the responsible owners. Keep raw evidence, normalized records, corrections, and export manifests long enough to satisfy the approved policy and legal holds. Do not hard-code a retention period from a generic example.

## Delta Sharing

Use Delta Sharing only when the data owner approves the recipient, tables or views, columns, rows, purpose, retention expectation, and revocation process. Prefer purpose-built views containing the minimum KDE subset. Do not share quarantine payloads, unrestricted documents, internal notes, or broader product and location history merely because the recipient needs one event.

Sharing does not resolve missing records, grant the recipient authority to reassign TLCs, or prove that a regulatory response is complete.

## Response readiness

Run periodic rehearsals with synthetic or approved non-production requests. Measure:

- elapsed time from request receipt to frozen scope;
- extraction, reconciliation, review, generation, and delivery time;
- missing KDE and quarantine backlog affecting the request;
- workbook/header validation and openability;
- row counts by CTE and facility;
- checksum and manifest creation;
- delivery confirmation and access revocation when appropriate.

Alert before the approved response deadline is at risk. Escalation should identify the missing source, owner, affected TLCs or events, and manual fallback. It must not fill gaps with inferred values.

## Corrections after delivery

If an error is discovered after delivery:

1. preserve the original export and manifest;
2. record the issue, affected records, source evidence, and discovery time;
3. obtain legal and food-safety direction for notification or replacement;
4. create corrected event versions and a new export request or attempt;
5. reconcile and review the replacement;
6. deliver through the approved channel and link both manifests.

Do not overwrite the original file, reuse its checksum, or alter its delivery timestamp.

## Regulatory change management

Monitor official FDA and eCFR sources. A regulatory update should produce a reviewed contract change covering applicability, KDE mappings, workbook columns, tests, procedures, and effective dates. Historical records stay pinned to the contract and regulatory snapshot under which they were processed, unless owners approve a documented correction or backfill.

The skill's date statements are a point-in-time summary. Verify the rule page before every production readiness decision or external compliance statement.
