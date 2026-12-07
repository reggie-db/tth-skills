---
name: franchise-partner-data-sharing
description: >-
  Design governed per-franchisee and per-supplier data products using OpenSharing, Unity Catalog, Clean Rooms, and optional Genie Clean Room, with recipient scoping, k-anonymous peer benchmarks, audit, revocation, and agreement controls. Use when replacing emailed partner extracts or enabling controlled partner analytics; for acquiring source data first use external-ingestion.
metadata:
  category: Franchise
  summary: "Share partner-scoped data and privacy-protected peer benchmarks without emailed extracts."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Franchise Partner Data Sharing

## Overview

Design one governed sharing contract per materially different agreement and expose only the rows, columns, measures, and retention period that contract allows. Replace emailed extracts with revocable OpenSharing shares, Clean Rooms, or partner-specific Genie Clean Rooms. Build peer benchmarks from approved, precomputed cohorts whose contributor count and disclosure controls are enforced before publication.

Treat 16 CFR 436 and franchise or supplier agreement terms as legal-review anchors, not technical authorization. Obtain approval before creating recipients, shares, Clean Rooms, Genie Agents, schedules, grants, or credentials.

Databricks documentation now calls Delta Sharing **OpenSharing**. Preserve `DELTA_SHARING` names where the platform API or SQL syntax still uses them.

## When to Use

Use this skill to:

- replace recurring franchisee or supplier extracts with governed shares;
- scope one common data product by recipient properties;
- publish peer benchmarks without exposing another operator or supplier;
- choose between OpenSharing, a Clean Room, Genie Clean Room, or a Genie Agent snapshot;
- add partner access audit, entitlement review, expiration, revocation, and incident procedures.

If the requested source is not yet available in governed tables, use `external-ingestion` to propose authorized ingestion from an API, connector, file, webhook, or document source. Do not invent a data source or start collection without its source contract and approvals.

## Prerequisites

Collect:

- agreement owner, legal reviewer, approved purpose, permitted fields, redistribution terms, retention, and termination behavior;
- recipient organization, partner type, identity, Databricks status, authentication option, and technical owner;
- source tables, grain, update cadence, classification, owner, and lineage;
- franchisee, supplier, location, product, agreement, and effective-date entitlement keys;
- benchmark measures, peer dimensions, periods, contributor unit, approved `k`, and additional disclosure controls;
- expected audience, refresh SLA, support owner, and evidence-retention requirements.

Use [assets/share-contract.template.json](assets/share-contract.template.json) as the approval artifact. Validate drafts with:

```bash
python3 skills/franchise-partner-data-sharing/scripts/validate_share_contract.py \
  path/to/share-contract.json --allow-draft
```

## Workflow

### 1. Approve the sharing boundary

Record the contractual right, purpose, recipient, assets, fields, grain, retention, redistribution rules, and termination behavior. Require named legal and data owners. Do not infer sharing rights from internal table access or from the existence of a franchise relationship.

Do not share individual competitor prices, future pricing intentions, credential material, payment-card data, or another partner's identifiable operations. Escalate sensitive or competitively significant measures for legal review.

### 2. Choose the delivery mode

Read [references/sharing-patterns.md](references/sharing-patterns.md). Prefer the least expansive mode that meets the need:

- Unity Catalog grants for users governed inside the same metastore.
- Databricks-to-Databricks OpenSharing for an external Databricks recipient.
- Databricks-to-Open OpenSharing for a non-Databricks recipient; prefer OIDC federation.
- Clean Rooms when parties must compute together without exposing source data.
- Packaged Clean Rooms for repeatable provider-authored collaboration packages.
- Genie Clean Room for one-to-one conversational analysis over partner-safe assets.
- OpenSharing Genie snapshot only when disclosure of the underlying data and Agent instructions is intentional.

Do not use ordinary emailed files as the recurring production channel. A one-time export requires the same contract, human approval, secure delivery, expiry, and evidence controls.

### 3. Enforce recipient scope in the shared asset

Model entitlements as effective-dated partner-to-franchisee, supplier, location, product, and agreement mappings. For OpenSharing, expose a dynamic view using `CURRENT_RECIPIENT('property')`, a recipient-property partition, or a separately materialized partner output.

Do not share a sensitive base table based only on Unity Catalog row filters, masks, or ABAC. These controls do not govern OpenSharing recipient access to the shared asset. Test dynamic views through a controlled self-recipient because the provider cannot directly query a `CURRENT_RECIPIENT` view as the recipient.

Use one parameterized share only when recipients have the same approved asset definition, cadence, retention, and benchmark policy. Otherwise use separate shares or separately materialized products.

### 4. Build peer benchmarks

Read [references/benchmark-privacy.md](references/benchmark-privacy.md). The contract must name the approved policy; this skill does not choose `k`.

At minimum:

- count distinct peer entities, not source records;
- optionally remove the recipient's entity before testing `k`;
- suppress the entire output row below `k`;
- permit only approved dimensions and periods;
- prevent arbitrary filters from creating smaller cohorts;
- apply approved rounding or bucketing, dominant-contributor limits, complementary suppression, and overlap/differencing controls;
- publish peer count and policy version, but not contributor identities or suppressed values.

K-anonymity alone does not make sensitive or competitive metrics safe. Validate each benchmark family against its agreement, concentration, sensitivity, and reconstruction risk.

### 5. Add Genie only over recipient-safe assets

Read [references/genie-clean-room.md](references/genie-clean-room.md) before proposing either Genie mode.

Genie Clean Room is useful when one provider and one recipient need natural-language analysis while provider data, instructions, and examples remain hidden and downloads remain disabled. Create a separate safe Agent and Clean Room per partner. Attach only recipient-scoped views and precomputed k-safe benchmark outputs.

Do not attach a multi-partner raw table. Natural-language answers may reveal row-level values; Genie Clean Room does not enforce an aggregation threshold or answer-size limit, and recipient conversations are not recorded in Clean Room events or audit logs. Set a daily prompt limit, record the Beta acknowledgement and documentation verification date, sync changes deliberately, and benchmark adversarial questions for exact rows, other partners, small cohorts, extrema, overlaps, and reconstruction.

OpenSharing Genie snapshots disclose a point-in-time copy of data assets and instructions that the recipient mounts and owns locally. They do not sync automatically, cannot contain Metric Views, and should be used only when that disclosure is intentional.

### 6. Validate, approve, and deploy

Before any workspace mutation:

1. Validate the completed contract without `--allow-draft`.
2. Reconcile each asset to its source owner, agreement, scope rule, and benchmark policy.
3. Test positive, negative, expired, malformed, and cross-partner recipient-property cases.
4. Test every benchmark at `k-1`, `k`, and `k+1`, plus dominant-contributor and differencing cases.
5. If Genie is used, run the privacy and answer-quality benchmark set before invitation.
6. Obtain explicit approval for recipients, shares, Clean Rooms, Agents, credentials, grants, and schedules.
7. Deploy with the explicitly resolved Databricks profile and record identifiers without storing secrets.

### 7. Operate, audit, and revoke

Read [references/audit-and-operations.md](references/audit-and-operations.md). Use `system.access.audit` for OpenSharing activity and `system.access.clean_room_events` for Clean Room events. Do not claim that those logs contain Genie Clean Room recipient prompts or conversations.

Review entitlements and agreement status on a fixed cadence. Alert on failed refreshes, unexpected volume, access after expiration, authentication failures, scope-test failures, and benchmark-policy changes. Revocation must remove access, stop refreshes, expire credentials or federation, and preserve evidence according to the approved retention policy.

## Guardrails

- Store credential references only. Never place bearer tokens, activation links, OIDC secrets, or recipient credential files in contracts, notebooks, tables, chat, or source control.
- Prefer OIDC federation over long-lived bearer tokens for Databricks-to-Open sharing.
- Never expose a sensitive base table and assume internal row filters, masks, or ABAC protect external recipients.
- Never publish a benchmark row below the approved contributor threshold.
- Do not let partner-controlled filters weaken cohort protections.
- Do not represent Genie Clean Room conversations as fully auditable.
- Do not create or modify external access without explicit approval.

## Expected Outputs

- approved share contract and legal-review references;
- recipient and effective-dated entitlement model;
- partner-safe dynamic views, property partitions, or materialized outputs;
- k-safe benchmark definitions, tests, and policy metadata;
- OpenSharing or Clean Room design with authentication and revocation plan;
- optional partner-specific Genie Clean Room design and adversarial benchmark results;
- audit queries, access-review evidence, incident procedure, and revocation runbook;
- deployment identifiers and verification report after approval.
