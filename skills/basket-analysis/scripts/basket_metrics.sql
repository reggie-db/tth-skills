-- Item penetration, attach rate for one trigger item, items per basket, and average basket value.
--
-- Input view (:source_table) minimum columns: basket_id, business_date, segment_value, item_id,
-- line_type, is_valid_sale, is_analysis_line, line_amount (see pair_counts.sql and basket_matrix.sql).
--
-- Denominator: N = valid-sale baskets in the cell, the same N that pair_counts.sql uses for
-- support and lift. Penetration = baskets with the item / N. Attach = baskets with the trigger
-- and the item / baskets with the trigger.
--
-- Named parameter markers: :source_table (identifier), :start_date, :end_date, :trigger_item_id,
-- :min_cell_size. Pass :trigger_item_id as NULL-free text; use the contract item_level value.
--
-- Suppression: a cell below the floor (at least 5 baskets, or the contract's min_cell_size if
-- larger) keeps its key and returns NULL metrics with suppressed = true. Rows are never dropped.
-- The trigger item has no attach rate with itself, so its attach_suppressed flag is true.

WITH floor_cfg AS (
  SELECT GREATEST(:min_cell_size, 5) AS cell_floor
),
sales AS (
  SELECT basket_id, segment_value, SUM(line_amount) AS basket_value
  FROM IDENTIFIER(:source_table)
  WHERE is_valid_sale
    AND business_date BETWEEN :start_date AND :end_date
  GROUP BY basket_id, segment_value
),
analysis AS (
  SELECT basket_id, segment_value, item_id
  FROM IDENTIFIER(:source_table)
  WHERE is_valid_sale
    AND is_analysis_line
    AND business_date BETWEEN :start_date AND :end_date
  GROUP BY basket_id, segment_value, item_id
),
basket_items AS (
  SELECT basket_id, segment_value, COUNT(*) AS items_in_basket
  FROM analysis
  GROUP BY basket_id, segment_value
),
basket_totals AS (
  SELECT
    s.segment_value,
    COUNT(*) AS baskets_total,
    AVG(s.basket_value) AS avg_basket_value,
    -- Baskets with no analysis items count as zero items, so the average is over every basket.
    AVG(COALESCE(i.items_in_basket, 0)) AS avg_analysis_items_per_basket
  FROM sales AS s
  LEFT JOIN basket_items AS i
    ON s.basket_id = i.basket_id AND s.segment_value = i.segment_value
  GROUP BY s.segment_value
),
item_penetration AS (
  SELECT segment_value, item_id, COUNT(*) AS baskets_with_item
  FROM analysis
  GROUP BY segment_value, item_id
),
trigger_baskets AS (
  SELECT basket_id, segment_value
  FROM analysis
  WHERE item_id = :trigger_item_id
),
trigger_counts AS (
  SELECT segment_value, COUNT(*) AS trigger_baskets
  FROM trigger_baskets
  GROUP BY segment_value
),
attach AS (
  SELECT
    a.segment_value,
    a.item_id,
    COUNT(*) AS baskets_with_trigger_and_item
  FROM analysis AS a
  JOIN trigger_baskets AS t
    ON a.basket_id = t.basket_id
   AND a.segment_value = t.segment_value
  WHERE a.item_id <> :trigger_item_id
  GROUP BY a.segment_value, a.item_id
)
SELECT
  b.segment_value,
  p.item_id,
  CASE WHEN p.baskets_with_item >= f.cell_floor THEN p.baskets_with_item END AS baskets_with_item,
  CASE WHEN p.baskets_with_item >= f.cell_floor AND b.baskets_total >= f.cell_floor
       THEN CAST(p.baskets_with_item AS DOUBLE) / b.baskets_total END AS penetration,
  CASE WHEN b.baskets_total >= f.cell_floor THEN b.avg_basket_value END AS avg_basket_value,
  CASE WHEN b.baskets_total >= f.cell_floor THEN b.avg_analysis_items_per_basket END AS avg_analysis_items_per_basket,
  CASE WHEN ap.baskets_with_trigger_and_item >= f.cell_floor AND tc.trigger_baskets >= f.cell_floor
       THEN ap.baskets_with_trigger_and_item END AS baskets_with_trigger_and_item,
  CASE WHEN ap.baskets_with_trigger_and_item >= f.cell_floor AND tc.trigger_baskets >= f.cell_floor
       THEN CAST(ap.baskets_with_trigger_and_item AS DOUBLE) / tc.trigger_baskets END AS attach_rate_given_trigger,
  (p.baskets_with_item < f.cell_floor OR b.baskets_total < f.cell_floor) AS suppressed,
  (COALESCE(ap.baskets_with_trigger_and_item, 0) < f.cell_floor OR COALESCE(tc.trigger_baskets, 0) < f.cell_floor) AS attach_suppressed
FROM item_penetration AS p
JOIN basket_totals AS b ON p.segment_value = b.segment_value
CROSS JOIN floor_cfg AS f
LEFT JOIN attach AS ap ON p.segment_value = ap.segment_value AND p.item_id = ap.item_id
LEFT JOIN trigger_counts AS tc ON p.segment_value = tc.segment_value
ORDER BY p.segment_value, suppressed, penetration DESC NULLS LAST, p.item_id;
