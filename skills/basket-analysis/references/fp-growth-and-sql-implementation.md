# FP-Growth and SQL implementation

Read this before choosing a computation path or changing the SQL.

## Choose the path

| Situation | Path | Why |
|---|---|---|
| Review, sample, or contract check, up to a few million lines | `scripts/pair_lift.py` | Stdlib only, auditable, reproduces the SQL on the same data |
| Warehouse users, one segment at a time, moderate item count | `scripts/pair_counts.sql` and companion SQL | Runs on a SQL warehouse; no Spark job |
| Full history, many items, many segments, or many itemsets | Spark MLlib FP-Growth | Distributed frequent-itemset mining with rule output |

Run the local calculator on a sample first, then the SQL on the same sample, then the production path. The three should agree on counts and lift for the same filters. Investigate any difference before scaling.

## Spark MLlib FP-Growth

The Spark ML documentation describes `FPGrowth` in `pyspark.ml.fpm`. It fits a model that exposes frequent itemsets and association rules. The verified parameters are:

- `itemsCol`: the array column of items per basket;
- `minSupport`: minimum fraction of baskets that must contain an itemset;
- `minConfidence`: minimum confidence for generated rules (does not change which itemsets are frequent);
- `numPartitions`: optional partition count; the default is the input's partition count.

The model outputs:

- `freqItemsets`: `items` (array) and `freq` (count);
- `associationRules`: `antecedent` (array), `consequent` (array with one element), `confidence`, `lift`, and `support`;
- `transform`: predicted consequents for each basket.

Spark's documentation describes an itemset as an unordered collection of unique items, represented as an array because Spark has no set type. Deduplicate items within each basket before fitting.

Example shape for a basket-level DataFrame built from approved line data. Verify column names and runtime support on the target workspace before use:

```python
from pyspark.ml.fpm import FPGrowth
from pyspark.sql import functions as F

lines = spark.table("<catalog>.<schema>.basket_lines")  # approved view with the minimum input columns

baskets = (
    lines.where(
        "is_analysis_line AND business_date BETWEEN DATE'2026-01-01' AND DATE'2026-03-31' "
        "AND segment_value = 'all'"
    )
    .groupBy("basket_id")
    .agg(F.array_distinct(F.collect_list("item_id")).alias("items"))
)

model = FPGrowth(itemsCol="items", minSupport=0.01, minConfidence=0.2).fit(baskets)

pairs = (
    model.associationRules
    .where(F.size("antecedent") == 1)
    .where(F.size("consequent") == 1)
    .where(F.col("lift") > 1.0)
)
```

Notes for the contract:

- Set `minSupport` so that the smallest reported itemset still meets the pair-basket floor. For example, with 2 million baskets, a support of 0.00001 means 20 baskets, so set it no lower than the floor allows, and check the count, not only the fraction.
- Filter rules by lift, count, and stability after the fit. `associationRules` does not return baskets per rule, so join back to `freqItemsets` or recompute counts with `pair_counts.sql` for any rule you report.
- Fit per segment value by filtering the input, or with a grouped job, so each segment has its own threshold check and Simpson comparison. Spark ML does not fit grouped models in one call.
- Very low support on a large menu can produce a huge number of itemsets. Start with a menu-family or category item level, then drill down.
- Items with very high frequency (bags, fees, default sides) dominate rules. Exclude them in the contract, not after the fit.
- Lift from FP-Growth uses the same definition as `pair_lift.py`. Use the sample to confirm the match before trusting the output at scale.
- The FP-Growth input has one row per basket, but N is the count of valid-sale baskets. Fuel-only and no-item baskets must be in the input (as empty item arrays, or with N passed in) or lift is inflated. See [metrics and statistics](metrics-and-statistics.md#the-one-denominator).

## SQL pair-count path

The companion files use Databricks named parameter markers. Databricks documents that markers supply values by default and can parameterize object names through the `IDENTIFIER` clause. Named markers work in Databricks Runtime 12.1 and later, and are usable in more places from Runtime 18.0 (verified against the parameter marker documentation at <https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-parameter-marker>).

| File | Output |
|---|---|
| `scripts/pair_counts.sql` | Pair counts with support, both confidences, lift, and leverage for one segment value |
| `scripts/basket_matrix.sql` | Fuel-only, fuel-plus-inside, inside-only, and neither counts, attach rate, and average value by segment |
| `scripts/basket_metrics.sql` | Item penetration, average basket value, items per basket, and attach rate for one trigger item |

Run each file once per segment value. Pass parameters through the Statement Execution API or the Spark `args` dictionary, for example:

```python
spark.sql(open("skills/basket-analysis/scripts/pair_counts.sql").read(), args={
    "source_table": "<catalog>.<schema>.basket_lines",
    "start_date": "2026-01-01",
    "end_date": "2026-03-31",
    "segment_value": "all",
    "min_item_baskets": 50,
    "min_pair_baskets": 30,
})
```

Do not format values into the SQL text with f-strings or string concatenation. Pass them as markers.

Design notes:

- The self-join on `frequent_lines` grows with the square of basket size. Keep the item level coarse enough that the frequent-item set is small, and filter infrequent items first, as the SQL does.
- Count distinct item per basket with `SELECT DISTINCT basket_id, item_id` before the self-join.
- The threshold on items applies inside the segment run. The Python calculator applies its item threshold to the whole input and computes segment lifts only for the Simpson check. Expect small differences in the set of retained pairs when a segment threshold drops an item. Note this in the statistics output.
- For the matrix, `visits` is a grouped view by basket and segment. A visit with split tickets must share `basket_id` (the visit key) to be counted once.
- The SQL does not apply the multiple-testing correction. Apply it to the returned p-values or counts in the review step.
- Cluster or partition the basket-line table by business date and location for performance, according to the platform's current guidance.

## Validation before publishing

1. Run `validate_analysis_contract.py` in approved mode, with no placeholders.
2. Compare one segment's SQL output with `pair_lift.py` on the same extract. Counts must match exactly.
3. Compare `basket_matrix.sql` totals with the number of visits in the basket line table.
4. Check the suppressed-cell count against the published minimum.
5. Record the query, runtime, and parameter values with the output as the analysis version.
