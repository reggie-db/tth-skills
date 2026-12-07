-- Profile an existing Unity Catalog source for reverse engineering.
--
-- Substitute the {{placeholders}} before running. Run only in a workspace and
-- profile you are authorized to read, with an explicit --profile and SQL warehouse.
-- Outputs contain counts, null fractions, and SHA-256 value hashes. They never
-- return raw values. The engine still reads raw values, so restrict who can run
-- these queries and where their results are stored.
--
-- Export the result of query 3 once per column into the profile JSON used by
-- scripts/propose_mappings.py. Keep the hash lists capped, for example at 5000.
--
-- Do not run queries 3, 4, or 5 on restricted columns (card, PAN, CVV, track, token,
-- bank or account, employee, cashier, customer, loyalty). Take their names from query 1
-- and leave them out of the {{column}} substitutions.


-- 1. Column inventory for one schema.
SELECT table_name, column_name, data_type, is_nullable, ordinal_position
FROM {{catalog}}.information_schema.columns
WHERE table_schema = '{{schema}}'
ORDER BY table_name, ordinal_position;


-- 2. Keys that already exist. Empty output means no declared keys.
SELECT constraint_type, constraint_name, table_name
FROM {{catalog}}.information_schema.table_constraints
WHERE table_schema = '{{schema}}'
  AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY');


-- 3. Per-column statistics for one table and column.
SELECT
  COUNT(*)                                                    AS row_count,
  COUNT(DISTINCT {{column}})                                  AS distinct_count,
  AVG(CASE WHEN {{column}} IS NULL THEN 1.0 ELSE 0.0 END)     AS null_fraction
FROM {{catalog}}.{{schema}}.{{table}};


-- 4. Distinct value hashes for one column, used for key and overlap inference.
--    LIMIT returns an arbitrary subset, so containment is an estimate on large tables.
SELECT DISTINCT sha2(CAST({{column}} AS STRING), 256) AS value_hash
FROM {{catalog}}.{{schema}}.{{table}}
WHERE {{column}} IS NOT NULL
LIMIT 5000;


-- 5. Containment of one child column in one parent column, from hashes only.
--    shared / child_distinct near 1.0 suggests a candidate foreign key.
WITH child AS (
  SELECT DISTINCT sha2(CAST({{child_column}} AS STRING), 256) AS h
  FROM {{catalog}}.{{schema}}.{{child_table}}
  WHERE {{child_column}} IS NOT NULL
),
parent AS (
  SELECT DISTINCT sha2(CAST({{parent_column}} AS STRING), 256) AS h
  FROM {{catalog}}.{{schema}}.{{parent_table}}
  WHERE {{parent_column}} IS NOT NULL
)
SELECT
  (SELECT COUNT(*) FROM child)                 AS child_distinct,
  (SELECT COUNT(*) FROM parent)                AS parent_distinct,
  (SELECT COUNT(*) FROM child JOIN parent USING (h)) AS shared;
