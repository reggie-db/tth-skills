# Methods and validation

Read this before choosing a method or approving a cohort definition. The order matters: start with transparent rules, add similarity for peer lookup, and use clustering only when a fixed set of groups is needed.

## Stage 1: rule-based tiers

Apply the contract's `rule_tiers` to the as-of feature snapshot. Output one tier per store with the first matching tier and the conditions it met. This stage needs no training and each assignment can be read by an operator.

Check before accepting the tiers:

- every store lands in exactly one tier (the catch-all guarantees this);
- no tier is so large that it stops being a comparison group;
- no tier is so small that it fails the minimum cohort size;
- no tier is defined by performance.

## Stage 2: Gower similarity and k nearest peers

Gower's general coefficient (Gower, 1971; DOI [10.2307/2528823](https://doi.org/10.2307/2528823)) averages per-feature similarities for mixed data types and handles missing values by leaving a feature out of a pair. For two stores *i* and *j* over features *k* with weight *w_k*:

```text
S_ij = sum_k( w_k * s_ijk ) / sum_k( w_k )      where the sums run over features observed for both stores
d_ij = 1 - S_ij
```

Per-feature similarity:

- numeric: `s = 1 - |x_i - x_j| / R`, where `R` is the observed range of the feature;
- ordinal: the same formula applied to level positions;
- categorical and binary: `s = 1` if equal, otherwise `0`.

`scripts/gower_peers.py` implements this with the standard library. It returns each store's `k` nearest peers, the similarity, the `weight_coverage` (share of total weight actually compared), the features that match, and the three most different features with their values. That explanation is the "why these stores are similar" output; a reviewer should read it for every peer set used in a decision.

The script is O(n²) in Python and is meant for review extracts of a few thousand stores. For fleet-scale runs, compute the same distances in Spark with a pandas or PySpark UDF and check against the script on a fixed sample before using the production output.

### Checks for Gower peers

- **Symmetry and self-exclusion.** `d_ij = d_ji` and a store is never its own peer. The script enforces both.
- **Coverage.** A pair compared on 40 percent of the weight is not comparable with one compared on 100 percent. Flag peers below an approved coverage floor.
- **Weight sensitivity.** Rerun with each family's weight halved and doubled. Report how often the top-k set changes.
- **Ties.** Ties are broken by peer identifier. Say so in the output.

## Stage 3: clustering (optional)

Use clustering when the business needs a fixed partition, such as a benchmark cohort with a stable name, not a per-store neighborhood.

| Method | When it fits | Notes |
|---|---|---|
| k-prototypes | Mixed numeric and categorical features, moderate fleet size | Combines a numeric distance with a categorical mismatch count. Scale numeric features first and state the categorical weight. Cited in the literature as Huang (1997, 1998); verify the exact reference before publication. |
| k-means on scaled numeric plus one-hot categoricals | Mostly numeric features | Simple and fast, but one-hot encoding over-weights high-cardinality categories unless the weights are adjusted. |
| Hierarchical (agglomerative) on the Gower matrix | Small fleets or when a dendrogram helps reviewers pick a cut | Memory grows with the square of store count. Records the linkage and the cut rule. |

Choose the cluster count from stability and reviewability, not from the sales spread. Record `cluster_count_policy` in the contract with the approved rule.

## Validation

### Stability

Run bootstrap resampling of stores (for example, 50 iterations, drawing 80 percent without replacement). For each run, compute the Jaccard similarity between the original and resampled cluster membership of the same stores, then average. The contract's `min_mean_jaccard` is the floor. A cohort below the floor is unstable and should be merged, split less, or redefined.

Also check the silhouette score on the Gower distance. A silhouette near zero or below `silhouette_floor` means the groups overlap heavily; this is information, not a failure, and the output should say so.

### Explainability

For each cohort, produce:

- the defining rule tier or medoid stores;
- the features where members agree most and differ least;
- the features that separate this cohort from its nearest neighbor cohort.

A cohort without a sentence a store manager could check against their own site is not ready.

### Minimum cohort size

Set `minimum_cohort_size` with the cohort owner. Small cohorts produce unstable comparisons and, for benchmarks, can disclose individual operators. A cohort under the size floor is merged with its nearest neighbor by Gower distance or reported as unassigned. The cohort-size rule is an analytical quality control; it is separate from the benchmark release threshold in [benchmark-privacy.md](../../franchise-partner-data-sharing/references/benchmark-privacy.md).

### Performance evaluation

After cohorts are formed, compare performance across cohorts with evaluation-only features. Report the spread within and between cohorts, and check whether the cohort explains more variation than the tiers alone. A cohort that is only a sales tier will look very well separated on sales; reject that result as circular and return to the feature contract.

## Failure signals

Stop and return to the feature contract when:

- a cohort separates almost perfectly on a single performance measure;
- one feature with a high blank rate drives most of the distance;
- a single family's weight decides most peer sets;
- the output cannot be explained without the word "cluster";
- a cohort's composition changes sharply between two as-of dates with no real store change.

## Evaluation set

Create a labeled review set with the operations and cohort owners: pairs of stores judged comparable or not, with a reason. Measure the share of top-k peers the reviewers accept. Synthetic data from `scripts/generate_synthetic_store_attributes.py` can test the pipeline and the planted archetypes, but it cannot establish that real peers are useful.
