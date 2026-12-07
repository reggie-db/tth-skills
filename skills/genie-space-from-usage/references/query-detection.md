# Query Detection And Clustering

Use this reference when classifying workspace traffic, ranking likely hand-written SQL, or grouping tables into candidate Genie Agents.

## Detection Modes

| Mode | Required evidence | Allowed outputs |
|---|---|---|
| Full | Visible `statement_text` plus query history and lineage | Normalized shapes, candidate examples, joins, filters, aggregates, and held-out benchmarks |
| Lineage-only | Query history or lineage without visible SQL text | Hot tables, co-query groups, audience demand, metadata gaps, and candidate scopes |

Do not claim example-SQL coverage in lineage-only mode.

## Run Order

1. `scripts/profile_query_clients.sql`
2. `scripts/rank_hot_tables.sql`
3. `scripts/rank_table_pairs.sql`
4. `scripts/rank_handwritten_shapes.sql` only when query text is visible

All scripts are read-only and use named parameters. Execute them on a bounded warehouse and preserve the exact parameter values in the report.

Recommended starting values:

- `lookback_days = 90`
- `min_users = 2`
- `min_user_days = 3`
- `min_runs = 5`
- `interactive_client_regex = '(databricks sql editor|sql editor)'` after confirming local values
- `bi_client_regex = '(tableau|power bi|looker|thoughtspot|qlik)'` after confirming local values
- `include_table_regex = '.*'` unless the user supplies a narrower catalog/schema scope
- `exclude_table_regex = 'a^'` when no exclusions are required

## Likely Human-Written SQL

A statement is example-eligible only when all of the following are supported by the workspace data:

- successful `SELECT`;
- executed by a human identity and as the same identity;
- originated from a confirmed interactive client, SQL Editor source, or interactive notebook;
- has no job, dashboard, alert, pipeline, or Genie source;
- is not a metadata probe, health check, or known generated statement;
- is not from a BI client;
- has visible text that can be normalized before leaving the restricted query.

Rank confidence using evidence, not a single boolean:

| Signal | Effect |
|---|---|
| Two or more distinct users | Strong positive |
| Use across several user-days and active days | Strong positive |
| Recent successful execution | Positive |
| Confirmed SQL Editor or interactive notebook source | Positive |
| One user supplies nearly all runs | Negative |
| Runs recur at a fixed minute/day pattern | Negative; investigate scheduling |
| BI client or generated SQL signature | Demand-only |
| Job, dashboard, alert, Genie, service principal, or run-as | Exclude |

Count at most one run per user, shape, and short analysis session when a single user's rapid reruns would dominate frequency. Retain both raw run count and capped user-day support so reviewers can see the difference.

## Query Normalization

Normalize inside Databricks before returning text:

1. remove block and line comments;
2. replace string, numeric, date, timestamp, UUID, and long identifier literals with typed placeholders where possible;
3. collapse whitespace and normalize case outside quoted identifiers;
4. hash the normalized text;
5. return the normalized shape, hash, evidence counts, referenced tables, and a restricted representative statement ID.

The included ranking script performs conservative string and numeric replacement. Before using a selected shape as example SQL, retrieve it only inside the restricted workspace, parse it with an approved SQL parser when available, parameterize every varying literal, and inspect it for identifiers or comments that reveal sensitive data. Never send the raw statement to an LLM.

## Demand Signals

BI clients, dashboards, and classic notebooks may show that a table matters even when their SQL is unsuitable as an example. Keep separate fields for:

- interactive ad hoc demand;
- BI/dashboard demand;
- classic notebook lineage;
- existing Genie demand.

Do not combine these into one unexplained popularity score.

## Table Affinity And Candidate Groups

Build a table graph from statements that directly reference two or more sources:

- node weight: distinct interactive users, user-days, runs, active days, and recency;
- edge weight: distinct statements and users that directly co-query the pair;
- optional boost: declared PK/FK relationship or reviewed compatible keys;
- penalty: edge is dominated by one user or one generated query family.

Connected components are sufficient for small results. For larger graphs, use a community algorithm but retain the evidence behind every edge. Split groups that mix unrelated business grains or exceed five initial data sources. Never join two tables merely because their column names match.

## Audience Mapping

Use one of:

- SCIM group membership fetched under approved access;
- an approved user-to-team table;
- a maintained CSV mapping;
- query tags whose ownership and meaning are documented.

Do not infer teams from email domains, names, or query topics. Proposal reports use group summaries and suppress named-user rankings.

## Existing Coverage

Compare each candidate's source set with current Genie Agents. Use source overlap, audience, purpose, and observed use rather than title similarity alone. High source overlap normally means proposing an update. A candidate with similar tables but a different governed audience or purpose may still justify a separate Agent after review.
