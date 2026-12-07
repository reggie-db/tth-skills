-- Read-only Unity Catalog inventory for one catalog.
-- Required binding: :catalog (a catalog visible to the caller).
-- Returns metadata counts and comments only. No table rows are read.
SELECT
  t.table_schema,
  t.table_name,
  t.table_type,
  t.comment AS table_comment,
  COUNT(c.column_name) AS column_count,
  SUM(CASE WHEN c.comment IS NOT NULL AND trim(c.comment) <> '' THEN 1 ELSE 0 END) AS commented_column_count
FROM system.information_schema.tables AS t
LEFT JOIN system.information_schema.columns AS c
  ON c.table_catalog = t.table_catalog
 AND c.table_schema = t.table_schema
 AND c.table_name = t.table_name
WHERE t.table_catalog = :catalog
  AND t.table_schema <> 'information_schema'
GROUP BY t.table_schema, t.table_name, t.table_type, t.comment
ORDER BY t.table_schema, t.table_name;
