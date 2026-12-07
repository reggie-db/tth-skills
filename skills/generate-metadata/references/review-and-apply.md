# Review and Apply

## Inline review shape

Begin with a short summary:

```text
Scope: <catalog.schema or relation list>
Objects: <counts by type>
Evidence: <Genie/ontology sources and certification>, current UC metadata, <other evidence>
Threshold: 0.85
Result: <keep>, <add>, <evolve>, <review>
```

Use compact tables for relation proposals:

| Relation | Type | Action | Proposed description | Evidence | Confidence | Status |
|---|---|---|---|---|---:|---|

Group field proposals by relation:

| Field | Kind | Action | Existing | Proposed | Evidence | Confidence | Status |
|---|---|---|---|---|---|---:|---|

Use these statuses:

- `eligible` - meets the chosen threshold but is not approved yet;
- `review` - below threshold or blocked by ambiguity;
- `keep` - no mutation proposed;
- `approved` - the user explicitly selected the exact item or rule;
- `applied` / `failed` - execution result after approval.

End with numbered review items and a concrete approval prompt, for example:

```text
You can approve exact relations, named fields, or a rule such as “apply all eligible proposals at or above 0.90 except analytics.test_table.”
```

Do not count a PDF, CSV, notebook, or hidden local file as the review unless the user requested that format.

## Large reviews

For more than 50 changed fields:

1. show every relation proposal;
2. show counts by action, confidence band, object type, and relation;
3. show every conflict and sensitive-data concern;
4. show one coherent field batch inline;
5. ask which relations or confidence band to expand next.

Never use truncation as approval. A threshold rule applies only to proposals whose exact text and object identity are available to the user, either in the current inline review or in a specifically requested expansion.

## Backup contract

Create a fresh directory for every approved application:

```text
~/.codex/backups/generate-metadata/<filesystem-safe-profile>/<YYYYMMDDTHHMMSSZ>/
├── manifest.json
└── restore.sql
```

Convert the profile to a filesystem-safe directory name without changing the profile used for Databricks calls. Use permissions `0700` for directories and `0600` for files. If a timestamp collides, create a new suffixed directory; never overwrite an earlier backup.

`manifest.json` should contain:

```json
{
  "format_version": 1,
  "created_at": "<UTC timestamp>",
  "profile": "<profile>",
  "workspace_host": "<host>",
  "actor": "<current user>",
  "scope": ["catalog.schema.object"],
  "approval": {"kind": "threshold-or-explicit-list", "value": "<rule>"},
  "sources": [{"name": "<source>", "certification": "<status>"}],
  "items": [
    {
      "object_type": "table-or-column-or-semantic-field",
      "object": "catalog.schema.object",
      "field": null,
      "before": null,
      "after": "<approved description>",
      "action": "add",
      "confidence": 0.93,
      "status": "pending"
    }
  ]
}
```

Record `null` explicitly for missing prior comments. Do not include raw data, samples, query results, tokens, or credentials.

Generate `restore.sql` only for object types whose comments can be restored safely with supported SQL. For source-controlled views or Metric Views, put restoration instructions and the owning definition path in the manifest rather than inventing unsupported DDL.

## Mutation safety

Immediately before execution:

- read the current value again;
- compare it byte-for-byte with the recorded `before` value;
- stop and report drift for any mismatch;
- quote each identifier part independently with backticks and double embedded backticks;
- quote SQL strings with single quotes and double embedded single quotes;
- preserve `NULL` as a missing comment rather than the text `"null"`;
- show the exact apply and restore plan.

For supported ordinary tables, statements may resemble:

```sql
COMMENT ON TABLE `catalog`.`schema`.`table` IS 'Approved description';
ALTER TABLE `catalog`.`schema`.`table`
  ALTER COLUMN `column_name` COMMENT 'Approved description';
```

Verify the supported syntax for the actual object type and current Databricks runtime before execution. Do not assume ordinary table syntax is valid for a view, foreign table, streaming table, or Metric View.

Apply in small, deterministic batches. On failure:

1. stop the remaining batch;
2. identify which items were applied, failed, or not attempted;
3. update the local manifest statuses;
4. offer the exact restore statements for the applied subset;
5. do not auto-rollback if rollback itself would be an unapproved workspace mutation.

After success, read every changed value back and compare it with the approved proposal. Report the backup directory, changed count, verification result, and any skipped items.
