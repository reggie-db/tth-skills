# Genie Design And Validation

Use this reference after a candidate proposal has been approved.

## Design Gate

Before authoring, confirm:

- approved audience, purpose, title, description, warehouse, and parent path;
- approved sources and audience `SELECT` access;
- reviewed business terms, joins, filters, metrics, and fiscal conventions;
- whether recurring metrics should first be moved into a Metric View;
- full mode or lineage-only mode;
- approved deployment method and permission group.

Do not create a live Agent from a lineage-only proposal unless a data owner supplies and approves the missing semantics, examples, and benchmark strategy.

## Evidence To Agent Surfaces

| Agent surface | Evidence and rule |
|---|---|
| title and description | Candidate scope, table comments, and approved audience language; description must state purpose and boundary |
| data sources | Approved coherent group; prefer Metric Views for governed metrics; start with five or fewer |
| column configs | UC comments, approved synonyms, selective entity/format assistance, and exclusions for sensitive or technical fields |
| join specs | Repeated observed joins plus type, constraint, and cardinality validation; qualify every column |
| example question SQL | Example-eligible shapes used independently, parameterized, re-executed, and owner-reviewed |
| SQL snippets | Repeated filters or expressions not already governed by a Metric View |
| sample questions | Business-language versions of supported query shapes |
| benchmarks | Held-out supported shapes, not copies of examples |
| text instruction | One short global instruction only when the behavior cannot be encoded structurally |

Do not add both a Metric View and its base table merely to expose the same metrics.

## Example SQL

For every selected example:

1. retrieve the raw statement only in the restricted workspace;
2. remove comments and sensitive literals;
3. replace varying literals with described parameters and safe defaults from profiled non-sensitive values;
4. simplify tool- or notebook-specific wrappers;
5. fully qualify table and column references;
6. re-run or `EXPLAIN` it on the target warehouse as the creating identity;
7. confirm the metric, join, and filter semantics with an owner;
8. add usage guidance that explains the reusable pattern.

Popularity alone does not make SQL certified. Drop failing, ambiguous, user-specific, or sensitive examples.

## Joins

A join requires more than co-query affinity. Support it with at least one reviewed source such as:

- declared primary/foreign key metadata;
- repeated identical join predicates from independent users;
- compatible data types plus bounded cardinality checks;
- an approved semantic model or data-owner confirmation.

Estimate relationship direction with bounded distinct-key probes. Never invent a many-to-one tag. Prefix every column in the join expression with its table alias.

## Serialized Definition

Use serialized-space version 2. Required invariants include:

- IDs are 32 lowercase hexadecimal characters without hyphens;
- sample-question and benchmark IDs are unique across those two collections;
- instruction IDs are unique across text instructions, examples, joins, and snippets;
- id-keyed arrays are sorted by ID;
- source arrays are sorted by identifier and column configs by column name;
- `question`, `sql`, `content`, descriptions, and synonyms use the API's array-of-strings shapes;
- at most one text-instruction item;
- benchmarks are top-level under `benchmarks.questions`;
- every benchmark has an SQL answer object; Agent-only items use empty SQL content plus an evaluation note;
- no more than 30 sources and no string longer than 25,000 characters;
- total serialized JSON remains below 3.5 MB.

Run the local validator before a CLI, bundle, or API call:

```bash
python3 skills/genie-space-from-usage/scripts/validate_genie_space.py candidate.geniespace.json
```

The validator accepts either the serialized definition itself or an API wrapper whose `serialized_space` field is a JSON string.

## Deployment

Prefer a Declarative Automation Bundle for a maintained Agent:

```yaml
resources:
  genie_spaces:
    operations_agent:
      title: Operations analysis
      description: Answers approved operations questions from governed sources.
      warehouse_id: ${var.warehouse_id}
      parent_path: ${var.genie_parent_path}
      file_path: ./operations.geniespace.json
      permissions:
        - level: CAN_RUN
          group_name: ${var.audience_group}
```

Use the current supported bundle schema and CLI version; do not assume preview fields remain unchanged. For Node integrations, inspect and reuse the current `@dbx-tools/genie` create/read helpers. Do not create another API facade.

Direct creation or update still requires explicit approval immediately before the write. Resolve the warehouse and pass the explicit profile to every CLI call.

## Benchmark Gate

Use held-out shapes that cover distinct query patterns: aggregation, grouping, time filters, ranking, joins, and governed measures. Execute deterministic benchmark SQL before storing it. Report pass rate and failures before audience rollout. Do not tune examples against the held-out set until the initial result is recorded.
