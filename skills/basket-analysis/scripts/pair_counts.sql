-- Pair co-occurrence, support, confidence, lift, and leverage on a governed basket-line view.
--
-- Input view (:source_table) minimum columns:
--   basket_id          basket key from the contract (transaction, or visit key for visit_window)
--   business_date      reporting business date
--   item_id            item key at the contract item_level
--   is_valid_sale      false for voids and refunds
--   is_analysis_line   true only for lines that count as items (fuel, fees, combo headers excluded)
--   segment_value      one value per run for the chosen cut; use 'all' for the overall run
--
-- Denominator, defined once and shared with basket_metrics.sql and basket_matrix.sql:
--   N = baskets with at least one valid sale in the cell, including fuel-only baskets and
--   baskets with no analysis items. Support, leverage, and lift use N.
--   Confidence uses the count of baskets with the antecedent item.
--
-- Floors are enforced here as well as in the validator. Item and pair counts below 20 are
-- never reported. A suppressed pair returns no names and no metrics. One summary row per run
-- (suppressed = true) gives the number of co-occurring pairs that were suppressed.
--
-- Named parameter markers: :source_table (identifier), :start_date, :end_date, :segment_value,
-- :min_item_baskets, :min_pair_baskets. Pass them as values; never concatenate literals.
-- Run once per segment value. Apply a multiple-testing correction before ranking many pairs.

WITH universe AS (
  SELECT DISTINCT basket_id
  FROM IDENTIFIER(:source_table)
  WHERE is_valid_sale
    AND business_date BETWEEN :start_date AND :end_date
    AND segment_value = :segment_value
),
lines AS (
  SELECT DISTINCT basket_id, item_id
  FROM IDENTIFIER(:source_table)
  WHERE is_valid_sale
    AND is_analysis_line
    AND business_date BETWEEN :start_date AND :end_date
    AND segment_value = :segment_value
),
totals AS (
  SELECT COUNT(*) AS baskets_total
  FROM universe
),
item_totals AS (
  SELECT item_id, COUNT(*) AS baskets_item
  FROM lines
  GROUP BY item_id
  HAVING COUNT(*) >= GREATEST(:min_item_baskets, 20)
),
frequent_lines AS (
  SELECT l.basket_id, l.item_id
  FROM lines AS l
  JOIN item_totals AS i ON l.item_id = i.item_id
),
pairs AS (
  SELECT a.item_id AS item_a, b.item_id AS item_b, COUNT(*) AS baskets_ab
  FROM frequent_lines AS a
  JOIN frequent_lines AS b
    ON a.basket_id = b.basket_id
   AND a.item_id < b.item_id
  GROUP BY a.item_id, b.item_id
),
scored AS (
  SELECT
    p.item_a,
    p.item_b,
    ia.baskets_item AS baskets_a,
    ib.baskets_item AS baskets_b,
    p.baskets_ab,
    t.baskets_total,
    p.baskets_ab >= GREATEST(:min_pair_baskets, 20) AS meets_floor
  FROM pairs AS p
  JOIN item_totals AS ia ON p.item_a = ia.item_id
  JOIN item_totals AS ib ON p.item_b = ib.item_id
  CROSS JOIN totals AS t
)
SELECT
  item_a,
  item_b,
  baskets_a,
  baskets_b,
  baskets_ab,
  baskets_total,
  CAST(baskets_ab AS DOUBLE) / baskets_total AS support_ab,
  CAST(baskets_ab AS DOUBLE) / baskets_a AS confidence_a_to_b,
  CAST(baskets_ab AS DOUBLE) / baskets_b AS confidence_b_to_a,
  (CAST(baskets_ab AS DOUBLE) * baskets_total) / (CAST(baskets_a AS DOUBLE) * CAST(baskets_b AS DOUBLE)) AS lift,
  CAST(baskets_ab AS DOUBLE) / baskets_total
    - (CAST(baskets_a AS DOUBLE) / baskets_total) * (CAST(baskets_b AS DOUBLE) / baskets_total) AS leverage,
  FALSE AS suppressed,
  CAST(NULL AS BIGINT) AS pairs_suppressed
FROM scored
WHERE meets_floor

UNION ALL

SELECT
  CAST(NULL AS STRING) AS item_a,
  CAST(NULL AS STRING) AS item_b,
  CAST(NULL AS BIGINT) AS baskets_a,
  CAST(NULL AS BIGINT) AS baskets_b,
  CAST(NULL AS BIGINT) AS baskets_ab,
  t.baskets_total,
  CAST(NULL AS DOUBLE) AS support_ab,
  CAST(NULL AS DOUBLE) AS confidence_a_to_b,
  CAST(NULL AS DOUBLE) AS confidence_b_to_a,
  CAST(NULL AS DOUBLE) AS lift,
  CAST(NULL AS DOUBLE) AS leverage,
  TRUE AS suppressed,
  s.suppressed_pairs AS pairs_suppressed
FROM (SELECT COUNT(*) AS suppressed_pairs FROM scored WHERE NOT meets_floor) AS s
CROSS JOIN totals AS t
WHERE s.suppressed_pairs > 0

ORDER BY suppressed, lift DESC, baskets_ab DESC, item_a, item_b;
