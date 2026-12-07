# Governance And Operations

Read this reference before persisting discovery results, creating an Agent, granting access, or scheduling a refresh.

## Query Privacy

SQL text may contain emails, loyalty identifiers, account numbers, location IDs, comments, or other sensitive literals. Keep raw query text inside Databricks under restricted access. Return only normalized shapes and aggregate evidence to the agent. Do not log raw statements, include them in proposal files, or send them to an external model.

If discovery tables are approved, place them in a restricted schema, set a retention period, and separate:

- aggregate candidate evidence safe for proposal review;
- restricted statement IDs and normalized shapes;
- raw query text, which should normally remain in the system table rather than be copied.

## Fair Use

Explain that the analysis is for improving self-service analytics. Report patterns by approved team or group, never rankings of named users. Do not infer performance, productivity, or intent from query counts.

## Audience Access

Genie does not grant access to underlying data, but examples can expose object names and business logic. Before creation:

- verify the audience group can `SELECT` every source;
- verify row filters, masks, and ABAC policies behave as expected for a representative audience identity;
- exclude columns whose presence would reveal sensitive data or implementation details;
- do not grant source privileges as a side effect of creating the Agent.

If access is incomplete, present the gap and stop. Do not broaden permissions automatically.

## Existing Agents

Inventory current Agents through the supported API or CLI. Use `system.access.audit` events for the `aibiGenie` service and Genie-linked query history to measure actual use. Avoid duplicate Agents that fragment feedback and definitions.

An update proposal must preserve existing owner-authored content unless the owner approves its replacement. Produce a field-level diff for sources, instructions, examples, snippets, questions, benchmarks, permissions, title, and description.

## Persistence And Scheduling

Read-only discovery is the default. Persisting a `genie_discovery` schema is a separate approved mutation. If approved, store run parameters and evidence timestamps so results can be diffed.

A recurring job may:

- refresh aggregate demand evidence;
- identify new or stale query shapes;
- detect removed or renamed sources;
- draft a proposed Agent diff;
- alert an owner that review is needed.

It may not automatically add sources, certify SQL, change permissions, rewrite instructions, or deploy updates.

## Adoption Review

After two to four weeks, report:

- distinct group-level users and conversation counts;
- benchmark and feedback trends;
- unanswered or low-confidence question themes;
- manual ad hoc query volume on covered tables before and after rollout;
- stale examples or source drift;
- any permission or masking failures.

A drop in manual query count is not automatically success; corroborate it with Agent use, answer quality, and user feedback.

## Stop Conditions

Stop and request direction when:

- query text contains unnormalized sensitive literals outside the restricted query;
- client classification is ambiguous;
- source access differs across the proposed audience;
- a metric or join lacks an approved definition;
- an existing Agent owner has not approved a proposed overwrite;
- benchmark SQL fails or returns materially different results;
- deployment would create more Agents, grants, or schedules than were approved.
