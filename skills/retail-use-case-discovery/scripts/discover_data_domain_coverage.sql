-- Read-only coverage check: which data domains have tables whose names suggest them.
-- Required binding: :catalog (a catalog visible to the caller).
-- The name patterns are starting points. Edit them per workspace and review every match,
-- because a name match is a hint, not evidence that the data is right.
WITH domain_patterns AS (
  SELECT * FROM VALUES
    ('pos_transactions', '(check|ticket|order|transaction|sale|tender)'),
    ('menu_items', '(menu|item|plu|recipe|modifier|product)'),
    ('labor', '(labor|shift|timecard|schedule|punch|employee)'),
    ('supply_and_inventory', '(inventory|receiv|delivery|invoice|purchase|vendor|supplier|edi)'),
    ('guest_feedback', '(review|survey|feedback|care|social|loyalty|member)'),
    ('fuel', '(fuel|tank|dispens|wetstock|atg|pump|gallon|grade)'),
    ('franchise', '(franchise|royalt|agreement|operator|partner)'),
    ('food_safety', '(temperature|cold|traceab|lot|food_safety|kde|checklist)'),
    ('compliance_privacy', '(consent|privacy|age_verif|tobacco|audit|rule)'),
    ('location', '(store|site|location|unit|territory)')
  AS p(data_domain, name_pattern)
),
tables AS (
  SELECT table_schema, table_name, comment
  FROM system.information_schema.tables
  WHERE table_catalog = :catalog
    AND table_schema <> 'information_schema'
)
SELECT
  p.data_domain,
  COUNT(t.table_name) AS matched_tables,
  SUM(CASE WHEN t.comment IS NULL OR trim(t.comment) = '' THEN 1 ELSE 0 END) AS matched_without_comment,
  slice(sort_array(collect_set(concat(t.table_schema, '.', t.table_name))), 1, 10) AS sample_tables
FROM domain_patterns AS p
LEFT JOIN tables AS t
  ON regexp_like(lower(t.table_name), p.name_pattern)
GROUP BY p.data_domain
ORDER BY matched_tables DESC, p.data_domain;
