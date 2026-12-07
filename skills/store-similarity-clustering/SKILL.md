---
name: store-similarity-clustering
description: >-
  Classify stores into transparent format and trade-area tiers, find similar stores with Gower distance and clustering, and publish versioned cohorts for comp sets, matched pilot controls, and benchmarks. Keeps performance separate from the features that define peers. Use when a new or remodeled site needs comparable stores, a pilot needs balanced controls, or franchisee benchmarks need peer groups; generate clearly labeled synthetic stores when approved data is unavailable.
metadata:
  category: Store analytics
  summary: "Define comparable stores from structure and location, then version the cohorts."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Store Similarity and Clustering

## Overview

Build a governed, explainable view of which stores are comparable. A store's peers are defined by what it is and where it sits: building format, site capabilities, region and urbanicity, trade-area aggregates, and traffic and channel structure. Performance is measured afterward, against those peers, and never used to form them. Otherwise every cohort becomes a sales tier and the comparison is circular.

The skill produces three things: a rule-based tier for each store (the transparent layer), a ranked peer list with a reason for each pair (the decision layer), and optionally a versioned clustering that gives a stable name to a group for benchmarks.

Treat cohorts and peer lists as decision support. They tell a reviewer which stores to compare, not which store to fund, discipline, or price.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Show, save, or send any cohort, franchisee, or benchmark aggregate built from fewer stores than the approved `minimum_cohort_size`, or while that value is still null. Suppress it.
- Share any cohort, peer, or benchmark result outside the owning team, including with franchisees, suppliers, or other partners, before the benchmark privacy policy named in `benchmark_sharing.policy_reference` is approved. Internal peer lists and comp sets for the team's own analysis, such as pilot controls, do not need that policy. They still follow the minimum cohort size and the approval stop points above.
- Invent a store or site attribute. For a new or remodeled site, ask for the feature values or mark them `missing`. Never fill in a profile for a real site.
- Form peers, tiers, or clusters from sales, order accuracy, service time, or any other performance measure.
- Use race, ethnicity, or other demographic composition to infer an individual's protected characteristic, or the characteristics of a guest, employee, or franchisee.
- Present synthetic stores, or results built from them, as real store performance or as benchmarks.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## When to Use

Use this skill when the user needs to:

- choose a comp set for a new or remodeled store from existing stores with comparable format, site, and market;
- select matched control stores for a pilot, with pre-period balance checks;
- define peer or benchmark cohorts, for internal review or for franchisee benchmarks;
- explain why two stores are considered similar;
- classify stores into a small, named set of formats or tiers from approved attributes;
- create a demonstration with synthetic stores when approved store data is unavailable.

Do not use this skill to rank stores on performance, set prices, decide staffing or site approvals alone, choose benchmark thresholds, or group stores by demographic composition.

## Prerequisites

Collect or resolve:

- the approved store master and structural attributes (format, fuel positions, square feet, seating, parking, EV chargers, car wash, foodservice capability) with owners and as-of rules;
- region, climate, and urbanicity classifications and their vintage;
- trade-area definition, and approved aggregate demographics from the census-demographics-enrichment skill (v0.1.0; check its catalog for each metric, see Source routing);
- traffic and channel-mix sources with the fixed structural window, kept separate from the performance window;
- performance sources for evaluation only, with the approved metric definitions;
- the cohort owner, the feature weights rationale, the minimum cohort size, and the stability thresholds;
- for any external sharing, the approved benchmark policy and its contributor threshold;
- target Databricks profile, catalog, schema, compute, owners, readers, and classification.

Resolve the Databricks profile before every workspace CLI operation and pass `--profile <name>`. Do not silently use the CLI default.

## Source routing

If governed store master, structure, and performance tables already exist, profile and reuse them.

If store attributes, classifications, or trade-area sources must be acquired from an API, file delivery, or other external system, use [external-ingestion](../external-ingestion/SKILL.md) first. This skill starts from its approved outputs.

Trade-area demographics come from the `census-demographics-enrichment` skill (v0.1.0). Its catalog has median household income (`median_household_income`, ACS 5-year). It has no land-area metric, so population density cannot be computed from it yet, and it has no workplace-inflow metric, because workplace data is out of scope there. Keep those two features `missing` or out of the contract until a catalog version bump adds a source. Do not present results that depend on a missing feature as final.

If source samples are unavailable, use `scripts/generate_synthetic_store_attributes.py` for a local smoke test. For workspace-scale synthetic data, use the `databricks-synthetic-data-gen` skill after the user approves the catalog, schema, and write. Keep synthetic rows isolated and set `is_synthetic = true`.

## Quick Start

1. Confirm the use, the as-of date, the owners, and which sources are approved. For a new or remodeled site, ask for every feature value in the contract. A value the user does not know is `missing`, not a guess. Do not build a comp set for a site with no attributes. A clearly labeled test profile may be used only in a synthetic run.
2. Draft the feature contract from [assets/feature-contract.template.json](assets/feature-contract.template.json) and validate it:

   ```bash
   python3 skills/store-similarity-clustering/scripts/validate_feature_contract.py \
     path/to/feature-contract.json --allow-draft
   ```

3. Read [references/feature-contract.md](references/feature-contract.md) to set roles, missing-value policies, and weights. Keep every performance measure as `evaluation_only`.
4. Generate labeled synthetic stores for a local check:

   ```bash
   python3 skills/store-similarity-clustering/scripts/generate_synthetic_store_attributes.py \
     --output-dir /tmp/store-similarity-samples --stores 60 --seed 42
   ```

5. Compute the five nearest peers for each store on the synthetic extract:

   ```bash
   python3 skills/store-similarity-clustering/scripts/gower_peers.py \
     --input /tmp/store-similarity-samples/store_attributes.csv \
     --contract path/to/feature-contract.json --allow-draft \
     --id-column location_id --k 5 --output /tmp/store-similarity-samples/peers.csv
   ```

   Drop `--allow-draft` only after the contract is approved. Use an output path outside the repository for real data.

6. Review the rule tiers, peer explanations, and coverage with the cohort owner. Add clustering only if a fixed group is needed.
7. Obtain approval before workspace writes, metric views, grants, schedules, model registration, or any external release.

## Workflow

### 1. Define the contract

Start from the template. For each feature, record its family, source, as-of rule, type, allowed values, missing-value policy, weight, and role. Validate with `--allow-draft` while the contract is in review and without it once the owners approve.

Keep performance measures as `evaluation_only`. The validator rejects a performance feature used for similarity or in a rule tier.

### 2. Build the feature snapshot

Compute each feature as of a stated date from the approved sources. Record blank rates per feature. A feature with a high blank rate is a data-quality finding; decide with the owner whether it stays in the contract before clustering.

Apply the approved trade-area definition. Demographic features must be aggregate and non-individual, and the validator rejects names that contain protected-characteristic terms.

### 3. Assign rule tiers

Apply `rule_tiers` in order. The first matching tier wins and the last tier is a catch-all. Review tier sizes. A tier so large that it stops being a comparison group needs a narrower rule.

### 4. Find peers

Use Gower distance over the similarity features (see [references/methods-and-validation.md](references/methods-and-validation.md)). `scripts/gower_peers.py` returns each store's nearest peers with:

- `similarity` and `distance`;
- `weight_coverage`, the share of total weight actually compared; a low value means the pair shares little observed data;
- `shared_features` and `differing_features`, the reasons a reviewer can check.

Check weight sensitivity before accepting a peer set that depends on one family.

### 5. Cluster only when needed

If a named, stable group is needed for benchmarks or reporting, choose a method (k-prototypes, one-hot k-means, or hierarchical clustering on the Gower matrix) and log the run with MLflow. Test stability with bootstrap resampling and silhouette, and merge or reject cohorts below the minimum size. Record the cluster-count rule.

### 6. Evaluate with performance, after the cohorts exist

Use evaluation-only measures to compare cohorts. A cohort that separates almost perfectly on sales is a warning that the features have become a sales tier. Return to the contract.

### 7. Use the cohort for its decision

- **Comp set for a new or remodeled site:** use the peers as of the opening or remodel date, exclude stores in their own remodel or relocation windows, and present the comparison as a reference range with its uncertainty. See the matched-control reference for the balance logic that also applies.
- **Matched controls for a pilot:** select controls before the pilot starts, check pre-period balance, and record the selection. Read [references/matched-control-selection.md](references/matched-control-selection.md).
- **Benchmark cohorts:** publish only aggregates that pass the approved threshold. Recipient exclusion, dominant-contributor checks, complementary suppression, and differencing tests come from [benchmark-privacy.md](../franchise-partner-data-sharing/references/benchmark-privacy.md).

### 8. Govern and publish

Write feature snapshots, peer sets, and cohort assignments to governed tables with effective dates, contract versions, and run IDs. Close prior assignment rows rather than overwriting them. Expose cohort KPIs through a metric view so dashboards and Genie use one definition. Read [references/pipeline-and-governance.md](references/pipeline-and-governance.md) before creating any of these objects.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | yes for workspace work | Explicit Databricks profile. |
| `catalog` / `schema` | yes for workspace work | Governed targets for snapshots, peers, and assignments. |
| `feature_contract` | yes | Versioned features, roles, weights, missing-value policies, and rule tiers. |
| `as_of_date` | yes | Date at which features and peers are computed. |
| `peer_count_k` | yes | Peers per store; a design choice, not a privacy threshold. |
| `minimum_cohort_size` | yes before clustering | Smallest allowed cohort; set by the cohort owner. |
| `stability` | yes before clustering | Bootstrap iterations, minimum Jaccard, silhouette floor. |
| `benchmark_policy_reference` | yes for external sharing | Approved disclosure policy. The model does not choose its threshold. |
| `synthetic_mode` | no | Local generated stores for smoke tests. |

## Expected Outputs

- validated feature contract with owners, weights, and missing-value policies;
- feature snapshot with blank-rate report;
- rule-tier assignments and tier size review;
- per-store peer lists with similarity, coverage, and explanations;
- optional clustering run with stability and silhouette report;
- matched-control selection record and pre-period balance table when used for a pilot;
- governed, effective-dated cohort assignments and a cohort KPI metric view after approval;
- runbook for adding new stores, relocations, remodels, contract changes, and source corrections.

Example from the synthetic generator (`--stores 60 --seed 42`, template contract, `--k 3`; fictional stores, columns trimmed):

```text
store_id,peer_rank,peer_id,similarity,weight_coverage
SYN-LOC-0002,1,SYN-LOC-0028,0.9232,1.0
SYN-LOC-0002,2,SYN-LOC-0029,0.8946,1.0
SYN-LOC-0002,3,SYN-LOC-0022,0.881,1.0
```

The full row for rank 1 explains the match with `shared_features` (format_type, has_drive_thru, car_wash, foodservice_type, census_region, urbanicity, traffic_count_band) and `differing_features` (climate_zone: mixed vs cold | ev_chargers: 2 vs 0 | daypart_breakfast_share: 0.199 vs 0.164). A reviewer checks those reasons, not the score alone.

## Guardrails

- Peers, cohorts, and matched controls are decision support. Do not present them as a forecast, a causal effect, or an instruction to change a store's operations, prices, staffing, or franchise standing.
- Do not use performance measures to form peers or clusters. Use them only to evaluate cohorts that were formed from structure and location.
- Do not use race, ethnicity, religion, national origin, sex, disability, or similar composition measures in any feature, peer set, cohort, or control selection. Do not infer any guest, employee, franchisee, or individual attribute from trade-area data. Route any protected-characteristic question to legal and compliance review.
- Do not choose a benchmark threshold `k` or claim that k-anonymity makes a competitive measure safe. Benchmark releases follow the approved policy in `benchmark-privacy.md`.
- Do not share cohort-level results with a franchisee, supplier, or other external recipient until the recipient's own stores are excluded before the threshold test and the release rules pass.
- Do not compute, show, save, or send a cohort, franchisee, or benchmark aggregate built from fewer stores than `cohorting.minimum_cohort_size`, or while that value is null. Suppress the result, say that it was suppressed, and do not write it to any table until the cohort owner sets the threshold and approves the write.
- Do not select matched controls using post-period outcomes. Do not claim an effect from a matched comparison without an approved experiment or design.
- Keep synthetic rows labeled, isolated, and out of production metrics, assignments, and benchmarks.
- Require explicit approval before workspace writes, metric views, grants, schedules, model registration, or external sharing.

## References

- [Feature contract](references/feature-contract.md)
- [Methods and validation](references/methods-and-validation.md)
- [Matched-control selection](references/matched-control-selection.md)
- [Pipeline and governance](references/pipeline-and-governance.md)
- [Feature contract template](assets/feature-contract.template.json)
- [Benchmark privacy](../franchise-partner-data-sharing/references/benchmark-privacy.md)
- [External ingestion](../external-ingestion/SKILL.md)
