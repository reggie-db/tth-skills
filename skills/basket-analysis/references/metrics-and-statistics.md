# Metrics and statistics

Read this before reporting a rate, ranking pairs, or drawing a conclusion from a segment cut.

## Definitions

### The one denominator

N is the number of **valid-sale baskets in the cell**: every basket with at least one valid sale line (`is_valid_sale`) in the segment and date window. This includes fuel-only visits and baskets whose lines are all excluded from analysis. It is the same N in every script: `pair_counts.sql`, `basket_metrics.sql`, `basket_matrix.sql`, and `pair_lift.py`.

Why it matters: if a fuel-only visit is left out of N, every support and lift value is inflated, and penetration and pair support disagree on the same data. An earlier version counted 2,972 valid-sale baskets for penetration and 2,539 analysis baskets for pair support on the same run. The 433-basket gap equals the fuel-only visit count in that run, which is consistent with fuel-only visits being dropped from pair support.

Items are counted only from analysis lines (`is_analysis_line`), so a fuel-only basket adds to N and to no item count.

For items A and B:

| Metric | Definition | Notes |
|---|---|---|
| Baskets with item | count of baskets containing A | Each item counted once per basket |
| Penetration | baskets with A / N | Share of valid-sale baskets that include A |
| Attach rate given trigger T | baskets with T and A / baskets with T | Directional; the denominator is the trigger, not N |
| Items per basket | mean count of distinct analysis items per basket, over all N baskets | Baskets with no analysis items count as zero. Excludes fuel when fuel is handled in the matrix |
| Average basket value | mean of basket sum of `line_amount` over valid sales | Report net of discounts if the source is net |
| Support(A, B) | baskets with A and B / N | Probability of the pair, same N as penetration |
| Confidence(A to B) | baskets with A and B / baskets with A | P(B given A); not symmetric, so the denominator is the antecedent |
| Lift(A, B) | support(A, B) / (penetration(A) x penetration(B)) | 1 means independence; above 1 means together more often than chance |
| Leverage(A, B) | support(A, B) - penetration(A) x penetration(B) | Absolute excess over independence |
| Conviction(A to B) | (1 - penetration(B)) / (1 - confidence(A to B)) | Infinite when confidence is 1 |

Support, confidence, and lift are the standard association-rule measures. The Spark FP-Growth model returns the same confidence and lift for rules of the form A to B, and support for the rule's combined itemset. Leverage is the standard Piatetsky-Shapiro measure. Conviction is an extra check, most useful for rules with high confidence.

Lift and confidence answer different questions. Confidence can be high for a very common consequent even when there is no real association. Read lift with confidence and support, not instead of them.

## Reading the pair table

Sort by lift only after the threshold filters. Show, for each retained pair:

- baskets for A, B, and the pair, with N;
- support, both confidences, lift, leverage;
- a stability flag (pair count below the stability count);
- segment lifts and the Simpson flag;
- the exclusions that applied.

A pair with lift 1.8 on 22 baskets is a question, not a finding. A pair with lift 1.2 on 40,000 baskets can matter more.

## Thresholds

The contract sets floors. The defaults in the tooling are:

| Threshold | Floor | Default example | Why |
|---|---:|---:|---|
| Item baskets | 20 | 50 | Below this, item rates swing with a few baskets |
| Pair baskets | 20 | 30 | Below this, lift is unstable |
| Segment pair baskets | 10 | 10 | Needed before a segment lift is reported |
| Lift stability | 20 | 30 | Pairs under this count are marked unstable |
| Published cell size | 5 | 10 | Suppress counts below this in every output |

The floors are minimums, not targets. Raise them when the audience will act on the output, and report the number of cells suppressed.

## Lift instability at small counts

For a pair with count c and item counts a and b, the lift is a ratio of counts. One basket changes c by 1, and the ratio moves by about 1/c. At c = 10 that is roughly 10 percent; at c = 100 it is roughly 1 percent. Rare items compound the effect because a and b are also small. Report a range when the audience is decision-making, for example by a bootstrap over baskets within the cell. Do not present a lift without its count.

## Multiple comparisons

With M pairs tested, about 5 percent of pairs with no real association will pass a 0.05 test by chance. Use one of these, stated in the contract:

- **Benjamini-Hochberg** on a p-value from a binomial or hypergeometric test of the pair count against independence. Control the false discovery rate across the pairs in the same family (same cut and item level).
- **Bonferroni** when the decision is high-stakes and the list is short.
- **Exploratory only** when the output is a hypothesis list. Label it that way in every table and do not let it feed a decision without a controlled test.

Report M, the family definition, and the number of pairs that survive the correction.

## Simpson effects across segments

Simpson's paradox, in this context, is a reversal: the overall lift is on one side of 1 and the lift in a meaningful segment is on the other. It happens when segment mix differs (for example, a cohort with more fuel visits and more coffee-to-grill attach). The overall lift then reflects mix, not behavior.

Check every approved cut. Flag a pair when an eligible segment (at least the segment pair threshold) is on the other side of 1 from the overall lift. A flagged pair is not a headline finding until the reversal is explained or standardized. A common fix is to compare within strata (for example, within daypart and cohort) and report the weighted average of stratum lifts.

`scripts/pair_lift.py` reports segment lifts and the `simpson_flag` column. It flags sign reversal only, which is the minimum check. Mix-standardized comparisons belong in the warehouse analysis.

## Basket size effects

Large baskets create many pairs and can dominate counts. Compare results with and without baskets above a chosen item count, and report whether the top pairs change. Fuel visits with a fuel-only basket and no inside lines belong in the matrix, not in pair counts.

## Causality

Observational attach shows co-occurrence. It does not show that a bundle, placement, or promotion would cause the attach. Before a recommendation is acted on, design a test:

- matched-store or matched-period comparison with a pre-registered metric and sample size;
- a split test with random assignment where it is operationally possible;
- a holdout that keeps the normal menu for a fixed window.

Record the expected effect, the minimum detectable effect, and the stop rule before the test starts.

## Reporting checklist

- N, numerator, and denominator for every rate;
- thresholds, exclusions, and the item level used;
- correction method and family size for ranked pairs;
- Simpson flags and their resolution;
- suppressed cell count;
- whether any result is exploratory or confirmed by a test.

## References

- Agrawal, Imielinski, and Swami (1993), "Mining association rules between sets of items in large databases," cited on the Wikipedia article for association rule learning: <https://en.wikipedia.org/wiki/Association_rule_learning>.
- Support, confidence, lift, and conviction formulas, as stated on the same Wikipedia article.
- Leverage (support of the pair minus the product of item supports) is described in the ELKI documentation: <https://elki-project.github.io/releases/current/javadoc/elki/itemsetmining/associationrules/interest/Leverage.html>. It is attributed to Piatetsky-Shapiro (1991).
- Spark MLlib FP-Growth: <https://spark.apache.org/docs/latest/ml-frequent-pattern-mining.html>.
