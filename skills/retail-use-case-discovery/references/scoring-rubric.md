# Scoring Rubric

Score every candidate on five dimensions from 1 to 5. Weights and the blend live in [`scoring-weights.json`](../assets/scoring-weights.json), so the rubric and the scorer stay in step. Change weights in that file, not here, and record the change.

## Scales

| Dimension | Group | Weight | 1 means | 5 means |
|---|---|---:|---|---|
| `value` | value | 1.00 within group | Little effect on a committed KPI. | Moves a committed KPI materially within two budget cycles. |
| `data_readiness` | feasibility | 0.35 | The data is missing, unowned, or unreachable. | Governed, documented, owned, and reachable by the users who need it. |
| `effort` | feasibility | 0.25 | Large build, many integrations, heavy change management. | Small build on existing platform and people. |
| `time_to_first_result` | feasibility | 0.20 | Months before a validated result. | A validated result within weeks. |
| `risk` | feasibility | 0.20 | Serious regulatory, privacy, safety, or reputational exposure. | Low exposure, or exposure already controlled. Higher means lower risk. |

The priority is `0.6 x value + 0.4 x feasibility`, where feasibility is the weighted mean of the four feasibility dimensions. Both blends are data in the weights file.

## Anchors for value

- **5.** Changes a KPI the business already reports and funds, such as comp sales, labor percent, food cost, or cents-per-gallon margin. The owner has said they would act on it.
- **4.** Clear benefit to a named team's decisions, with a KPI attached, but not a top-line committed target.
- **3.** Useful insight or efficiency with a plausible KPI, but no named owner yet.
- **2.** Convenience or reporting improvement without a decision it changes.
- **1.** Interesting, but no decision or KPI depends on it.

## Anchors for data readiness

- **5.** Governed tables for every required domain, documented, with an owner, and in regular use.
- **4.** Required data exists and is owned. Minor gaps in documentation or history.
- **3.** Data exists for most domains. One domain needs a feed, a mapping, or a cleanup.
- **2.** Data must be sourced from a system not yet connected, or from documents, or it needs a new contract.
- **1.** No reliable source. The data would have to be collected first.

## Anchors for effort

- **5.** Configuration or a dashboard on existing governed data.
- **4.** A small pipeline or metric view on existing data.
- **3.** A new feed through an existing ingestion pattern plus a model or dashboard.
- **2.** Several new feeds, a model in production, and change management across stores.
- **1.** New platform capability, large integration programme, or a change to store operations.

## Anchors for time to first result

- **5.** Days. A validated result can be reviewed with the owner this month.
- **4.** Weeks, using data already in the lakehouse.
- **3.** One to two months, including one feed or one review cycle.
- **2.** A quarter, because a foundation must land first.
- **1.** Longer than two quarters, or dependent on an unscheduled external release.

## Anchors for risk

Higher means lower risk. A score of 2 or lower triggers a compliance review gate in the scorer.

- **5.** Internal analytics with no personal, financial-control, or regulated data.
- **4.** Operational data with aggregated outputs and no personal data in use.
- **3.** Personal or partner data handled under existing controls, with a named owner.
- **2.** Regulated domain (labor, age, tax, privacy, food safety) or sensitive personal data. Needs an owner and a rules source before use.
- **1.** Automated decisions on regulated matters, or data-sharing that a counsel or regulator has not reviewed.

Risk is a gate as well as a score. A candidate at or below the gate is flagged for review even when its priority is high. Review does not change the ranking.

## Score basis

Record how each score was reached:

- `interview`: judgment from the room, with no workspace evidence.
- `evidence`: scores anchored on discovery results, such as popularity or inventory coverage.
- `mixed`: some dimensions from evidence, others from interview.

Interview scores are drafts. Do not present an interview-only ranking as a finding about the organization's data.

## Foundation-first ordering

When `ordering.foundation_first` is true, all foundation candidates rank above all use cases. Within each tier, higher priority ranks first. Any in-set dependency is placed before the candidate that needs it, even when that dependency has a lower priority. A dependency cycle is an error, not a warning.

Foundation-first is a deliberate choice. A foundation with low direct value still ranks first because the use cases behind it depend on it. If that is not what the room wants, set `foundation_first` to false in the weights file and record why.

## Quadrant reading

The Mermaid quadrant places each candidate with feasibility on the x-axis and value on the y-axis.

- **Top right, Do next.** High value and feasible now.
- **Top left, Build foundations then pursue.** High value but hard. Usually needs a foundation first.
- **Bottom left, Deprioritize.** Low value and hard.
- **Bottom right, Fill-ins.** Easy but low value. Take them when capacity is free.

Read the quadrant for shape, not for exact position. Two candidates a few points apart in the same quadrant are not meaningfully different.

## Calibration

- Score a known benchmark first, such as a use case the room has already delivered, and check the room's agreement before scoring new candidates.
- If every candidate scores 3 on a dimension, the dimension is not doing its job. Ask for the difference between the best and worst candidate.
- Re-score after the first evidence pass. Record which scores changed and why.

## Candidates file

The scorer reads a JSON file shaped like [`candidates.example.json`](../assets/candidates.example.json):

```json
{
  "candidates": [
    {
      "id": "fuel_margin_bridge",
      "title": "Fuel cents-per-gallon margin bridge",
      "is_foundation": false,
      "segment": "c-store",
      "score_basis": "mixed",
      "depends_on": ["source_ingestion_foundation"],
      "scores": {"value": 5, "data_readiness": 3, "effort": 4, "time_to_first_result": 4, "risk": 4}
    }
  ]
}
```

Rules: `id` is snake_case and unique. `segment` is `qsr`, `c-store`, or `both`. `depends_on` lists candidate IDs. Every dimension in the weights file is required, and each score is an integer from 1 to 5.
