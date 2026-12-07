# Audit and operations

## Evidence model

Keep versioned evidence for:

- agreement and legal approval;
- recipient identity and property assignments;
- source and shared asset versions;
- entitlement changes and effective dates;
- benchmark policy and test results;
- share, Clean Room, and Genie identifiers;
- authentication mode, credential reference, expiration, and rotations;
- deployment, sync, invitation, access review, incident, and revocation events.

Never put a bearer token, activation link, OIDC secret, or downloaded credential file in this evidence.

## Platform audit sources

Use `system.access.audit` for OpenSharing audit activity and `system.access.clean_room_events` for Clean Room events. Recheck event names and retention in the current workspace documentation before writing production queries.

Genie Clean Room recipient prompts and conversations are not captured in Clean Room events or audit logs. Record this gap in the contract and operating risk acceptance. Use pre-deployment adversarial benchmarks, safe underlying assets, prompt limits, asset-version evidence, and periodic access reviews as compensating controls; do not describe them as conversation audit.

## Operational checks

At each refresh:

- verify source completeness and expected grain;
- evaluate current agreement and entitlement dates;
- fail closed on unknown recipient properties;
- reconcile output rows and columns to the approved contract;
- rerun benchmark privacy tests for affected policy or dimension changes;
- record the source, asset, entitlement, and policy versions.

Review on the approved cadence:

- active recipients and owners;
- agreements approaching expiration;
- stale or unused shares;
- credential and federation status;
- failed scope tests;
- Clean Room collaborator and asset changes;
- Genie Agent version and last explicit sync;
- benchmark-policy changes and exceptions.

## Alerts and stop conditions

Define alerts without inventing thresholds. Typical stop conditions include:

- expired or suspended agreement;
- missing or ambiguous entitlement;
- cross-partner scope-test failure;
- benchmark privacy test failure;
- unexpected source schema or classification change;
- authentication compromise;
- revoked source rights;
- unapproved Agent, asset, collaborator, or policy change.

Stop refreshes and access when a stop condition is met. Do not keep publishing stale data merely to preserve availability unless the agreement and incident procedure explicitly authorize it.

## Revocation

A revocation runbook must identify the exact recipient, share or Clean Room, Agent, credentials, grants, schedules, and dependent outputs. Perform and evidence the approved actions:

1. Disable scheduled refreshes and package syncs.
2. Remove or deactivate the recipient, share, Clean Room collaborator, invitation, or grant as applicable.
3. Revoke or expire bearer credentials or federation trust.
4. Confirm the recipient can no longer access the assets.
5. Preserve required audit and approval evidence.
6. Apply contractual deletion or retention obligations to exported or recipient-held copies through the legal process.
7. Notify the named owners and close the access-review record.

Platform revocation cannot recall data that a recipient was already permitted to download or copy. Prefer modes that disable downloads or expose only the minimum necessary data when this matters.
