---
name: voice-of-guest
description: >-
  Build governed voice-of-guest analytics from reviews, surveys, care tickets, and social posts by normalizing feedback, classifying topic, sentiment, and severity, linking results to store-day operations, and tracking closed-loop actions. Use external-ingestion when source feeds are not yet available, and generate clearly labeled synthetic samples when approved source data is unavailable.
metadata:
  category: Guest and marketing
  summary: "Classify guest feedback, connect it to operations, and track response actions."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Voice of Guest

## Overview

Build a governed pipeline that turns guest feedback into reviewable topics, sentiment, severity, emerging themes, operational context, and closed-loop actions. Preserve the original source evidence in a restricted layer, publish masked or minimized text for broader analysis, and keep every AI-derived field reproducible through taxonomy, function, instruction, and processing versions.

Do not treat an AI classification as a guest fact, a root-cause determination, or authorization for an external response. Use classifications to prioritize human review and analysis.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Publish, post, or send a reply to a review, survey, care ticket, or social post. An AI draft may be queued for a person to approve, nothing more.
- Use feedback to discipline, rank, score, or single out an individual employee.
- Identify, re-identify, or link an anonymous guest from feedback text, a similarity match, or a joined identifier.
- Treat an AI label as a fact, a confirmed topic, a root cause, or a reason to act on a named person.
- Infer a protected or sensitive attribute from guest text.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## When to Use

Use this skill when the user needs to:

- combine reviews, surveys, guest-care tickets, and approved social posts;
- classify feedback by topic, sentiment, severity, or service-recovery need;
- identify emerging themes or find semantically similar feedback;
- link feedback patterns to location-day or location-shift operational metrics;
- measure response ownership, resolution time, and closed-loop completion;
- prepare governed feedback tables for dashboards, Metric Views, or a curated Genie Agent;
- create a demonstration when approved source samples are unavailable.

Do not use this skill to scrape sites, infer protected characteristics, identify anonymous guests, automate public replies, or evaluate individual employees from unverified feedback.

## Prerequisites

Collect or resolve:

- the source tables or source documentation and approved access method;
- data rights, retention, deletion, consent, and response-use restrictions;
- source identifiers, location mapping, timestamps, timezone, channel, rating scale, language, and update/delete semantics;
- approved topic taxonomy, severity definitions, escalation rules, and taxonomy owner;
- target Databricks profile, catalog, schema, compute, owners, readers, and classification;
- approved operational metrics and join grain, normally location plus business date or shift;
- action owners, service-level targets, and allowed closed-loop statuses;
- a labeled evaluation set or approval to generate synthetic samples.

Resolve the Databricks profile before every workspace CLI operation and pass `--profile <name>`. Do not silently use the CLI default.

## Source routing

If governed source tables already exist, profile and reuse them. Do not rebuild ingestion merely because the downstream model differs.

If reviews, surveys, care tickets, social posts, or location crosswalks must be collected from an API, managed connector, file delivery, webhook, or unstructured source, use [external-ingestion](../external-ingestion/SKILL.md). That skill owns source contracts, credentials, rights checks, raw landing, deduplication, deletion handling, and ingestion reliability. Voice of Guest begins from its approved normalized outputs.

If source samples are unavailable, do not invent customer records or copy restricted provider examples. For a local smoke test of at most 10,000 feedback rows, use `scripts/generate_sample_feedback.py`. For workspace-scale sample data, use the `databricks-synthetic-data-gen` skill with Spark and Faker after the user approves the catalog, schema, table plan, and write. Keep synthetic data in a separate schema or clearly marked tables and set `is_synthetic = true` on every generated record.

## Quick Start

1. Confirm source availability, rights, privacy boundaries, taxonomy owner, operations join grain, and action workflow.
2. Route missing source feeds through `external-ingestion`; otherwise profile the existing tables.
3. Draft and validate the taxonomy:

   ```bash
   python3 skills/voice-of-guest/scripts/validate_taxonomy.py \
     path/to/voice-of-guest-taxonomy.json --allow-draft
   ```

4. Propose the canonical feedback, enrichment, daily aggregate, and closed-loop action schemas using [references/canonical-model.md](references/canonical-model.md).
5. If real samples are unavailable, generate labeled synthetic feedback and store-day operations:

   ```bash
   python3 skills/voice-of-guest/scripts/generate_sample_feedback.py \
     --output-dir /tmp/voice-of-guest-samples --rows 2000 --seed 42
   ```

   The output is local JSONL. Spark on serverless compute cannot read a local `/tmp` file. Load it by parsing the JSONL in Python, building a DataFrame from the parsed rows, and writing the approved table. Confirm `is_synthetic = true` on every row after the write. Do not write to a workspace table without approval.

6. Evaluate deterministic normalization and AI enrichment on a bounded sample before full processing.
7. Materialize enriched results once, reconcile them to the inputs, and link only through approved operational keys.
8. Obtain approval before workspace writes, deployments, Vector Search creation, Genie creation, grants, or scheduled processing.

## Workflow

### 1. Profile and normalize the sources

Profile each source separately before unioning it. Record its grain, stable identifier, rating scale, timestamps, language, edit/delete behavior, location key, guest identifiers, and text fields. Preserve source-specific values beside canonical values.

Normalize into one feedback envelope only after defining each field's semantics. Keep source events append-only and derive current state downstream. Deduplicate by stable source record ID before considering text similarity. Similar text can identify review candidates but must not erase distinct guest experiences.

Read [references/canonical-model.md](references/canonical-model.md) before proposing schemas or joins.

### 2. Protect guest and employee data

Keep original feedback text and direct identifiers in a restricted table. Publish a separate analysis text field that removes fields the approved use does not require and masks person, email, phone, address, payment, and account identifiers when present.

Use Unity Catalog grants, row filters, column masks, or governed views as the access-control boundary. `ai_mask` may help redact text, but it is not an access-control substitute. Retain source deletion and correction lineage so downstream enriched and search indexes can be updated or removed.

Do not derive demographic, health, disability, immigration, union, or other sensitive attributes from feedback. Do not expose guest text or author identifiers in broad dashboards or Genie sources unless explicitly approved.

### 3. Approve the taxonomy and severity policy

Start from [assets/taxonomy.template.json](assets/taxonomy.template.json). Define:

- stable topic IDs with descriptions and optional subtopics;
- sentiment labels supported by the selected function;
- severity levels with concrete evidence criteria;
- escalation rules, owners, and review service levels;
- which fields are deterministic, AI-derived, human-reviewed, or source-supplied.

Keep topics meaningful for action. Avoid overlapping labels such as `service`, `bad_service`, and `staff_issue` without clear boundaries. Version taxonomy changes and never reinterpret historical classifications silently.

### 4. Enrich feedback once and persist it

Use the `databricks-ai-functions` skill for AI Function syntax and runtime requirements. Prefer task-specific functions:

- `ai_analyze_sentiment` for `positive`, `negative`, `neutral`, or `mixed` sentiment;
- `ai_classify` with label descriptions and `multilabel = true` for the approved topic set;
- a separate `ai_classify` call for the small, mutually exclusive severity set;
- `ai_extract` version 2.1 with citations and confidence scores only when structured evidence such as mentioned item, requested resolution, or safety indicator is required;
- `ai_mask` for analysis-text redaction when deterministic masking is insufficient.

Run AI Functions once per unique text hash, taxonomy version, instruction version, and function version. Persist the raw function result, parsed fields, errors, processing timestamp, and versions. Never invoke AI Functions from every dashboard, Genie, or analyst query.

Route null text, function errors, unsupported languages, conflicting labels, safety allegations, legal threats, and critical severity to review. Do not invent per-row confidence for functions that do not return it.

Every AI-derived topic, sentiment, and severity starts with `review_status = 'AI_DERIVED_UNREVIEWED'` (or the approved equivalent). Only a recorded reviewer decision changes that status, and the decision lives in the review history, not in the AI result. Dashboards and Genie sources must label AI-derived topics as AI-derived. Do not present an unreviewed label as a confirmed topic.

Read [references/classification-and-evaluation.md](references/classification-and-evaluation.md) before generating enrichment SQL or approving production use.

### 5. Evaluate before scaling

Create a labeled set stratified by source, channel, language, rating, topic, and severity. Keep a held-out test set. Measure topic precision/recall/F1, multilabel performance, sentiment agreement, severity confusion, critical-event recall, abstention/error rate, and results by source and language.

Set acceptance thresholds with the taxonomy owner. A high overall score cannot hide low recall for food safety, injury, discrimination, fraud, or other critical categories. Review false positives as well as false negatives because escalations carry operational cost.

Start with a bounded sample to estimate token cost and throughput. Scale only after the user approves the observed quality and cost.

### 6. Link feedback to operations

Join feedback to approved operational facts using deterministic location and time keys. Normalize source time to UTC while preserving the source offset and derive the approved local business date or shift.

Prefer governed store-day or store-shift Metric Views for sales, transactions, speed of service, order accuracy, availability, refunds, labor, and equipment incidents. Aggregate feedback before joining when raw comment grain is unnecessary.

Report association, timing, and co-movement. Do not claim that an operational metric caused feedback without an appropriate experiment or causal design. Do not join guest identity to employee identity for performance management.

### 7. Discover emerging themes when needed

Use the `databricks-vector-search` skill only when the user needs semantic search, similar-feedback retrieval, or emerging-theme discovery beyond the approved taxonomy. Index masked analysis text from a Delta table using a stable feedback key and deletion-aware Delta Sync.

Treat clusters and nearest neighbors as discovery evidence. A steward must name, define, test, and version a proposed topic before it enters the production taxonomy. Do not let a vector cluster rewrite historical topic labels automatically.

### 8. Track closed-loop actions

Create an action record only when a human or approved deterministic rule assigns one. Track owner, status, due time, completion time, resolution category, source response reference, and whether guest contact is allowed.

AI severity may prioritize a queue, but it must not automatically publish a response, issue compensation, discipline an employee, close a safety allegation, or mark a case resolved. Preserve the human decision and action history.

### 9. Prepare governed consumption

Publish aggregate measures for feedback volume, negative rate, topic rate, critical count, repeat-theme count, response coverage, time to first action, resolution time, and service-level attainment. Define denominators and time windows explicitly.

If the user requests a curated natural-language interface, use the `databricks-genie-agents` skill. Point Genie at governed aggregates, Metric Views, and approved masked detail tables. Exclude restricted raw text and technical lineage columns unless the audience is authorized. Benchmark questions across topic, source, location, period, operational association, and closed-loop status before granting access.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | yes for workspace work | Explicit Databricks profile. |
| `catalog` / `schema` | yes for workspace work | Governed targets for restricted, enriched, aggregate, and action data. |
| `source_tables` | yes unless ingestion is needed | Approved normalized feedback sources. |
| `taxonomy` | yes | Versioned topics, severity levels, and escalation rules. |
| `location_crosswalk` | yes for operations linkage | Effective-dated source-to-canonical location mapping. |
| `operations_grain` | yes for operations linkage | Approved location-day or location-shift join definition. |
| `evaluation_set` | yes before production AI enrichment | Labeled real or synthetic test cases with held-out examples. |
| `retention` | yes | Raw text, masked text, enrichment, action, and index retention. |
| `synthetic_mode` | no | Local generated samples or workspace-scale Spark/Faker generation. |
| `vector_search` | no | Optional semantic search or theme-discovery configuration. |
| `genie_agent` | no | Optional curated analytics interface and benchmark plan. |

## Expected Outputs

- source inventory and an `external-ingestion` handoff for missing feeds;
- approved taxonomy and severity policy;
- restricted canonical feedback and masked analysis tables;
- persisted topic, sentiment, severity, evidence, error, and version fields;
- labeled evaluation set and quality report;
- store-day or store-shift feedback aggregates joined to approved operational metrics;
- closed-loop action and action-history tables;
- optional deletion-aware Vector Search index and theme-review output;
- optional benchmarked Genie Agent over governed sources;
- generated synthetic feedback and operations samples when approved source samples are unavailable;
- runbook for taxonomy changes, reprocessing, deletion, escalation, and model drift.

## Guardrails

- Use only authorized feedback sources and honor source deletion, retention, attribution, and response terms.
- Never scrape, bypass access controls, or reuse restricted provider samples.
- Never infer protected or sensitive attributes from guest text.
- Never identify an anonymous guest or merge records solely by text similarity.
- Keep raw guest text, contact details, and employee allegations restricted.
- Do not automate public responses, compensation, employee discipline, safety closure, or legal conclusions from AI output.
- Do not claim causality from a location-time correlation.
- Keep synthetic records isolated, labeled, and out of production metrics.
- Require explicit approval before workspace writes, deployment, grants, schedules, Vector Search resources, or Genie resources.

## References

- [Canonical model and operational linkage](references/canonical-model.md)
- [Classification and evaluation](references/classification-and-evaluation.md)
- [Taxonomy template](assets/taxonomy.template.json)
- [External ingestion](../external-ingestion/SKILL.md)
