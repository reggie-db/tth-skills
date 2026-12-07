# Feature contract

Read this before choosing features, weights, or missing-value rules. Start from [assets/feature-contract.template.json](../assets/feature-contract.template.json) and validate with `scripts/validate_feature_contract.py`.

## Roles

Every feature has exactly one role:

| Role | Used for | Allowed families |
|---|---|---|
| `similarity` | Gower peer distance, clustering inputs, and rule-tier conditions | All structural families |
| `evaluation_only` | Comparing cohorts after they are formed | `performance_evaluation` only |

Performance measures (sales, transactions, speed, accuracy, comps, margin) are never similarity features and never appear in a rule-tier condition. The validator rejects both. This keeps a cohort from becoming a sales tier, which would make every comparison circular: stores that sell more are grouped with stores that sell more, and the benchmark then reports what the grouping already assumed.

Traffic and channel-mix features are structural only when they are computed from a fixed window that does not overlap the performance window used for evaluation. Document the window in the feature definition. If channel mix is derived from the same sales ledger used for performance, a reviewer must confirm that the cohort is not reproducing sales tiers under another name.

## Families

| Family | Examples | Notes |
|---|---|---|
| `format_building` | format type, drive-thru presence | Usually the highest-weight family; format changes what a store can do. |
| `site_attributes` | fuel positions, interior square feet, seating, parking, EV chargers, car wash, foodservice type | Use counts or capability flags from the approved store master or equipment inventory, not free text. |
| `region_urbanicity` | census region, climate zone, urbanicity | Use approved classifications and record their vintage. |
| `trade_area_demographics` | median household income, population density, commuter share | Aggregate only. Income comes from census-demographics-enrichment v0.1.0 (`median_household_income`). Density and commuter share have no source there yet; see the SKILL.md Source routing section. See the guardrail below. |
| `traffic_channel_daypart` | traffic band, dine-in, digital, and daypart shares | Fixed structural window. See the note above. |
| `performance_evaluation` | average weekly sales, service seconds, order accuracy | Evaluation only. |

## Feature fields

Each feature declares:

- `feature_id`: lowercase snake_case, unique;
- `family` and `description`, including the source table or classification and its as-of rule;
- `type`: `categorical`, `ordinal`, `binary`, or `numeric`;
- `allowed_values` for categorical and ordinal features, in order for ordinal features;
- `transform`: `none` or `log1p` for numeric features. Use `log1p` for right-skewed measures such as square feet, parking, population density, and income so one large site does not dominate the range;
- `missing_policy`;
- `weight` for similarity features, a positive number that expresses relative importance, not an estimated effect;
- `role`.

### Missing-value policies

| Policy | Meaning | Use when |
|---|---|---|
| `require_value` | A store with a blank value cannot be scored. | Format, urbanicity, foodservice type: a blank is a data defect to fix, not a value to infer. |
| `separate_missing_level` | Blank becomes its own category. | Categorical or binary features where "unknown" is itself informative and reviewable. |
| `skip_feature_for_pair` | The feature is left out of a pair's average when either store is blank; the pair's coverage is reported. | Numeric site counts and aggregate demographics. Do not fill with the mean silently. |

Report how many stores are blank on each feature before clustering. A feature with a high blank rate is a data-quality finding, and the owner should decide whether it stays in the contract.

## Weights

Weights express how much a difference should matter in peer selection. Set them with the cohort owner and record the rationale. Do not fit weights to sales, because that reintroduces the performance circularity described above. Sensitivity checks (for example, halving or doubling each family's weight) show whether peers change materially. A peer list that depends on one weight should be flagged.

## Rule tiers

Rule tiers are the transparent first layer. Each tier has conditions that are all true (AND), tiers are evaluated in order, the first match wins, and the last tier is a catch-all with an empty `conditions` array. Operators are `eq`, `in`, `gte`, and `lte`.

Rule tiers answer "which stores are obviously comparable" and give operators a label they can explain. Use them before clustering. If the tiers already give stable, reviewable groups for a use case, clustering may not be needed.

## Trade-area definition

Demographic and traffic features depend on how the trade area is defined. Record the definition in `trade_area_definition`. Where the trade area is a fixed-radius or polygon-covered set of H3 cells, record the H3 resolution. The Databricks H3 SQL functions `h3_longlatash3` and `h3_polyfillash3` (see the function list in the [H3 geospatial functions reference](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-h3-geospatial-functions)) can assign points and polygons to cells. Drive-time or other network trade areas are outside this contract and need their own approved definition.

## Guardrail: demographics and protected characteristics

Trade-area demographics describe places, not people. They can still act as proxies for protected characteristics. Race, ethnicity, religion, national origin, sex, disability, and similar composition measures must not be features in comp sets, matched controls, benchmark cohorts, assortment, pricing, staffing, or site decisions. The validator rejects feature names containing these terms and fails closed; a legal and compliance review decides any exception, and this skill does not grant one.

Use aggregate, non-individual measures such as median household income, density, or commuter share only when the cohort's use has been reviewed for disparate effect. Never derive a guest, employee, or franchisee attribute from a trade-area measure.

## Versioning

A contract change is a new `contract_version` and can change which stores are peers. Do not edit a published contract in place. Historical assignments keep the contract version that produced them, so a reader can always reproduce an old peer set.
