---
name: genie-space-from-usage
description: >-
  Analyze Databricks query history and lineage to find recurring human-written SQL, group frequently co-queried data into focused Genie Agents, and draft joins, questions, examples, and benchmarks from observed usage. Propose first and create only after approval; use when workspace usage is the primary evidence rather than persona requirements alone.
metadata:
  category: Platform adoption
  summary: "Turn recurring ad hoc SQL patterns into evidence-backed, team-scoped Genie Agents."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Genie Space From Usage

## Overview

Find analysis that people repeatedly perform by hand and turn it into focused, benchmarked Genie Agents. Use `system.query.history` to identify likely human-written query shapes and `system.access.table_lineage` to identify the tables people actually named. Treat BI traffic as demand evidence, not as authored SQL.

This workflow is proposal-first. Read-only discovery may produce candidate reports, but do not create or update a Genie Agent, persist discovery tables, grant permissions, deploy a bundle, or schedule a recurring scan until the user approves the exact mutation.

## When to Use

Use this skill when the user asks to:

- find which Genie Agents or spaces should be built from existing SQL usage;
- identify frequent ad hoc or likely hand-written queries;
- turn SQL Editor or interactive notebook patterns into Genie questions and examples;
- cluster frequently co-queried tables into domain- or team-scoped Agents;
- compare candidate Agents with existing Genie coverage;
- refresh an existing Agent from new query patterns without silently rewriting it.

Do not use this skill to rank individual employees, inspect query text for performance management, or infer a team from an email domain. Do not treat popular SQL as correct merely because it is frequent.

## Prerequisites

Collect or resolve:

- an explicit Databricks profile and SQL warehouse;
- lookback window, catalog/schema scope, maximum candidate count, and intended audience;
- read access to `system.query.history` and `system.access.table_lineage`;
- account-admin or `databricks_pii_access` access if query text is needed;
- a supplied team mapping such as SCIM groups, query tags, or an approved mapping table;
- parent folder path and audience group only if live creation is requested.

Resolve the profile before every workspace CLI call and pass `--profile <name>`. Prefer `dbx auth profile` from `@dbx-tools/cli` or a repository-configured ignored `.env`; never silently use the Databricks CLI default.

If `statement_text` is redacted, use lineage-only mode. That mode can identify hot tables, co-query affinity, and candidate audiences, but it cannot author trusted example SQL or SQL-grounded benchmarks.

## Quick Start

1. Resolve the profile and warehouse, then confirm the analysis scope.
2. Run `scripts/profile_query_clients.sql` first. Show the client/source distribution and have the user confirm which values represent interactive SQL, BI, and automation.
3. Run the read-only scripts described in [query detection](references/query-detection.md) with bounded parameters.
4. Build candidate table groups from hot-table and co-query evidence. Start with five or fewer data sources per Agent.
5. Compare candidates with existing Agents and check audience access to every proposed source.
6. Produce a proposal for each candidate and stop for approval.
7. After approval, design and validate the serialized Agent definition using [Genie design](references/genie-design.md).
8. Deploy through a bundle when the Agent should live in source control; otherwise use the supported Genie API or CLI.
9. Run benchmarks before granting the audience `CAN_RUN` and measure adoption after two to four weeks.

## Workflow

### 1. Establish the analysis boundary

Record the profile, warehouse, lookback dates, included and excluded catalogs/schemas, audience mapping source, minimum distinct users, minimum user-days, minimum runs, and maximum candidates. Default to a 90-day lookback, at least 2 distinct users, at least 3 user-days, and at least 5 runs per normalized shape; tune these thresholds to workspace size.

Report only team- or group-level evidence. Keep named-user detail inside restricted discovery results and omit it from proposal reports.

### 2. Verify access and select a mode

Use bounded read-only SQL to check:

- whether query history and lineage are accessible;
- the latest available event time;
- whether `statement_text` is present or `<REDACTED>`;
- whether the selected lookback contains enough successful interactive statements;
- whether lineage is available for those statements.

Select one mode:

- **Full mode:** normalized query shapes, representative statement IDs, table use, joins, filters, aggregates, questions, examples, and benchmarks.
- **Lineage-only mode:** table demand, co-query groups, audience evidence, and metadata gaps. Do not fabricate example SQL.

### 3. Profile clients before classifying queries

Run `scripts/profile_query_clients.sql`. `client_application` values are workspace-specific and may change, so do not freeze an allow-list from an example. Confirm interactive and BI regular expressions with the user before ranking shapes.

Classify traffic as:

- **Example-eligible:** successful self-run `SELECT` statements from confirmed interactive clients, SQL Editor sessions, or interactive notebooks; no job, alert, dashboard, Genie, or other automated source.
- **Demand-only:** BI-generated SQL and classic-notebook lineage. It can increase table demand but must not become certified example SQL.
- **Excluded:** jobs, pipelines, dashboards, alerts, existing Genie traffic, service principals, run-as activity, metadata probes, failed statements, and known generated health checks.

Read [query detection](references/query-detection.md) before changing this classification.

### 4. Rank likely hand-written query shapes

Run `scripts/rank_handwritten_shapes.sql`. It removes comments and literals before returning SQL text, groups variants into a shape hash, and reports distinct users, user-days, active days, runs, recency, duration, and referenced tables.

Favor shapes supported by multiple users or repeated user-days. Cap the influence of one user repeatedly rerunning the same statement. Fixed-time recurrence, a single dominant user, BI clients, or query-source metadata indicating automation lower confidence.

Never send raw query literals to an LLM or copy them into a report. A representative statement ID may be retained in a restricted result for later validation.

### 5. Find hot tables and coherent groups

Run `scripts/rank_hot_tables.sql` and `scripts/rank_table_pairs.sql`. Build a graph whose nodes are tables and whose edges are same-statement co-use, boosted only by declared constraints or compatible join-key evidence.

Use connected components or a community method appropriate to the result size. Prefer a small, explainable group over a mathematically dense but semantically mixed cluster. Start with five or fewer tables or Metric Views; split a candidate before approaching the 30-source API limit.

Attach an audience only from an approved team mapping. If no mapping is available, present likely users as an unresolved governance input rather than guessing.

### 6. Reconcile existing Genie coverage

List existing Agents through the supported Genie API or CLI and use `aibiGenie` audit events plus Genie-issued query lineage to understand current use. If a candidate overlaps an existing Agent materially, propose an update instead of a duplicate.

Inspect the current `@dbx-tools/genie` package before adding Node integration. Reuse its supported create, read, and chat helpers; do not add a parallel Genie API wrapper.

### 7. Check the semantic layer

If frequent shapes repeatedly encode the same KPI, fiscal logic, join path, or default filter over raw tables, recommend a governed Metric View before creating the Agent. Do not convert popular but unreviewed formulas into certified metrics.

Prefer an existing Metric View over including both it and its base table. Mark missing measures, dimensions, comments, constraints, and security policy as upstream gaps in the proposal.

### 8. Draft each candidate

For every candidate, provide:

- title, description, audience group, and purpose;
- proposed data sources and why each belongs;
- evidence: users, user-days, runs, recency, table affinity, and existing-space overlap;
- likely questions and query shapes, with no raw literals;
- proposed joins and the evidence supporting each one;
- metadata and semantic gaps;
- sensitive, masked, technical, or noisy columns to exclude;
- readiness confidence per question;
- whether full or lineage-only mode was used;
- deployment form, permission plan, benchmark plan, and expected review owner.

Do not draft a join from column-name similarity alone. Do not expose individual user rankings.

### 9. Approval gate

Stop after presenting the proposals. Obtain explicit approval for the selected candidate, audience, data sources, joins, examples, source comments or drafted descriptions, permissions, deployment method, and whether any discovery results may be persisted.

Approval to create one Agent does not authorize creation of every candidate or a recurring schedule.

### 10. Author and validate the Agent

Read [Genie design](references/genie-design.md). Re-execute selected examples or use `EXPLAIN` on the target warehouse as the creating identity. Parameterize varying literals, qualify column references, and keep held-out query shapes for benchmarks.

Validate the generated definition:

```bash
python3 skills/genie-space-from-usage/scripts/validate_genie_space.py \
  path/to/candidate.geniespace.json
```

Do not deploy an invalid definition or one with unresolved Low-confidence business questions.

### 11. Deploy, benchmark, and observe

Prefer a Declarative Automation Bundle `genie_spaces` resource for a maintained Agent. Use a direct create call only for an approved one-off workflow. Resolve the target warehouse explicitly, create or update only the approved Agent, grant only the approved group, and record the resulting ID.

Run held-out benchmarks before broad sharing. After two to four weeks, report group-level conversation use, benchmark quality, feedback, and whether ad hoc query volume on the covered tables changed. A scheduled refresh may only propose diffs; it must not silently add tables, examples, permissions, or instructions.

Read [governance and operations](references/governance-and-operations.md) before deployment or persistence.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | yes | Explicit Databricks profile for every workspace call. |
| `warehouse_id` | yes for SQL and creation | SQL warehouse used for analysis, validation, and the Agent. |
| `lookback_days` | yes | Bounded history window; default 90. |
| `interactive_client_regex` | yes after profiling | Confirmed clients eligible to supply example SQL. |
| `bi_client_regex` | yes after profiling | Clients counted as demand-only. |
| `min_users` / `min_user_days` / `min_runs` | yes | Evidence thresholds for recurring shapes. |
| `include_scope` / `exclude_scope` | yes | Catalog and schema boundaries. |
| `team_mapping` | yes for audience assignment | Approved user-to-group mapping; never inferred from domains. |
| `max_candidates` | yes | Bound on proposal count. |
| `parent_path` | yes for creation | Approved destination for the Agent. |
| `deployment_mode` | yes for creation | Bundle or direct API/CLI. |

## Expected Outputs

- client/source profile and selected detection mode;
- normalized query-shape report with no raw literals;
- hot-table and table-affinity results;
- candidate Agent proposals with evidence, audience, readiness, and gaps;
- approved `*.geniespace.json` and bundle resource or created Agent ID;
- validator and benchmark results;
- adoption and drift queries for later review.

## Guardrails

- Use query history to improve self-service analytics, not to surveil or rank individuals.
- Never send raw query text or literals to an external model. Normalize first and keep raw text restricted.
- Do not create, update, deploy, grant, persist, or schedule without explicit approval for that action.
- Do not infer business definitions, join cardinality, fiscal rules, or audience membership.
- Treat frequency as demand evidence, not correctness. Require independent use, successful revalidation, owner review, and benchmarks.
- Count BI traffic only as demand evidence; never turn tool-generated SQL into examples.
- Include only sources the audience can already query, and verify access before creation.
- Exclude masked, PII-tagged, raw-text, hash, ingestion, and technical columns unless an approved use requires them.
- Prefer Metric Views for reusable governed KPIs; do not certify repeated ad hoc formulas as metrics.
- A refresh proposes a diff. It never silently rewrites a live Agent.

## References

- [Query detection and clustering](references/query-detection.md)
- [Genie design and validation](references/genie-design.md)
- [Governance and operations](references/governance-and-operations.md)
