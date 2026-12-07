# Mapping contract and versioning

Use one mapping contract for one message type, standard version, vendor profile, and target silver table. Split a physical XML document into multiple contracts only when it contains independently versioned record types with different grains.

## Contract identity

`contract_id` is a stable lowercase identifier. `mapping_version` is immutable once data has been published. The tuple below selects parsing and projection behavior:

```text
(contract_id, standard_version, vendor_profile, mapping_version)
```

Do not use "latest" at runtime. A routing registry can point a source/version discriminator to a concrete tuple, but the selected tuple must be persisted on every output row.

## XSD bundle

Record the entrypoint and every required include/import as a relative path plus SHA-256. Resolve paths under one approved `xsd_root`; reject absolute paths and parent traversal. Keep the complete bundle together so relative imports continue to work.

The bundle fingerprint is deterministic:

1. sort files by normalized relative path;
2. hash each file's bytes;
3. hash lines shaped as `<relative-path>\0<file-sha256>\n` in that order.

The validator checks individual file hashes and the bundle hash when `--xsd-root` is supplied.

XSD row validation and Spark schema construction are independent. `rowValidationXSDPath` marks invalid row-level records as corrupt according to the parser mode. It does not make Spark use XSD data types. `XSDToSchema` can help with basic simple, complex, and sequence types, but an authorized schema can use features it does not support. Review and pin the final Spark schema.

## XML parser contract

Record these explicitly:

- `row_tag`: record element passed to the XML reader;
- `namespace_policy`: `preserve` by default; `ignore` requires a reviewed collision analysis;
- `attribute_prefix` and `value_tag`;
- `encoding`, date, timestamp, and timestamp-without-timezone formats;
- `reader_case_sensitive`;
- corrupt-record and rescued-data column names;
- parser mode, normally `PERMISSIVE` so evidence is retained.

A vendor profile that changes any parser behavior needs its own contract even when the nominal XSD version is unchanged.

## Field mappings

Each field mapping has one owner and one meaning:

| Field | Purpose |
|---|---|
| `source_path` | Path in the parsed XML row, including attribute/value conventions. |
| `target_column` | Stable snake-case silver column. |
| `target_type` | Explicit Spark/SQL data type. |
| `required` | Business-required after parsing; not assumed from XSD alone. |
| `preserve_source` | Retain a separately named original value when conversion or code mapping occurs. |
| `transform` | Named deterministic transform; `identity` for direct projection. |
| `timezone` / `unit` / `currency` | Interpretation supplied by the approved agreement. |
| `code_map` | Versioned code translation; unknown values go to quarantine or a source-code column. |

Do not embed arbitrary Python or SQL expressions in the contract. Map approved transform names to reviewed implementations in code. This keeps the contract auditable and prevents it from becoming executable input.

## Keys and corrections

Define the target grain in one sentence and identify columns for:

- deterministic primary key;
- source document identifier;
- source record identifier;
- event or effective time;
- source update or sequence time;
- optional delete or cancellation signal;
- deterministic tie-breaker when the source sequence is not unique.

Correction modes:

| Mode | Use when |
|---|---|
| `append` | Every message is a distinct immutable fact. |
| `replace_file` | A later delivery fully supersedes a named earlier file and the agreement defines that relationship. |
| `auto_cdc_type_1` | Stable key and total ordering define current state. |
| `auto_cdc_type_2` | Effective-dated history is required and stable key/order semantics are approved. |

Do not use file modification time as the business sequence unless the delivery agreement explicitly defines it that way.

## Compatibility

Classify a change before release:

- **Mapping patch:** defect fix that does not reinterpret published values. Publish a new version and document whether historical reprocessing is approved.
- **Additive mapping:** new nullable target columns or a new silver table. Old versions continue using their pinned projection.
- **Breaking mapping:** type, meaning, key, unit, code-map, or correction change. Publish a new major mapping version and keep old outputs queryable.
- **Schema change:** any XSD-byte change, even when the declared standard version is unchanged. Register a new bundle fingerprint and investigate before promotion.

Reprocessing is an explicit data correction. Record the old and new mapping versions, affected paths/time range, row counts, approvals, and rollback plan.
