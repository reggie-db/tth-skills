# Security and operations

## Licensed artifacts

Treat member specifications, XSDs, implementation guides, code lists, partner profiles, and real XML messages as restricted unless the user confirms otherwise. Store them in an approved restricted location. Do not commit them to this skill repository or copy their contents into generated comments, tests, tickets, prompts, or logs.

Record only operational metadata needed to select and verify them: logical contract ID, relative file paths, versions, SHA-256 fingerprints, owner, approval, and restricted storage location.

## Sensitive data

Classify XML paths before deployment. Common high-risk categories include:

- loyalty member or account identifiers, contact information, preferences, and reward balances;
- employee identifiers, schedules, and workforce activity;
- tender and payment-adjacent fields, tokens, authorization references, or account data;
- tax identifiers, supplier/buyer identifiers, invoice and purchase-order data;
- detailed POS journal data that can expose customer behavior or store-security information.

Default to restricted raw access. Publish only fields required for the approved purpose. Tokenize direct identifiers, apply Unity Catalog masks or row filters where appropriate, and exclude sensitive/raw columns from dashboards and Genie.

This ingestion skill does not establish PCI scope. If payment data is present, involve the organization's security and compliance owners and follow the approved card-data architecture.

## Service identity and storage

- Use a pipeline service principal or approved workload identity.
- Prefer Unity Catalog Volumes, external locations, and storage credentials over embedded cloud keys.
- Grant read access to the landing path and XSD bundle separately from write access to target tables.
- Avoid granting analysts direct access to raw XML or XSD storage.
- Never log XML bodies, secret values, direct identifiers, or unrestricted rescued/corrupt content.

## Retention and deletion

Define separate retention for original XML, corrupt/rescued payloads, bronze parsed records, silver tables, audit logs, and direct identifiers. A mapping correction can require replay, so raw retention must be consistent with the correction window and legal policy.

When deletion is required, preserve non-sensitive operational evidence where allowed: file hash, processing status, mapping version, deletion time, and authorization reference. Do not keep the deleted payload in quarantine or logs.

## Change control

Require review for:

- a new trading partner, message type, XSD bundle, or namespace;
- any schema fingerprint not already registered;
- a mapping, key, transform, code map, unit, timezone, or correction-policy change;
- a backfill or historical reprocessing request;
- broader access to raw, quarantine, loyalty, workforce, tender, or supplier data.

Deploy mapping versions side by side when old messages can still arrive. Do not replace the parser for historical versions in place.

## Incident response

Stop silver promotion and retain source evidence when:

- routing is ambiguous or a version is unknown;
- an XSD fingerprint changes unexpectedly;
- parse, rescued, or quarantine rates exceed approved thresholds;
- source totals no longer reconcile;
- a sensitive field appears in an unrestricted table or log;
- duplicates or corrections no longer follow the approved policy.

The runbook should identify the affected source paths and contract versions, pause only the relevant flow where possible, preserve replay evidence, revoke unintended access, and document the approved recovery or reprocessing boundary.
