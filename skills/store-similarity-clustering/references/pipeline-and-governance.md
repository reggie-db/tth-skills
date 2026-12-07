# Pipeline and governance

Read this before creating tables, metric views, models, or schedules. Every workspace write, grant, schedule, and model registration needs explicit approval, and the target profile must be resolved and passed with `--profile <name>`.

## Layers

| Layer | Table (example name) | Content | Access |
|---|---|---|---|
| Source | `<catalog>.<schema>.store_master`, `store_structure`, `store_performance_daily` | Approved structural and performance sources, read-only to this skill | Existing owners |
| Feature snapshot | `store_feature_snapshot` | One row per store and as-of date with contract-defined features and blank flags | Cohort analysts |
| Rule tier | `store_rule_tier` | Tier, matched conditions, contract version | Operations and cohort owners |
| Peer set | `store_peer_set` | Store, as-of date, rank, peer, similarity, coverage, explanation fields, contract version | Restricted; comp-set users |
| Cohort assignment | `store_cohort_assignment` | Store, cohort ID, method, effective_from, effective_to, run ID, contract version | Governed; benchmark source |
| Evaluation | `store_cohort_evaluation` | Cohort-level stability and performance measures | Analysts |
| Model run | MLflow experiment | Parameters, metrics, and artifacts for each clustering run | Cohort owners |

Keep the peer set and cohort assignment separate. A peer set answers "what is comparable to this store now". A cohort assignment is a versioned, named group that other reports depend on.

## Versioned assignments

Cohort assignments are effective-dated. When a store's structure changes (for example, it adds a drive-thru or a fuel island), the new feature snapshot may move it to a different cohort. Close the prior row by setting `effective_to` and insert a new row with `effective_from`. Do not overwrite history, because reports for earlier periods must reproduce the cohort that was in force then.

Record the contract version and run ID on every row. Reprocessing under a new contract creates new rows with a new version and does not rewrite history silently.

Use the same as-of rule for features used in an assignment and for any downstream report. A report built after the fact must not use features captured after the period it describes.

## Run mechanics

1. Validate the feature contract (`validate_feature_contract.py`).
2. Build the feature snapshot for the as-of date from approved sources.
3. Apply rule tiers, then compute peers with Gower distance on a sample to check the output before scaling.
4. If clustering is used, run it with the same snapshot and log a run in MLflow.
5. Review stability, explanations, and tier sizes with the cohort owner.
6. Write the assignment with effective dates after approval.

## MLflow tracking

Use MLflow experiments to track clustering runs. The Databricks documentation describes an experiment as "a collection of related runs" and the tracking API as logging "parameters, metrics, tags, and artifacts from a model run" ([Track model development using MLflow](https://docs.databricks.com/aws/en/mlflow/tracking)). For this skill:

- parameters: contract version, similarity method, `k`, clustering method, cluster-count rule, random seed, bootstrap iterations;
- metrics: mean bootstrap Jaccard, silhouette on the Gower distance, share of stores in the smallest cohort, blank rates;
- artifacts: the contract JSON, the explanation sample, and the balance and stability report.

Clustering assignments are data, not a deployed model. Register a model in Unity Catalog only if a fitted encoder or scoring function is reused for new stores, and follow the approval path in the MLflow model lifecycle documentation.

## Cohort KPIs as a metric view

Expose cohort-level KPIs through a Unity Catalog metric view so that dashboards and Genie use one definition. The metric view syntax is documented at [Metric views syntax](https://docs.databricks.com/aws/en/metric-views/data-modeling/syntax); its top-level keys include `version`, `source`, `filter`, `joins`, `fields` (the documentation notes that `dimensions` is accepted as a synonym), and `measures`. A minimal sketch, with names to be replaced:

```yaml
version: <documented-version>
source: <catalog>.<schema>.store_performance_by_cohort_day
filter: is_synthetic = false
fields:
  - name: cohort_id
    expr: cohort_id
  - name: business_date
    expr: business_date
measures:
  - name: avg_weekly_sales_per_store
    expr: AVG(weekly_sales_per_store)
  - name: stores
    expr: COUNT(DISTINCT location_id)
```

Before publishing, replace the version placeholder with the value the current documentation specifies and confirm the key set against it. Measures must use the cohort assignment that was in effect on each business date, not the current assignment.

Aggregate outputs with fewer than the approved minimum number of stores must be suppressed or merged, not displayed, and benchmark releases follow [benchmark-privacy.md](../../franchise-partner-data-sharing/references/benchmark-privacy.md).

## Access and classification

- Classify the feature snapshot and peer set as confidential. Peer sets can reveal which stores are competitive comparisons.
- Restrict store-level performance joins to users who need them. Give cohort-level aggregates a broader audience only after the suppression rules are in place.
- Use Unity Catalog grants on the schema and metric view. Do not rely on a dashboard filter to restrict rows.
- Keep franchisee identifiers out of cohort tables that are not restricted to the franchisee's own stores and approved benchmark outputs.

## Synthetic data

Synthetic stores from `generate_synthetic_store_attributes.py` carry `is_synthetic = true` and a manifest label. Write them to a separate schema or clearly marked tables. Exclude synthetic rows from production metrics, cohort assignments, and benchmarks, and check for them in the metric view filter. Do not share synthetic cohorts with franchisees or suppliers.

## Monitoring and drift

Monitor on each run:

- blank rates by feature and the change since the last snapshot;
- tier and cohort size distributions;
- the number of stores whose cohort changed, with reasons;
- the stability metrics from the last approved baseline;
- store openings, closures, remodels, and relocations that did not get structural updates.

A large jump in cohort movement usually means a source or definition changed, not that stores changed. Investigate source changes before accepting the new assignments.

## Runbook items

- How a new store is added to the comp set before it has a full performance history.
- How a relocation or remodel resets or keeps the store's cohort history.
- How a taxonomy or contract change is reviewed, versioned, and communicated.
- How a deletion or correction in a source flows to the peer sets and assignments.
- Who can approve a cohort definition, a benchmark release, and a change to a feature's role.

## Approval gates

Require explicit approval before:

- creating or altering tables, metric views, or grants;
- scheduling or running a recurring cohort job;
- registering an MLflow model;
- sharing cohort-level results with a franchisee, supplier, or other external recipient;
- changing a feature's role or adding a demographic feature.
