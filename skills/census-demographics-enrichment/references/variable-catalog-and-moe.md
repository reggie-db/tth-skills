# Variable catalog, margins of error, and sentinels

The catalog in [../assets/variable-catalog.json](../assets/variable-catalog.json) is the only source of Census variable IDs for this skill. Use it as data. Do not type or guess an ID.

## Catalog structure

Each metric records:

| Field | Meaning |
|---|---|
| `metric_id` | Stable snake_case name used in contracts and tables. |
| `dataset` | `acs5` or `decennial_2020_pl`. |
| `table_id` | ACS or Decennial table, for example `B19013`. |
| `variables` | Estimate IDs for a direct metric or a sum. |
| `numerator`, `denominator` | Estimate IDs for shares and ratios. |
| `method` | `direct`, `sum`, `proportion`, or `ratio`. |
| `moe_method` | `direct`, `root_sum_squares`, `proportion`, `ratio`, or `none`. |
| `kind` | `count`, `share`, `median`, `mean`, or `index`. |
| `aggregation` | `additive`, `weighted_ratio_not_recomputed`, or `not_additive`. |
| `universe` | Universe from the 2024 ACS table shells, as written there. |
| `variable_labels_2024` | Label for each estimate ID, from the 2024 variables metadata. |
| `sentinel_prone` | True when the metric is a median, mean, or index that can return a sentinel. |
| `dollar_basis` | Dollar year behavior for dollar metrics. |
| `verified_vintages` | Vintages where the labels were checked. |
| `use_cases` | Intended analytic use. |

The `verification` section lists the metadata and documentation URLs used to build the catalog. The `reliability_policy` section holds the CV formula and cut-offs. Those cut-offs are a parameter the owner must approve.

Each estimate ID has a matching margin-of-error variable. The MOE ID is the same ID with the final `E` replaced by `M`. The variables metadata lists the MOE in each estimate's `attributes`, for example `B19013_001E` lists `B19013_001M`. Annotation IDs ending in `EA` and `MA` exist but carry text flags, not numbers.

## Variables verified in this build

The catalog has 37 metrics and 104 estimate IDs checked against the 2024 ACS 5-year variables metadata. Universes came from the 2024 ACS table shells workbook. The Decennial entry uses `P1_001N` from the 2020 PL metadata. Its universe title was not checked against a table shell.

Vintage notes that matter:

- `B08301_016E` changed label from "Taxicab" (2023) to "Taxi or ride-hailing services" (2024). The same ID now means a broader concept.
- `B19301_001E` (per capita income) carries the vintage year in its label. The 2023 label read "in 2023 inflation-adjusted dollars", the 2024 label reads "in 2024 inflation-adjusted dollars".
- `B19013_001E` (median household income) carries the vintage year in its label for the same reason.

Labels for the other checked IDs matched between 2023 and 2024 in the spot check.

## Estimates that are not sums

Do not sum these:

- medians: `B01002_001E`, `B19013_001E`, `B25077_001E`, `B25064_001E`;
- per-capita and average values: `B19301_001E`, `B25010_001E`;
- the Gini index: `B19083_001E`;
- rates and shares: combine numerators and denominators, then recompute the share with its proportion MOE. Do not average shares across areas.

When an analysis combines areas, use the catalog's `aggregation` value:

- `additive` counts can be summed across areas, and their MOEs combine by the root-sum-squares rule only when the areas are independent components of the same universe. Note the approximation in the output.
- `weighted_ratio_not_recomputed` shares must be recomputed from summed numerators and denominators, not averaged.
- `not_additive` values need a documented method. The skill does not average medians. Recompute from the microdata, or report each area separately.

## Margin-of-error formulas

Source: Census Bureau, ACS General Handbook, Chapter 8, "Accuracy of the Data" (2020 edition): https://www.census.gov/content/dam/Census/library/publications/2020/acs/acs_general_handbook_2020_ch08.pdf (fetched 2026-12-04). The handbook describes these procedures: MOE for aggregated counts, MOE for proportions, MOE for ratios, and MOE for products, plus the conversion of MOE to standard error and CV.

| Derived measure | Formula | Helper |
|---|---|---|
| Sum of components | `MOE = sqrt(sum(MOE_i^2))` | `moe_sum` |
| Standard error | `SE = MOE / 1.645` (90 percent confidence) | `standard_error` |
| CV | `CV = (SE / estimate) * 100` | `cv_percent` |
| Proportion (numerator is a subset of denominator) | `MOE_p = sqrt(MOE_num^2 - p^2 * MOE_den^2) / den`; if the value under the root is negative, use `sqrt(MOE_num^2 + p^2 * MOE_den^2) / den` | `moe_proportion` |
| Ratio (numerator is not a subset) | `MOE_r = sqrt(MOE_num^2 + r^2 * MOE_den^2) / den` | `moe_ratio` |

Handbook check: the three-county example has component MOEs of 3,860, 2,642, and 1,957 for estimates of 135,173, 43,104, and 24,842. The handbook's aggregate is 203,119 with MOE ±5,070. `moe_sum([3860, 2642, 1957])` returns 5,070.4, which rounds to 5,070 (tested).

Handbook caveats to keep in the output:

- The approximation can understate the MOE when the components are correlated. The handbook's Subgroup 2 example gives a derived MOE of ±931 against a published MOE of ±973.
- Sums over many components, or over components that Census controls to independent totals, can differ more from published values. Compare a sample against the published table before trusting a derived MOE.
- A derived MOE from a sum of many small geographies is an approximation, not a published value. Flag it.

**Products are not implemented.** The handbook covers a product MOE, but the formula did not extract from the PDF text, so `census_moe.py` does not implement it. Add it only after checking the formula text directly.

## Reliability flags

- Flag each published estimate and each derived share or sum with its CV.
- The helper's default thresholds are 12 and 40 percent, labeled high, medium, and low. These are a common convention. **A Census-published reliability threshold was not verified in this build.** Set the thresholds in the contract and record the owner's approval.
- A CV of `unknown` means the estimate or MOE is missing, a sentinel, or zero. It is not a "high" result.
- Do not suppress results silently. Choose one of these in the contract: publish with a flag, suppress with a reason code, or quarantine for review.

## Sentinel values

Census returns negative sentinel values in place of a number. Source for the table: https://www.census.gov/data/developers/data-sets/acs-1year/notes-on-acs-estimate-and-annotation-values.html (fetched 2026-12-04). The same notes page is the 1-year reference. It does not say whether the codes apply to 5-year data. Check live 5-year responses before treating the table as final.

| Raw value | Annotation | Field | Meaning | Treatment |
|---|---|---|---|---|
| `-666666666` | `-` | estimate and MOE | Estimate could not be computed because there were too few sample observations. | Null estimate and null MOE. |
| `-999999999` | `N` | estimate and MOE | Cannot be displayed because there were too few sample cases in the geography. | Null estimate and null MOE. |
| `-888888888` | `(X)` | estimate and MOE | Not applicable or not available. | Null estimate and null MOE. |
| `-222222222` | `**` | MOE | MOE could not be computed because there were too few sample observations. | Keep the estimate, null the MOE, reliability `unknown`. |
| `-333333333` | `***` | MOE | MOE could not be computed because the median falls in the lowest or highest open-ended interval. | Keep the estimate, null the MOE, flag open-ended median. |
| `-555555555` | `*****` | MOE | Estimate is controlled to an independent population or housing estimate, so the MOE may be treated as zero. | Keep the estimate, MOE zero, flag controlled. |

Two more values appear in median fields: the text `Varies` with annotation `median-` (lowest open-ended interval) or `median+` (highest). Treat both as non-numeric and flag them.

`scripts/census_moe.py` implements `clean_value`, which applies this table. Its `SENTINELS` dictionary is the single source the validator checks the catalog against.

## Using the helper

```bash
python3 skills/census-demographics-enrichment/scripts/census_moe.py sum --moe 3860 2642 1957
python3 skills/census-demographics-enrichment/scripts/census_moe.py proportion --num 50 --num-moe 10 --den 100 --den-moe 5
python3 skills/census-demographics-enrichment/scripts/census_moe.py clean --estimate 41000 --moe -222222222
```

The helper is stdlib only and is for checking arithmetic and sentinel handling on samples. The pipeline should apply the same rules in SQL or PySpark and keep the MOE and flags as columns.

## Personal and sensitive variables

Area aggregates only. The skill never presents an area estimate as a fact about a specific person or household, and it does not provide a variable list that is designed to infer any protected characteristic of an individual. If a request asks for that, stop and route it to the owner.
