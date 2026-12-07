# Facilitation Guide

Read this before the first question. The goal is a short, honest list of candidates that the room can defend, not a long wish list.

## Intake

Ask these in one message, and accept partial answers. Do not run them as an interview.

1. **Segment.** QSR, c-store, or both. If both, which formats or brands are in scope?
2. **Goals.** The two or three outcomes this year, and the pain behind each one.
3. **Room.** Who is in the discussion, and who will own the result? Note roles, not names.
4. **Constraints.** Budget range, timeline, regulatory exposure, team skills, and platforms already in use.
5. **Known data.** Systems and feeds the team believes exist, and who owns them. Optional.
6. **Evidence access.** None, or a Databricks profile the user supplies for read-only discovery. Do not pick a profile on the user's behalf.

Choose the mode from the answer to question 6:

| Mode | When | What changes |
|---|---|---|
| Interview-only | No workspace access, or the user declines discovery | Scores are interview-based. Every candidate carries `score_basis: interview`. |
| Evidence-assisted | A profile is supplied and the user agrees to read-only discovery | Run the SQL files in [evidence discovery](evidence-discovery.md). Scores can move to `evidence` or `mixed`. |
| Hybrid | Some sources are reachable and others are not | Mark each candidate's evidence status as supported, partial, or missing. |

## Brainstorm from the library

1. Filter [`use-case-library.json`](../assets/use-case-library.json) by segment and by the domains tied to the stated goals.
2. Offer 8 to 12 candidates. Include foundation items when a candidate depends on them.
3. Let the room add custom ideas. Give each a stable snake_case ID with a `custom` note, and do not copy in internal material.
4. Drop duplicates and ideas that serve no stated goal. Say which ones you dropped and why.

Keep the library's problem statements as starting points. Rewrite them in the room's own words when the organization uses different terms.

## Map dependencies

For each candidate, list its `depends_on_use_cases` and its foundation skills. If a foundation is missing and the candidate needs it, add the foundation as its own candidate with `is_foundation: true`. The scorer then places it ahead of its dependents.

## Score in the room

Work through the five dimensions in [scoring rubric](scoring-rubric.md). For each score, ask for one sentence of rationale and write it down. A score without a rationale is not recorded.

Two rules keep the session honest:

- Score the candidate as described, not as the most optimistic version of it.
- When the room disagrees by more than one point, record both views and use the lower score until evidence settles it.

## Read the result

Run the scorer, then read the flags before the rank order.

- `compliance review` means the risk score is at the review gate. Route it to a named owner. Do not promote it on value alone.
- `external <id>` means a dependency is outside this candidate set. Decide whether to add it or accept the risk.
- `foundation` items come first by design. If a foundation looks low-value, ask what it unlocks, then keep it at the top.

## Close the session

End with one decision per candidate: pursue next, prepare the foundation, hold, or drop. Name an owner and a date for each pursue or prepare decision. Then fill the one-page brief.

Do not create workspace resources, grants, dashboards, Genie spaces, or ingestion routes in this session. Those are separate approved actions handled by the skills the brief names.

## Facilitation tone

- Keep questions short and concrete. Ask for one example, not a full inventory.
- Say when a score is a guess. Label interview scores as interview scores.
- Treat stakeholder concerns about privacy, labor, or food safety as scoring inputs, not objections to be argued away.
