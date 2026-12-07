# Discovery and Fallback

## Genie-first discovery

Use `databricks-data-discovery` for data location and semantic questions and `databricks-core` for profile resolution and bounded SQL. Reuse one Genie session label so follow-up questions retain context.

```bash
databricks experimental genie ask \
  -s metadata-<short-scope> \
  --output json \
  --profile <PROFILE> \
  "For <target domain or catalog.schema>, identify the governed relations and semantic sources that explain the business meaning. For each object, state purpose, row grain, join keys, time semantics, measures and units, required filters, same-period logic, synthetic/test status, source certification status, and unresolved ambiguity. Do not reproduce raw records or unique identifiers. Distinguish explicit source facts from inference."
```

Follow up in the same session for missing detail rather than restarting:

```bash
databricks experimental genie ask \
  -s metadata-<short-scope> \
  --output json \
  --profile <PROFILE> \
  "Now map those findings to the exact relations and fields in <resolved scope>. Flag naming drift, conflicting units, unexplained codes, and fields whose meaning cannot be confirmed."
```

For a large schema, ask Genie for relation-level context first, then use coherent batches of related relations. Do not run concurrent turns against the same session label.

Capture which semantic sources were used and whether each was certified. Treat a Genie answer as evidence to reconcile, not as authority to silently overwrite current comments.

## Current metadata inventory

After Genie resolves the likely scope, read the exact current state. Use literal names and backtick-quote special characters.

```sql
SELECT
  table_catalog,
  table_schema,
  table_name,
  table_type,
  table_owner,
  comment
FROM system.information_schema.tables
WHERE table_catalog = :catalog
  AND table_schema = :schema
ORDER BY table_name;
```

```sql
SELECT
  table_catalog,
  table_schema,
  table_name,
  column_name,
  ordinal_position,
  full_data_type,
  is_nullable,
  comment
FROM system.information_schema.columns
WHERE table_catalog = :catalog
  AND table_schema = :schema
ORDER BY table_name, ordinal_position;
```

Read table and column tags when permitted. Also inspect constraints, view definitions, Metric View definitions, and lineage when they can confirm grain, keys, filters, units, or ownership. Omit unavailable optional evidence rather than treating absence as meaning.

## Privacy-safe fallback

Use a fallback only when Genie is unavailable, reports no relevant data, or leaves material gaps.

Preferred fallback order:

1. existing comments, tags, constraints, and owners;
2. view and Metric View definitions;
3. table lineage and same-schema relationships;
4. `databricks experimental aitools tools discover-schema` for a known relation;
5. bounded aggregate queries for null rate, row count, numeric/date range, and confirmed low-cardinality categories;
6. a small ephemeral sample only when necessary and authorized.

Do not print or persist raw rows. Do not enumerate distinct values for identifiers, free text, personal data, secrets, or unclassified high-cardinality fields. Generalize any model-facing observation.

If an ephemeral sample is required, adapt the supplied metadata-generator pattern:

- collect only the minimum columns and rows needed;
- cap cell length;
- normalize dates, decimals, binary values, arrays, and structs;
- summarize business meaning, likely grain, patterns, quality issues, and sensitive-data risk without quoting records;
- clear the sample from memory immediately after summarization;
- retain only the summary, existing metadata, proposal, confidence, and rationale;
- batch wide tables so every returned field name can be checked against the actual schema.

The fallback must not write sample rows to tables, files, logs, notebook output, proposal objects, or local backups.

## Proposal construction

Construct proposals from a compact evidence bundle per relation:

- exact fully qualified name and object type;
- owner and current relation comment;
- columns, types, nullability, current comments, and relevant tags;
- certified or curated semantic findings;
- likely row grain and supported joins;
- measure formulas, denominators, units, filters, and time semantics when explicit;
- related relations in the same bounded domain;
- generalized profile summary and sensitivity risk;
- conflicts and missing evidence.

Ask for concise factual text. A relation description should normally cover purpose, grain, important keys or filters, and material caveats. A field description should explain business meaning and units or calculation only when supported. Avoid data dictionaries that merely restate the name and type.

For each proposal require:

- exact object and field name;
- existing description;
- proposed description;
- action: `keep`, `add`, `evolve`, or `review`;
- confidence from `0` to `1`;
- short rationale naming the evidence and ambiguity;
- source status: certified, curated/uncertified, metadata, profile, or inference.

Reject model output for names that do not exist in the current inventory. Lower confidence when sources conflict, and place the conflict in the review section rather than blending incompatible definitions.
