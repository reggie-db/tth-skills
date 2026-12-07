# Discovery and reverse engineering

Use this when a POS or back-office database already exists in Unity Catalog, has little documentation, and needs to be mapped to the canonical model. The output is a set of proposals for a human to review. Nothing here is applied automatically.

## Scope and access

- Run only with an explicit Databricks profile (`--profile <name>`) and a SQL warehouse the user names. Do not use a default profile.
- Profile only tables the user is authorized to read. Profiling reads raw values in the warehouse, even though the outputs contain only counts and hashes. Restrict the people and storage that see the results.
- Do not sample personal or payment columns into an AI prompt. Use hashes, counts, and null fractions.
- Restricted columns (card, PAN, CVV, track, token, bank or account, employee, cashier, customer, loyalty) are excluded from queries 3 to 5 altogether. Name them from query 1 metadata only. Do not run any format, length, or distinct-value check on them, even when the output hides values.

## Step 1: inventory

Run query 1 in [scripts/profile_source_columns.sql](../scripts/profile_source_columns.sql) to list columns, types, nullability, and position for the schema. Record which tables look like headers, lines, tenders, and events. Column names are hints; the profile confirms them.

## Step 2: declared keys

Run query 2. If Unity Catalog reports primary or foreign keys, those are strong evidence and should be confirmed. The `information_schema.table_constraints` view lists primary and foreign key constraints for the catalog, and only shows tables the caller can access. Empty output means the source declares no keys, which is common.

## Step 3: column statistics

Run query 3 per column for row counts, distinct counts, and null fractions. Use these to answer:

- Is the column unique within the table? A distinct count close to the row count suggests a key. Check the grain too: a check number can repeat across business dates, so uniqueness alone is not enough.
- Is it mostly null? A column that is 95% null is rarely a required canonical field.
- Is it constant? A column with one distinct value is a candidate for a `constant` source identifier, not a field.

## Step 4: value overlap

Run query 4 to export distinct value hashes for candidate key columns, capped at 5000. Run query 5 for specific child-to-parent pairs.

A high containment ratio (for example 0.95 or above) between a child column and a parent column is a candidate foreign key. It is not proof. Two unrelated code sets can overlap. Confirm the relationship with the source owner or the data dictionary, and record it as a candidate until they do.

Hashes are computed on `CAST(value AS STRING)`. Columns with different types can produce different hashes for the same number, so cast both sides the same way before comparing.

## Step 5: propose mappings

Save the per-column statistics and value hashes as a profile JSON (shape documented at the top of [scripts/propose_mappings.py](../scripts/propose_mappings.py)). Then run:

```bash
python3 skills/pos-transaction-canonical-model/scripts/propose_mappings.py \
  path/to/profile.json --output path/to/proposals.json
```

The script scores each canonical field against each source column using exact or synonym names and shared name tokens. Generic tokens such as `at`, `utc`, `id`, or `code` never count as a match. It rejects any column whose type category does not match the canonical field (string, numeric, date, timestamp, boolean), and lists it under `rejected_candidates` with the reason. It skips restricted-name columns entirely and lists them under `restricted_columns`. It keeps up to three candidates per field and flags ties as `ambiguous`. Partial token matches, code fields, and ties carry `review_flags` and low confidence. Medium confidence is only for an exact or synonym match with no tie and no code map. Every proposal has `evidence: inferred` and `review_status: proposed`. Transcribe accepted proposals into the mapping contract, set `evidence` to what actually supports them (for example `sample` or `documentation`), and have a named reviewer set `reviewed_by`.

## AI-assisted suggestions

An AI model can help read column comments, sample documentation, or a data dictionary and propose mappings. Treat that output the same way as the script output, with these rules:

- Record it as `evidence: ai_suggested` with the model's rationale in `notes`.
- Never write it into an approved contract without a named human reviewer in `reviewed_by`. The validator rejects an approved row without one.
- Do not give the model raw values from restricted or payment columns. Give it names, types, comments, and hashed statistics.
- Do not let it choose a transform, a code map, a sequence key, or a business-date cutover. Those need source documentation and a human decision.
- Keep the suggestion file with the contract revision that reviewed it, so the decision can be audited.

## Code maps

Discovery often finds code columns (tender type, order type, void reason). Build each code map from the source's documentation or from the owner's confirmation. A code seen in the data but missing from the documentation goes to the `unmapped` bucket, which is counted in the audit, and to an open question for the source owner. Do not invent a mapping for it, and never leave it NULL. See [mapping contract](mapping-contract.md#code-maps-and-the-unmapped-bucket).

## Output of discovery

- an inventory of tables and columns in scope;
- declared and candidate keys, each with its evidence;
- proposals for each canonical field, with alternatives and ambiguity flags;
- open questions for the source owner (grain, sequence, cutover, code sets, tender and discount semantics);
- a list of columns deliberately left unmapped, with a reason.
