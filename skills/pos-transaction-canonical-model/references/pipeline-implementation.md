# Pipeline implementation

Build one Lakeflow Declarative Pipeline that reads each approved source, applies its mapping contract, and writes the canonical tables. Package it as a Declarative Automation Bundle. Do not hand-write per-source SQL scattered across files. The contract is the single source of truth for projections.

## Layers

1. **Source landing (outside this skill's pipeline, or as bronze):** each source's rows land immutably. For a silver source, that is the upstream `silver_*` table from its own contract. For a direct table, use a streaming read of the source or a snapshot. Keep the original value and a reference to the source file or table version.
2. **Source staging views (one per source):** a projection generated from `sources[].mappings`. Each target column gets the named transform and nothing else. Rows that fail required mappings go to quarantine, not into the view.
3. **Canonical tables:** one streaming table per entity, named `<table_prefix><entity>`. Populated by AUTO CDC flows for `check` and child current-state tables, and by append flows for `pos_event`.
4. **Quarantine and audit:** one table per source for rows that fail a required expectation, with the reason. Plus a run audit table with counts per source and entity.

## Generated projection (illustrative)

The pattern below shows the shape. It is not a complete, tested pipeline. Confirm the Python import path and decorator names against the runtime you deploy to. The Databricks expectations page verifies the `@dp.expect*` decorators and the `create_auto_cdc_flow` name. It does not show a full module layout.

```python
from pyspark import pipelines as dp  # confirm the import path for your runtime
from pyspark.sql import functions as F

@dp.view
def check_vendor_a_v1():
    src = spark.read.table("catalog.schema.vendor_a_raw")
    return src.select(
        F.lit("vendor_a_v1").alias("source_system"),                 # constant transform
        F.col("site_code").alias("location_id"),                     # crosswalk transform in practice
        F.to_date("business_day").alias("business_date"),            # to_date
        F.trim(F.col("ticket_no")).alias("source_check_id"),         # trim
        F.col("updated_at_raw").alias("event_ts_raw"),               # keep the source value
        F.to_utc_timestamp(F.to_timestamp("updated_at_raw"), "America/Chicago").alias("event_ts_utc"),  # to_timestamp with contract timezone
        F.col("rev").cast("bigint").alias("source_revision"),
        F.col("total").cast("decimal(18,4)").alias("total_amount"),  # to_decimal, scale 4
    )

dp.create_streaming_table("pos_canonical_check")

dp.create_auto_cdc_flow(
    target="pos_canonical_check",
    source="check_vendor_a_v1",
    keys=["source_system", "location_id", "business_date", "source_check_id"],  # replace with check_id derivation in practice
    sequence_by=F.struct("source_revision", "event_ts_utc"),
    stored_as_scd_type=1,
)
```

In the actual pipeline, derive `check_id` as a deterministic hash of the natural key and use it as the AUTO CDC key. The example uses the natural key directly so the shape is visible.

## Expectations and quarantine

Quarantine before dropping. Use the approach the docs describe:

- `expect` (warn) for soft quality signals such as an unexpected code value;
- `expect_or_drop` only after the same rows are written to quarantine, so nothing disappears silently;
- `expect_or_fail` for conditions that make the whole batch unsafe, such as an unregistered contract version or ambiguous routing.

Expectations are SQL conditions over the record. They cannot call Python functions, call external services, or reference other tables. Keep derived checks (for example a totals reconciliation across tender and check) in a separate audit view that reads the tables.

Generate expectations from the contract's required mappings (each `sources[].mappings` row with a required canonical field) and from each `map_code` row's `unmapped_value`. Do not write them by hand per source. Unknown source codes route to the `unmapped_value` bucket and are counted per source, field, and code in the audit table. They are not dropped and not NULL.

## Reconciliation

For each run, compare:

- source rows read per source;
- staging rows and quarantine rows, so their sum equals the source rows read;
- current check rows and the distinct natural keys in the source window;
- `pos_event` rows appended and the distinct `source_event_id` count;
- tender sums against check totals, within the tolerance in the contract;
- rows in each `unmapped_value` bucket, by source and source code. A nonzero count is reported, not hidden.

Any mismatch stops promotion to the next run until it is explained.

## Clustering and performance

Set the liquid clustering keys from `pipeline.liquid_cluster_keys` in the contract (for example location and business date for `check`). Confirm the current clustering syntax and recommendations in the Databricks documentation for your runtime before relying on it. This reference does not verify that page.

## Bundle and deployment

- Package the pipeline with the bundle tooling the repository uses. Use the bundle to declare the pipeline, schedule, and grants.
- Resolve one explicit Databricks profile and pass `--profile <name>` to every CLI call.
- Validate the bundle, then run a bounded sample against one site before enabling the schedule.
- Enable the trigger only after the late and edited check tests in [late-and-edited-checks.md](late-and-edited-checks.md) pass.
- Apply Unity Catalog constraints after the tables exist (see the visualization reference). They are informational, so they do not change pipeline behavior.

## Stop conditions

Stop the run and alert when any of these holds:

- an unregistered `source_version` or `contract_version` appears;
- routing is ambiguous across sources;
- a required mapping is missing from an approved contract;
- a sequence value is null for an AUTO CDC flow;
- unmapped source codes are present in a run and the owner has not yet extended the code map;
- reconciliation fails for a source.
