# Evidence Discovery

Read this before running any discovery SQL. Every query here is read-only and returns counts or metadata. None of them read table rows or query statement text.

## Before you run anything

1. Resolve the SQL warehouse explicitly. From the CLI, resolve one explicit Databricks profile first: prefer `dbx auth profile` from `@dbx-tools/cli`, or a repository-configured ignored `.env` key, and pass `--profile <name>` on every call. Never fall back silently to the Databricks CLI default. In a notebook or Genie Code session there is no CLI profile. Use the warehouse attached to the notebook, confirm its name and the catalog with the user, and do not switch warehouses without asking.
2. Confirm the catalog to inspect. Do not scan every catalog in a workspace.
3. Confirm the lookback window. The default is 90 days.
4. Confirm the client classification for `client_application`. Ask the user which values are interactive SQL, which are BI tools, and which are automation. The regular expressions are workspace-specific and must not be frozen from an example.

## The queries

| File | Question it answers | Access it needs |
|---|---|---|
| [`discover_uc_inventory.sql`](../scripts/discover_uc_inventory.sql) | What tables and columns exist, and how many have comments? | Metadata visible to the caller |
| [`discover_data_domain_coverage.sql`](../scripts/discover_data_domain_coverage.sql) | Which data domains have tables whose names suggest them, and are those tables documented? | Metadata visible to the caller |
| [`discover_table_popularity.sql`](../scripts/discover_table_popularity.sql) | Which tables do people and tools read most, measured in distinct users and statements? | `system.query.history` and `system.access.table_lineage` |
| [`discover_genie_use.sql`](../scripts/discover_genie_use.sql) | How much Genie activity exists, by audit action? | `system.access.audit` |
| [`discover_popularity_preflight.sql`](../scripts/discover_popularity_preflight.sql) | Did the popularity filters keep any statements, and did any touch the catalog? Counts only. | `system.query.history` and `system.access.table_lineage` |

Access to the `system` catalog is controlled by grants. The system tables overview lists the requirements, which include `USE CATALOG` on the system catalog and `USE SCHEMA` and `SELECT` on the system schemas. See [System tables reference](https://docs.databricks.com/aws/en/admin/system-tables/).

## How to run them

Bind the named parameters, then run the file in the chosen warehouse. Keep the lookback bounded. For example, `:lookback_days` is 90 and `:catalog` is one catalog name.

Parameter notes:

- `:interactive_client_regex` and `:bi_client_regex` are lowercase patterns matched against `lower(client_application)`. Example values for review are `sql editor|notebook` and `tableau|power ?bi|looker`. Confirm them with the user first.
- `discover_data_domain_coverage.sql` contains its own domain patterns in a `VALUES` block. Edit them per workspace. A match means a table name suggests a domain, not that the data is correct.

## Reading the popularity output

[`discover_table_popularity.sql`](../scripts/discover_table_popularity.sql) separates two kinds of demand:

- `interactive_*` counts come from SQL editor and notebook sessions.
- `bi_*` counts come from BI tools.

Both count as demand. Neither proves the data is correct, complete, or the right source for a KPI. Use the counts to rank where to look first.

### Zero rows are not "no usage"

An empty result from the popularity query has three possible causes, and only one of them is a finding. Run [`discover_popularity_preflight.sql`](../scripts/discover_popularity_preflight.sql) and report exactly one of these phrases:

| Preflight result | Report as | Meaning |
|---|---|---|
| `eligible_statements` = 0 | **no rows returned** | Query-history filters or grants removed every statement. This is a query or access problem. It says nothing about the catalog. |
| `eligible_statements` > 0, `catalog_lineage_statements` = 0 | **no usage of this catalog in the lookback window** | The filters worked, and no eligible statement read this catalog. |
| `catalog_lineage_statements` > 0, popularity returned zero rows | **rows excluded by client classification** | Usage exists, but the interactive and BI regexes did not match it. Re-check them with the user. |

Never write "no usage" from a popularity query alone. Until the preflight has been run, a zero is "no rows returned".

Treat a table with many distinct users and few statements as shared reference data. Treat a table with many statements and one user as a personal workbench until a second user confirms it.

## Mapping evidence to candidates

For each candidate, record one status:

| Status | Meaning | Effect on score |
|---|---|---|
| `supported` | Governed, documented tables exist for each data domain, and popularity shows real use. | Data readiness can be scored 4 or 5 with evidence. |
| `partial` | Some domains exist, or the tables are undocumented or unused. | Data readiness is scored 2 or 3. Name the gap. |
| `missing` | No matching tables were found in scope. | Data readiness is 1 or 2. The gap may be a foundation candidate. |

Name the table or domain you found for each `supported` or `partial` status. Do not write a status from a name match alone. Confirm the table with the data owner.

## Privacy and scope

- These queries return table names, counts, and distinct-user counts. They do not return statement text, user names, or row data.
- Do not export the output to an external model with user identities. The popularity query already excludes them.
- Do not use these results to rank people. Report by table, domain, or team.
- If a result shows a restricted table name, keep it inside the discussion and do not paste it into the brief.

## Stop conditions

Stop and ask for direction when:

- the profile or warehouse cannot be resolved explicitly;
- client classification is ambiguous and the user cannot confirm it;
- the query returns statement text or user-level detail that was not expected;
- popularity returns zero rows and the preflight has not been run, or the preflight shows zero eligible statements;
- the catalog scope is broader than the user approved;
- the warehouse would be used for anything other than these read-only queries.
