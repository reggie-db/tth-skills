---
name: generate-metadata
description: >-
  Generate evidence-backed Unity Catalog descriptions for tables, views, Metric Views, columns, dimensions, and measures. Use Genie One and governed semantic context first, return confidence-scored proposals inline, and apply only an explicitly approved set after backing up current metadata.
metadata:
  category: Data governance
  summary: "Propose, review, back up, and safely apply business metadata."
  version: "0.1.0"
  author: reggie-db
---

# Generate Metadata

## Overview

Improve Unity Catalog metadata from the strongest available business evidence. Use Genie One to find ontology and semantic context, reconcile it with current comments and object definitions, and return an inline review instead of creating a PDF or CSV by default.

This workflow is proposal-first. Read-only discovery may proceed within the requested scope. Do not change comments, tags, view definitions, Metric View definitions, or other workspace metadata until the user approves the exact objects or a precise confidence rule.

## When to Use

Use this skill when the user asks to:

- generate or improve descriptions for Unity Catalog relations or fields;
- document a catalog, schema, table family, view, or Metric View;
- prepare metadata for analysts, discovery, or Genie;
- compare existing comments with ontology or observed semantics;
- review, approve, or apply confidence-scored metadata proposals;
- back up and restore descriptions around a metadata update.

Do not use this skill to invent a business glossary without governed source evidence, redesign schemas, rename fields, delete test objects, or certify data. Surface those as separate recommendations.

## Required Inputs

Resolve these before workspace access:

- the target catalog, schema, relations, or natural-language domain;
- the Databricks profile;
- whether views and Metric Views are included;
- whether accurate existing comments may be evolved;
- the review threshold, default `0.85`;
- whether the request is proposal-only or may later include approved application.

If the target is unclear, ask one concise scoping question before discovery. Prefer a bounded catalog/schema or explicit relation list. If the user gives a fuzzy domain such as “fuel sales,” use Genie One to locate the governed sources and then confirm the resolved scope in the proposal.

Resolve one explicit profile before every workspace CLI call and pass `--profile <name>`. Prefer `dbx auth profile` from `@dbx-tools/cli` or an ignored project `.env`; never silently use the Databricks CLI default.

## Quick Start

1. Confirm or resolve the scope, profile, object types, existing-comment policy, and confidence threshold.
2. Ask Genie One for the domain ontology, business grain, keys, measures, units, filters, time semantics, and unresolved ambiguities. Reuse one session label for follow-ups.
3. Read current relation, column, tag, constraint, view, and Metric View metadata for the bounded scope.
4. Use privacy-safe aggregate profiling or ephemeral samples only when semantic sources and metadata leave a material gap.
5. Return the proposal inline with evidence, action, confidence, write status, and review items.
6. Let the user approve exact entries, named relations, or an unambiguous rule such as “all proposals at or above 0.90.”
7. Immediately before any write, re-read current values, create a private local backup, show the exact mutation plan, and apply only the approved set.
8. Re-read the changed metadata, report partial failures, and provide the backup and restore path.

Read [discovery and fallback](references/discovery-and-fallback.md) before running Genie or profiling data. Read [review and apply](references/review-and-apply.md) before presenting a large review or changing metadata.

## Evidence and Confidence

Prefer evidence in this order:

1. certified ontology, governed semantic definitions, and owner-approved documentation;
2. existing comments, tags, constraints, Metric View definitions, and curated Genie instructions;
3. view definitions, lineage, and repeated same-schema relationships;
4. schema, types, names, and privacy-safe aggregate profiles;
5. ephemeral row samples as a last resort.

Never turn a field name alone into a confident business fact. Do not add units, code meanings, denominator rules, filters, same-period logic, sensitivity claims, or synthetic-data status unless the evidence supports them.

Use these confidence bands consistently:

| Confidence | Meaning | Default treatment |
|---:|---|---|
| `0.90-1.00` | Explicit semantic source, corroborated by current metadata or profiling. | Eligible for approval. |
| `0.85-0.89` | Multiple consistent signals with no material conflict. | Eligible at the default threshold. |
| `0.70-0.84` | Plausible but missing an owner-confirmed meaning, unit, rule, or relationship. | Review only. |
| `<0.70` | Name-based or conflicting inference. | Do not recommend writing. |

Choose an action for every item:

- `keep`: the current description is accurate and materially sufficient;
- `add`: no useful description exists;
- `evolve`: preserve accurate existing meaning while making it clearer;
- `review`: evidence is insufficient or conflicting.

## Inline Review

Always include:

1. **Scope and sources** - resolved profile, objects, object types, Genie session, certification status of semantic sources, and whether profiling or samples were used.
2. **Plan** - what would be kept, added, evolved, held for review, and excluded.
3. **Table and relation proposals** - object, type, action, proposed description, confidence, and status.
4. **Column, dimension, and measure proposals** - grouped by relation, with existing text when it is being evolved.
5. **Items to review** - ambiguous units, naming drift, possible sensitive data, conflicting definitions, test/deprecated objects, and unsupported business rules.
6. **Approval options** - exact objects, named relations, or a confidence threshold.

Use `eligible` rather than `write` when the user has not yet approved a mutation. Do not imply that confidence alone authorizes a change.

If there are 50 or fewer changed items, show them all inline. For a larger result, show all relation-level proposals, counts by action and confidence band, every unresolved item, and the first coherent batch of field proposals. Then ask whether to expand named relations, all items at or above a chosen confidence, or the full set. Do not generate a PDF or CSV unless requested.

## Approval, Backup, and Application

Treat approval as an exact set and require an explicit mutation verb such as `apply`, `write`, or `update`. Positive feedback such as “looks good” does not by itself authorize a workspace change. If the review was truncated or batched, ask for an explicit relation list or confidence rule before applying anything.

Before a write:

1. Re-read every current value in the approved set and compare it with the proposal's recorded `existing_description`.
2. Stop on drift and show the conflict; do not overwrite a newly changed value silently.
3. Create a new private backup under `~/.codex/backups/generate-metadata/<filesystem-safe-profile>/<utc-timestamp>/` with directory mode `0700` and file mode `0600`.
4. Store `manifest.json` with the profile, workspace, actor, scope, evidence summary, approval rule, before values, proposed values, confidence, and per-item status. Include `restore.sql` where the object type supports reversible comment DDL. Never put raw rows or sampled values in the backup.
5. Show the exact mutations and restore location before execution.
6. Apply only the approved set in bounded batches. Stop on an unexpected failure, report any already-applied subset, and preserve the restore instructions.
7. Verify every changed value by reading it back from Unity Catalog.

Use the supported mechanism for each object type. Table and ordinary column comments may use supported SQL DDL. Views and Metric Views may be owned by source-controlled definitions or product APIs; update the owner instead of forcing table DDL onto an unsupported object. If code needs direct Genie integration, inspect and reuse the current `@dbx-tools/genie` package rather than creating another wrapper.

## Guardrails

- Keep accurate existing meaning; clarity is not permission to replace domain terminology.
- State source certification accurately. Genie access does not make an uncertified source certified.
- Prefer ontology and semantic definitions over raw-data inference.
- Never persist raw samples, unique identifiers, personal data, secrets, or high-cardinality values in prompts, output, logs, or backups.
- Use aggregate profiling and low-cardinality values only after considering sensitivity and authorization.
- Mark synthetic, test, deprecated, or temporary assets as review items; do not delete or retag them without a separate approved request.
- Separate metadata recommendations from schema changes, synonym tags, constraints, grants, and data-quality fixes.
- Require explicit approval before any workspace mutation.

## Expected Outputs

- a resolved and bounded object scope;
- Genie-grounded semantic findings with source status;
- inline table, view, Metric View, column, dimension, and measure proposals;
- confidence, action, rationale, eligibility, and unresolved-review items;
- an exact approval and mutation plan;
- a private before-state backup and restore artifact for approved writes;
- post-write verification and a clear partial-failure report when needed.

## References

- [Discovery and fallback](references/discovery-and-fallback.md)
- [Review and apply](references/review-and-apply.md)
