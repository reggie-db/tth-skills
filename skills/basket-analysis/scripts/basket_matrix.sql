-- Fuel-only vs fuel-plus-inside matrix, attach rate, and basket value by segment value.
--
-- Input view (:source_table) minimum columns:
--   basket_id        visit key when the contract uses visit_window baskets (pump and inside tickets share it)
--   business_date    reporting business date
--   segment_value    cut value such as daypart, location_cohort, channel, or loyalty_status (aggregate)
--   line_type        fuel, beverage, food, merchandise, modifier, combo, or fee. Canonical POS names
--                    sale_item, combo_parent, and combo_component also count as inside. See
--                    references/basket-definition-and-contract.md for the full mapping.
--   is_valid_sale    true when the line is not a void or refund
--   line_amount      extended sale amount for the line
--
-- Denominator: visits = valid-sale baskets in the cell, the same N used by pair_counts.sql and
-- basket_metrics.sql.
--
-- Named parameter markers: :source_table (identifier), :start_date, :end_date, :min_cell_size.
-- A cell below the floor (at least 5 visits, or min_cell_size if larger) keeps its segment_value
-- and returns NULL counts, rates, and values with suppressed = true. Rows are never dropped.

WITH floor_cfg AS (
  SELECT GREATEST(:min_cell_size, 5) AS cell_floor
),
visits AS (
  SELECT
    basket_id,
    segment_value,
    MAX(CASE WHEN line_type = 'fuel' THEN 1 ELSE 0 END) AS has_fuel,
    MAX(CASE WHEN line_type IN (
          'beverage', 'food', 'merchandise', 'modifier', 'combo',
          'sale_item', 'combo_parent', 'combo_component'
        ) THEN 1 ELSE 0 END) AS has_inside,
    SUM(line_amount) AS visit_value
  FROM IDENTIFIER(:source_table)
  WHERE is_valid_sale
    AND business_date BETWEEN :start_date AND :end_date
  GROUP BY basket_id, segment_value
),
matrix AS (
  SELECT
    segment_value,
    COUNT(*) AS visits,
    SUM(CASE WHEN has_fuel = 1 AND has_inside = 0 THEN 1 ELSE 0 END) AS fuel_only,
    SUM(CASE WHEN has_fuel = 1 AND has_inside = 1 THEN 1 ELSE 0 END) AS fuel_plus_inside,
    SUM(CASE WHEN has_fuel = 0 AND has_inside = 1 THEN 1 ELSE 0 END) AS inside_only,
    SUM(CASE WHEN has_fuel = 0 AND has_inside = 0 THEN 1 ELSE 0 END) AS neither,
    AVG(CASE WHEN has_fuel = 1 AND has_inside = 1 THEN visit_value END) AS avg_value_fuel_plus_inside,
    AVG(CASE WHEN has_fuel = 1 AND has_inside = 0 THEN visit_value END) AS avg_value_fuel_only,
    AVG(CASE WHEN has_fuel = 0 AND has_inside = 1 THEN visit_value END) AS avg_value_inside_only
  FROM visits
  GROUP BY segment_value
)
SELECT
  m.segment_value,
  CASE WHEN m.visits >= f.cell_floor THEN m.visits END AS visits,
  CASE WHEN m.visits >= f.cell_floor THEN m.fuel_only END AS fuel_only,
  CASE WHEN m.visits >= f.cell_floor THEN m.fuel_plus_inside END AS fuel_plus_inside,
  CASE WHEN m.visits >= f.cell_floor THEN m.inside_only END AS inside_only,
  CASE WHEN m.visits >= f.cell_floor THEN m.neither END AS neither,
  CASE WHEN m.visits >= f.cell_floor
       THEN CAST(m.fuel_plus_inside AS DOUBLE) / NULLIF(m.fuel_only + m.fuel_plus_inside, 0) END AS fuel_attach_rate,
  CASE WHEN m.visits >= f.cell_floor THEN m.avg_value_fuel_only END AS avg_value_fuel_only,
  CASE WHEN m.visits >= f.cell_floor THEN m.avg_value_fuel_plus_inside END AS avg_value_fuel_plus_inside,
  CASE WHEN m.visits >= f.cell_floor THEN m.avg_value_inside_only END AS avg_value_inside_only,
  m.visits < f.cell_floor AS suppressed
FROM matrix AS m
CROSS JOIN floor_cfg AS f
ORDER BY m.segment_value;
