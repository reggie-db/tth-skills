# Lakeflow pipeline implementation

Use Python and the modern `pyspark.pipelines` API. The examples below show structure only; generate concrete schemas, paths, column names, and expectations from approved mapping contracts.

## Suggested bundle shape

```text
conexxus-ingestion/
|-- databricks.yml
|-- resources/
|   `-- conexxus_ingestion.pipeline.yml
|-- contracts/
|   `-- <message>.<standard-version>.<mapping-version>.json
|-- src/
|   |-- registry.py
|   |-- schemas.py
|   |-- bronze.py
|   |-- quarantine.py
|   |-- silver.py
|   `-- transforms.py
`-- tests/
    |-- test_contracts.py
    |-- test_routing.py
    |-- test_mapping.py
    `-- test_replay.py
```

Keep licensed XSDs and real XML outside the source repository. Bundle configuration should point to an approved restricted Volume path or synchronize schemas through the organization's existing secure process.

## Registry

Load all mapping contracts at pipeline definition time and fail before processing if:

- contract identities collide;
- target tables or columns collide unexpectedly;
- an XSD or mapping fingerprint is unregistered;
- a primary key references an unmapped field;
- a transform identifier has no reviewed implementation;
- more than one contract can claim the same routing discriminator.

Generate dataset and flow names from stable contract identifiers. Do not derive Python function names from arbitrary XML content.

## Auto Loader bronze

For a single source/contract, the core reader is:

```python
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.table(name="bronze_message_v1", comment="XSD-validated source-faithful XML records")
def bronze_message_v1():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "xml")
        .option("cloudFiles.schemaEvolutionMode", "rescue")
        .option("rowTag", CONTRACT.row_tag)
        .option("rowValidationXSDPath", CONTRACT.xsd_entrypoint_uri)
        .option("mode", "PERMISSIVE")
        .option("columnNameOfCorruptRecord", CONTRACT.corrupt_record_column)
        .option("rescuedDataColumn", CONTRACT.rescued_data_column)
        .option("attributePrefix", CONTRACT.attribute_prefix)
        .option("valueTag", CONTRACT.value_tag)
        .option("ignoreNamespace", str(CONTRACT.ignore_namespace).lower())
        .option("readerCaseSensitive", str(CONTRACT.reader_case_sensitive).lower())
        .schema(CONTRACT.spark_schema)
        .load(CONTRACT.source_path)
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_source_modified_at", F.col("_metadata.file_modification_time"))
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_contract_id", F.lit(CONTRACT.contract_id))
        .withColumn("_mapping_version", F.lit(CONTRACT.mapping_version))
        .withColumn("_xsd_bundle_sha256", F.lit(CONTRACT.xsd_bundle_sha256))
        .withColumn(
            "_parse_status",
            F.when(F.col(CONTRACT.corrupt_record_column).isNotNull(), F.lit("corrupt_or_xsd_invalid"))
            .when(F.col(CONTRACT.rescued_data_column).isNotNull(), F.lit("rescued"))
            .otherwise(F.lit("parsed")),
        )
    )
```

Include both configured error columns in the explicit schema. Do not set `cloudFiles.schemaLocation`, `checkpointLocation`, call `.writeStream`, or call `.start()` inside a Lakeflow dataset function.

For many contracts, prefer one generated bronze dataset per parser/XSD combination. A single reader cannot apply different `rowTag`, XSD, and schema options per file. Route files into stable contract-specific landing prefixes before parsing, or create separate filtered flows from deterministic prefixes. Do not read the same path concurrently with overlapping contracts.

## Quarantine

Keep parsing quarantine append-only and source-faithful:

```python
@dp.table(name="quarantine_message_v1")
def quarantine_message_v1():
    return (
        spark.readStream.table("bronze_message_v1")
        .filter("_parse_status <> 'parsed'")
        .select(
            "_source_file",
            "_source_modified_at",
            "_ingested_at",
            "_contract_id",
            "_mapping_version",
            "_xsd_bundle_sha256",
            "_parse_status",
            F.col(CONTRACT.corrupt_record_column).alias("_corrupt_record"),
            F.col(CONTRACT.rescued_data_column).alias("_rescued_data"),
        )
    )
```

If the bronze schema contains usable parsed fields alongside rescued data, retain those fields in quarantine or retain an immutable raw-file reference. Never discard the only evidence needed to correct a mapping.

Create a second quarantine for business-rule or crosswalk failures after parsing. Keep parser failures separate so operators can distinguish schema/version problems from domain-data problems.

## Silver projection

Compile mapping entries into reviewed DataFrame expressions. Only known transform identifiers are allowed:

```python
TRANSFORMS = {
    "identity": lambda column, mapping: column,
    "trim": lambda column, mapping: F.trim(column),
    "upper": lambda column, mapping: F.upper(F.trim(column)),
    "to_decimal": lambda column, mapping: column.cast(mapping.target_type),
    "to_timestamp": build_timestamp_expression,
    "map_code": apply_approved_code_map,
}
```

Generate a projection, preserve original values when configured, and add provenance. Apply business expectations to the clean projection, not to raw XML field names scattered through the codebase.

```python
@dp.table(name="silver_message_v1", cluster_by_auto=True)
@dp.expect_or_fail("registered_contract", "_contract_id IS NOT NULL AND _mapping_version IS NOT NULL")
@dp.expect("record_key_present", "record_key IS NOT NULL")
def silver_message_v1():
    parsed = spark.readStream.table("bronze_message_v1").filter("_parse_status = 'parsed'")
    return compile_projection(parsed, CONTRACT).filter("_business_rule_status = 'accepted'")
```

`expect_or_drop` is not a substitute for quarantine. If a row is dropped by an expectation, ensure an independently defined quarantine dataset captures the same predicate first.

## Current-state configuration and corrections

For stable keys with sequenced updates, create a typed staging view and a target streaming table, then use `dp.create_auto_cdc_flow`. The mapping contract must supply the keys, sequence expression, delete condition, ignored metadata columns, and SCD type. Use a struct sequence when timestamps can tie.

Append-only reports should remain append-only. Deduplicate exact re-delivery by approved document/record identity and content hash without erasing legitimate repeated business events.

## Counts and reconciliation

For every update, make these counts reconcilable:

```text
files discovered
  -> routed files + unknown/ambiguous files
routed XML records
  -> parsed + corrupt/XSD-invalid + rescued
parsed records
  -> silver accepted + business quarantine + duplicate/correction handling
```

Track counts by source, contract, standard version, mapping version, and processing date. Do not expose raw payloads or restricted identifiers in operational dashboards.

## Validation sequence

1. Validate every contract and XSD fingerprint locally.
2. Compile every contract into a schema and projection without connecting to a workspace.
3. Parse authorized non-production valid and invalid fixtures.
4. Verify quarantine predicates before expectations that drop data.
5. Replay the identical files and prove the approved idempotency behavior.
6. Run old and new versions together and verify routing isolation.
7. Validate the bundle with an explicit profile.
8. Deploy and run a bounded source prefix or time window.
9. Reconcile source files, bronze, quarantine, and silver counts.
10. Obtain approval before backfill or recurring schedule enablement.
