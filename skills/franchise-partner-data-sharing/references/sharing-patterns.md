# Sharing patterns

Choose the narrowest delivery pattern that satisfies the recipient and agreement.

## Decision table

| Need | Preferred pattern | Important constraint |
|---|---|---|
| Govern users in the same metastore | Unity Catalog grants over partner-safe views | Keep entitlement mappings effective-dated and test group membership. |
| Share with another Databricks organization | Databricks-to-Databricks OpenSharing | Use recipient properties for parameterized scope only when contracts and assets match. |
| Share with a non-Databricks organization | Databricks-to-Open OpenSharing | Prefer OIDC federation; treat bearer credentials as exceptional controlled secrets. |
| Compute jointly without exposing source data | Clean Room | Approve notebooks, outputs, collaborators, and permitted computation. |
| Distribute a repeatable provider-authored collaboration | Packaged Clean Room | Version the package and validate every permitted output. |
| Provide conversational one-to-one analysis while hiding provider assets and instructions | Genie Clean Room | Use one partner-safe Agent per recipient and acknowledge the privacy/audit limitations. |
| Give recipients a modifiable local Genie Agent | OpenSharing Genie snapshot | Data and instructions are disclosed as a point-in-time snapshot; Metric Views are unsupported. |

## Recipient scoping

Use an effective-dated entitlement model with at least:

- recipient or partner ID;
- franchisee or supplier ID;
- allowed location, product, agreement, region, or other scope keys;
- valid-from and valid-through timestamps;
- agreement and approval references;
- entitlement status and change evidence.

For OpenSharing, safe scoping options are:

1. A dynamic view that evaluates `CURRENT_RECIPIENT('property')`.
2. A shared table partitioned by a recipient property using `CURRENT_RECIPIENT().property`.
3. A separately materialized table or view for each recipient.

Dynamic-view recipient functions require a compatible runtime; current documentation states Databricks Runtime 14.2 or later for dynamic views. Recipient-property table partitions require Databricks Runtime 12.2 LTS or later. Recheck current documentation before implementation.

The provider cannot directly query a `CURRENT_RECIPIENT` dynamic view with recipient context. Create a controlled self-recipient and test:

- the expected partner and every allowed child entity are visible;
- another partner's entities are absent;
- expired and future entitlements are absent;
- missing, malformed, unexpected-case, and duplicated properties fail closed;
- column and row counts reconcile to the approved source boundary.

Unity Catalog row filters, column masks, and ABAC policies do not govern OpenSharing recipient access to the shared asset. Never share a sensitive base table and assume those internal controls will protect an external recipient. Share the already-safe view, property-filtered partition, or materialized output.

## Parameterized versus separate shares

One parameterized share can reduce operational duplication when every recipient has the same:

- approved schema and field set;
- refresh schedule and service level;
- retention and termination behavior;
- benchmark definition and disclosure policy;
- support and incident model.

Use separate shares or products when any of those differ. A shared implementation must not silently widen an agreement to make the code simpler.

## Authentication

For Databricks-to-Open sharing, prefer OIDC federation when the recipient supports it. If a bearer-token recipient is unavoidable, define a short controlled lifetime, an approved handoff, secure storage, rotation, incident response, and immediate revocation. Do not store tokens, activation links, profiles, or credential files in the share contract or repository.

## Current references

Verified 2026-11-11:

- OpenSharing overview: <https://docs.databricks.com/aws/en/delta-sharing/>
- Add dynamic views to a share: <https://docs.databricks.com/aws/en/delta-sharing/create-share#add-dynamic-views-to-a-share-to-filter-rows-and-columns>
- Add table partitions to a share: <https://docs.databricks.com/aws/en/delta-sharing/create-share#add-table-partitions-to-a-share>
- Row filters and column masks: <https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/>
- Clean Rooms: <https://docs.databricks.com/aws/en/clean-rooms/>
