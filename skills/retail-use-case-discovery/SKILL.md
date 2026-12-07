---
name: retail-use-case-discovery
description: >-
  Brainstorm QSR and c-store data use cases from the user's data estate, then rank them on value and feasibility with a prioritization matrix. Use interview intake, optional read-only Unity Catalog and usage evidence, a public use-case library, and foundation-first ordering. For Genie space design use genie-space-from-usage; for metadata descriptions use generate-metadata.
metadata:
  category: Use case discovery
  summary: "Brainstorm retail use cases from real data evidence, then rank them on value and feasibility."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Retail Use Case Discovery

## Overview

Help a restaurant or fuel and convenience team choose its next data and AI use cases. Start from the business goals, check what the organization's Unity Catalog and usage history already support, draw candidates from a public use-case library, and score them on value, data readiness, effort, time to first result, and risk. Foundation work ranks first, so the dependencies behind high-value use cases are not skipped.

This workflow is proposal-first. It produces a ranked list and a one-page brief. It does not create dashboards, Genie spaces, grants, pipelines, schedules, or metadata changes. Those are separate approved actions handled by the skills the brief points to.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Read query statement text, table row values, or user names and emails during evidence discovery. Use counts and table or domain metadata only.
- Present a score or a rank without showing the weights and the score basis used.
- Rank or name individual people by query or Genie activity.
- Report a zero popularity result as "no usage" before the preflight query has been run.
- Put customer names, internal IDs, workspace hosts, or secret names into the library, the candidates file, or the brief.
- Run a statement other than the read-only discovery queries, or widen the catalog or lookback beyond what the user approved.
- Create, grant, or deploy a dashboard, Genie space, or pipeline for a candidate in the same turn as its ranking.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## When to Use

Use this skill when the user asks to:

- brainstorm where data or AI could help a QSR brand or a fuel and convenience retailer;
- choose or prioritize use cases, pilots, or the next data roadmap;
- score candidate ideas on value and feasibility;
- check which candidate use cases the existing data already supports;
- turn a discovery session into a brief for leadership or the account team.

Do not use this skill to design a Genie space from query history, which is [`genie-space-from-usage`](../genie-space-from-usage/SKILL.md). Do not write or apply metadata descriptions, which is [`generate-metadata`](../generate-metadata/SKILL.md). Do not import internal roadmaps, customer material, or another organization's priorities into the library.

## Prerequisites

Collect or resolve:

- the segment: `qsr`, `c-store`, or `both`;
- the business goals and the pain behind them, in the room's own words;
- who is in the discussion and who will own the outcome, by role;
- constraints on budget, timeline, regulatory exposure, and team skills;
- for evidence mode only: an explicit Databricks profile, a SQL warehouse, a catalog to inspect, and a lookback window.

Resolve one explicit profile before any workspace CLI call and pass `--profile <name>`. Prefer `dbx auth profile` from `@dbx-tools/cli`, or a repository-configured ignored `.env` key. If the sources do not produce one unambiguous profile, ask the user to choose. Never silently use the Databricks CLI default.

Evidence mode is optional. With no workspace access, run interview-only mode and label every score as an interview score.

## Quick Start

1. Ask the intake questions in [facilitation guide](references/facilitation-guide.md) in one message. Accept partial answers.
2. Choose the mode: interview-only, evidence-assisted, or hybrid.
3. In evidence mode, run the read-only queries in [evidence discovery](references/evidence-discovery.md), one at a time, bound to the agreed catalog and lookback. Run the popularity preflight before reading popularity.
4. Filter [`assets/use-case-library.json`](assets/use-case-library.json) by segment and goal. Offer 8 to 12 candidates, add foundations they depend on, and record custom ideas with a `custom` note.
5. Score each candidate on the five dimensions in [scoring rubric](references/scoring-rubric.md), with one sentence of rationale per score.
6. Write a candidates file in the shape of [`assets/candidates.example.json`](assets/candidates.example.json), then run the scorer. Read the flags before the rank order.
7. Present the ranked table, the Mermaid quadrant, and the one-page brief from [`assets/brief-template.md`](assets/brief-template.md) inline.
8. Stop for the user's decision on each candidate. Route any approved build to the skill that owns it.

## Workflow

### 1. Intake and mode

Confirm the segment, goals, room, constraints, and evidence access. Do not interrogate. If the user wants a fast first pass, go straight to candidates and mark the scores as draft.

### 2. Evidence (optional, read-only)

Run only the queries that answer a question the room has asked:

- [`discover_uc_inventory.sql`](scripts/discover_uc_inventory.sql) for what exists and how well it is documented;
- [`discover_data_domain_coverage.sql`](scripts/discover_data_domain_coverage.sql) to map data domains to tables;
- [`discover_table_popularity.sql`](scripts/discover_table_popularity.sql) for demand from SQL editor, notebook, and BI use;
- [`discover_genie_use.sql`](scripts/discover_genie_use.sql) for existing Genie coverage;
- [`discover_popularity_preflight.sql`](scripts/discover_popularity_preflight.sql) to check the popularity filters. Run it whenever popularity returns zero rows.

Every query returns counts or metadata. None reads row data or statement text. Report team- or domain-level results only.

Report an empty popularity result as **no rows returned** unless the preflight shows catalog usage is absent. Only then report **no usage of this catalog in the lookback window**. Never let a filter problem read as "nobody uses this data". The full mapping is in the evidence reference.

### 3. Brainstorm from the library

Draw candidates from the library by domain and segment. Keep the library's problem statements as starting points and rewrite them in the room's terms. Treat a library entry as a candidate, not as scope. Custom ideas are allowed, but they must come from the room, not from internal material.

### 4. Map foundations

For each candidate, check `depends_on_use_cases` and `foundation_dependencies`. A missing foundation becomes its own candidate with `is_foundation: true`. Mark each `skill` and `catalog_skill` reference as implemented or planned, because planned skills are not yet available in this repository.

### 5. Score

Score each candidate from 1 to 5 on value, data readiness, effort, time to first result, and risk. Record the score basis. Use the rubric's anchors, not the room's enthusiasm. When the room disagrees by more than one point, record both views and use the lower score until evidence settles it.

### 6. Rank

Write the candidates file and run:

```bash
python3 skills/retail-use-case-discovery/scripts/score_candidates.py \
  path/to/candidates.json
```

Add `--format json` when another tool needs the ranking. The scorer orders foundations first, places each in-set dependency before its dependents, and flags candidates at or below the compliance review gate. A dependency cycle or an out-of-range score is an error. Fix the input rather than editing the output.

Paths in this section are relative to the repository root. In an installed copy of this skill, which contains only the skill folder, run the same scripts as `scripts/score_candidates.py`. The library validator then skips planned-skill checks and prints a warning.

### 7. Review and brief

Show the ranked table, the Mermaid quadrant, and the brief. Keep the brief to one page. Name an owner and a date for each pursue or prepare decision.

### 8. Approval gate

Stop after the brief. Ask which candidates to pursue, prepare, hold, or drop. Approval of a candidate does not authorize workspace creation. Route each approved item to its owning skill, and ask for explicit approval there.

Validate the library whenever it changes:

```bash
python3 skills/retail-use-case-discovery/scripts/validate_use_case_library.py
```

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `segment` | yes | `qsr`, `c-store`, or `both`. Filters library entries and candidate segment. |
| `goals` | yes | Two or three outcomes and the pain behind each. |
| `mode` | yes | `interview-only`, `evidence-assisted`, or `hybrid`. |
| `profile` | evidence mode | Explicit Databricks profile for every workspace call. |
| `warehouse_id` | evidence mode | SQL warehouse for read-only queries. |
| `catalog` | evidence mode | One catalog to inspect. |
| `lookback_days` | evidence mode | Default 90. |
| `interactive_client_regex` / `bi_client_regex` | evidence mode | Confirmed client patterns for popularity. |
| `candidates` | scoring | Candidates JSON with scores, basis, and dependencies. |
| `weights` | optional | Scoring weights file. Defaults to `assets/scoring-weights.json`. |

## Expected Outputs

- a short intake summary and the mode used;
- evidence status per candidate, when evidence mode ran;
- a candidate list with library IDs, custom IDs, and foundation items;
- the scorer's ranked table, with flags;
- a Mermaid quadrant chart;
- a one-page brief with foundation sequence, gaps, risks, and next 30 days;
- an open-questions list for the room.

## Guardrails

- Use the library as public-concept seed data only. Do not add customer names, customer facts, internal IDs, scores, counts, internal framework wording, or internal project names.
- Do not add workspace hosts, resource IDs, or secret names to any artifact.
- Do not create, grant, deploy, schedule, or write metadata without explicit approval for that exact action.
- Run discovery queries read-only, with an explicit profile and a bounded catalog and lookback. Never read statement text or row data.
- Report popularity by table, domain, or team. Never rank named people by query activity.
- Label interview scores as interview scores. Do not present a draft ranking as a finding about the organization's data.
- Treat every compliance-sensitive candidate (labor, age-restricted sales, tax, privacy, food safety, card data) as decision support. Name an owner and a rules source, and leave legal, tax, and certification decisions to counsel and the relevant authority.
- Do not coordinate, share, or automate pricing with competitors. Fuel and menu pricing recommendations go to a human.
- Foundation-first ordering is a policy choice. Record any change to it in the weights file and the brief.

## References

- [Facilitation guide](references/facilitation-guide.md)
- [Evidence discovery](references/evidence-discovery.md)
- [Scoring rubric](references/scoring-rubric.md)
- [Use-case library](assets/use-case-library.json)
- [Scoring weights](assets/scoring-weights.json)
- [Brief template](assets/brief-template.md)
