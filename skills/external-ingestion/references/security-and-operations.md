# Security and operations

## Credential hierarchy

Prefer:

1. managed connector credentials stored in a Unity Catalog connection;
2. OAuth machine-to-machine, workload identity, managed identity, or service-principal credentials;
3. organization-approved external secret manager integration;
4. Databricks secret scope referenced by scope and key at runtime.

Avoid personal access tokens, long-lived user credentials, inline API keys, and credentials copied into environment files. Never retrieve a secret merely to prove it exists. Test access through a minimal authenticated operation and redact all response headers that may carry credentials or cookies.

Generated configuration may contain `credential_reference`, `connection_name`, `secret_scope`, and `secret_key` identifiers. It must not contain the secret value.

## Least privilege

- Use one machine identity per environment or source risk boundary.
- Grant only the source scopes and resources required for read-only collection.
- Grant collectors write access only to their raw landing area and run-audit state.
- Grant pipeline identities read access to raw and write access to approved target schemas.
- Separate operators, data stewards, and readers where practical.
- Restrict raw review text and personal identifiers more tightly than normalized aggregates.
- Record owners for credentials, contracts, tables, and incident response.

## Network controls

- Allow only documented HTTPS hosts and ports.
- Verify TLS; do not disable certificate validation.
- Use private connectivity or egress controls when required.
- Reject redirects to unapproved hosts.
- Bound response size and content type.
- Validate webhook signatures, timestamp/replay window, event ID, MIME type, and request size before landing.

## Sensitive data

Classify raw payloads before broad access. Reviews and social content can contain names, handles, contact information, health claims, employee allegations, or other sensitive text even when the API schema labels them as public.

Collect only fields required by the approved use. Prefer omission over masking when a field has no business need. Hash source author IDs with a governed keyed method only when linkage is required. Support source deletion and correction events, and document retention separately for raw content, normalized facts, and audit metadata.

AI masking is not an access-control substitute. Apply Unity Catalog grants, row filters, column masks, or governed views as appropriate.

## Legal and pricing guardrails

The source contract must record who confirmed the data rights, the approved purpose, attribution requirements, prohibited uses, and review date. Stop if the intended use conflicts with the source terms or is unresolved.

Market price observations are decision-support inputs only. Use public or legally acquired data, keep source provenance, and require human authorization for any downstream price action. Do not build automatic competitor coordination, exchange future pricing intentions, or enable a collector to publish prices back to a competitor-facing system.

## Logging

Use structured logs with source slug, run ID, request ID, endpoint alias, status, latency, retry count, and record counts. Redact:

- authorization and cookie headers;
- query parameters containing credentials or personal data;
- request/response bodies by default;
- signed URLs;
- client secrets, tokens, passwords, private keys, and webhook signatures.

Log stable error classes instead of raw exception payloads when they might contain sensitive data.

## Operational controls

Monitor:

- last successful collection and checkpoint age;
- source latency and normalized-table freshness;
- request, record, duplicate, quarantine, and deletion counts;
- rate-limit utilization, retries, and authentication failures;
- schema and contract fingerprints;
- source-to-canonical crosswalk coverage;
- AI extraction volume, error rate, review rate, and cost;
- unexpected volume or value-distribution changes.

Expose these signals through the ingestion reliability dashboard using governed aggregate views. Grant dashboard viewers access only to the monitoring views they need. Do not include raw payloads, review text, author identifiers, credential references, signed URLs, or raw exception messages in dashboard datasets.

Document procedures for credential rotation, replaying a bounded window, rebuilding normalized tables from raw, changing a contract version, handling source deletion, pausing a source, and revoking access.

## Stop conditions

Pause collection and require review when:

- authentication repeatedly fails;
- rate-limit or terms-of-use behavior is unclear;
- an endpoint begins redirecting to an unapproved host;
- schema or contract fingerprints change unexpectedly;
- the checkpoint moves backward or skips an unexplained range;
- duplicate, quarantine, or empty-response rates exceed the approved threshold;
- secret or sensitive data appears in logs or unintended columns;
- the source revokes access or the approved data rights expire.
