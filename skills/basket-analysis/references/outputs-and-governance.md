# Outputs and governance

Read this before creating tables, a metric view, a dashboard, or Genie trusted assets. Every creation step needs explicit approval for the exact object, grants, and schedule.

## Gold tables

Publish these tables from the approved contract. Names are suggestions; keep the contract's `gold_schema`.

| Table | Grain | Key columns | Notes |
|---|---|---|---|
| `basket_contract_version` | one row per contract version | contract version, approver, approval time, thresholds | Ties every output to its rules |
| `basket_item_metrics` | segment value, item, period | baskets with item, penetration, cell N | Penetration with denominators |
| `basket_attach_metrics` | segment value, trigger item, attached item, period | baskets with trigger, attached, attach rate | Directional attach with denominators |
| `basket_pair_metrics` | segment value, item A, item B, period | pair counts, support, confidence both ways, lift, leverage, stability flag, Simpson flag | Only pairs above the floors |
| `basket_visit_matrix` | segment value, period | visits, fuel-only, fuel-plus-inside, inside-only, neither, attach rate, average values | Fuel matrix for c-store |
| `basket_combo_matrix` | segment value, period | visits, combo and a-la-carte counts, add-on attach | QSR combo view |
| `basket_statistics_log` | run | thresholds, correction method, family size, cells suppressed | Shows what was excluded and why |

Rules for the tables:

- Suppress any count below the published minimum cell size. A suppressed cell keeps its key and returns NULL counts, rates, and values with `suppressed = true`. It is never dropped silently and never shown as zero.
- A suppressed pair is never listed by item name, even with NULL metrics. `pair_counts.sql` reports only the number of suppressed pairs, on a summary row.
- Store numerator and denominator beside every rate.
- Do not store raw POS line text, customer identifiers, card or account fields, or member-level baskets.
- Keep synthetic runs in a separate schema, with `synthetic_flag = true` on every row. Never union them with production tables.
- Version every table by contract version and run timestamp. Keep the previous run so a reviewer can compare.

## Metric view

A metric view defines measures once so that dashboards and Genie agree on the definitions. Databricks documents the creation syntax as `CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML AS $$ ... $$`, with a YAML body that names a `source`, `dimensions`, and `measures`. The verified minimal form uses `version: 1.1`. Metric views need Databricks Runtime 16.4 or later; the documentation example uses 17.3. Check the runtime and the feature list on the target workspace before creating one.

Example for basket attach, built on the gold attach table. Names are placeholders:

```sql
CREATE OR REPLACE VIEW <catalog>.<gold_schema>.basket_attach_mv WITH METRICS LANGUAGE YAML AS
$$
version: 1.1
source: <catalog>.<gold_schema>.basket_attach_metrics
dimensions:
  - name: Segment value
    expr: source.segment_value
  - name: Trigger item
    expr: source.trigger_item_id
  - name: Attached item
    expr: source.attached_item_id
measures:
  - name: Attach rate
    expr: SUM(source.baskets_with_trigger_and_item) * 1.0 / NULLIF(SUM(source.baskets_with_trigger), 0)
  - name: Baskets with trigger
    expr: SUM(source.baskets_with_trigger)
$$
```

Rules for the metric view:

- Measures aggregate counts and recompute rates from numerators and denominators. Do not average rates across cells.
- Name measures in plain business terms, and put the denominator in the name or the comment ("Attach rate, per trigger basket").
- Do not expose raw line tables through the metric view.
- Grant `SELECT` on the source and the metric view only to the approved audience. Confirm the grant model for metric views on the target workspace before granting.
- Creation, grants, and runtime changes are approval-gated.

## AI/BI dashboard spec

Build the dashboard from the gold tables. Verified dataset types are tables, views, and custom queries. Whether a metric view can be used directly as a dataset should be confirmed on the target release before the spec depends on it.

Suggested pages (headings only; the dashboard owner chooses the layout):

1. **Basket overview:** baskets, average basket value, items per basket, trend by period, with the cell size and threshold shown.
2. **Attach matrix (c-store):** fuel-only, fuel-plus-inside, inside-only, and neither, with attach rate by cohort and daypart. Filter by approved cut only.
3. **Combo and add-on (QSR):** combo penetration, a-la-carte components, add-on attach by item family and channel.
4. **Pair ranking:** pairs above the floors, sorted by lift, with count, support, confidence, the stability flag, and the Simpson flag visible in the table. Show unstable and flagged pairs in a separate, clearly labeled view.
5. **Statistics and data quality:** contract version, thresholds, suppressed cells, split-visit share, exclusions applied.

Dashboard rules:

- Every chart shows its denominator in the tooltip or caption.
- Unstable and Simpson-flagged pairs are never the default sort.
- No member-level filter. Loyalty appears only as the aggregate status cut.
- Share the dashboard with the approved audience only; publishing and sharing are approval-gated.

## Genie trusted assets

Genie answers questions over governed data. Verified guidance from the Genie documentation: SQL example queries are the main trusted-asset type, accepted queries appear in the agent's SQL queries context, and an agent can include up to 50 tables, views, or metric views as sources. Genie uses only attached sources. The Genie documentation fetched for this skill did not describe benchmarks; use the benchmark workflow from the `genie-space-from-usage` skill and confirm the current benchmark feature on the target release.

Recommended setup for a basket space:

- attach the metric view and the gold attach and pair tables, not the line table;
- add example SQL for the common questions: attach rate for a trigger item by cohort, the top pairs by lift with counts, fuel-plus-inside share by daypart, combo penetration by channel;
- add instructions that state the thresholds, the stability rule, and that lift is observational;
- test questions that should be refused or answered with a caveat, for example a request for a member's basket or a request for a price recommendation.

Creation of the space, grants, and any change to its sources or examples are approval-gated.

## Recommendations register

Recommendations are not outputs of the warehouse. Keep them in a register, owned by a human, with:

- the hypothesis, written as a testable claim;
- the evidence (counts, lift, stability, Simpson check, correction family);
- the alternative explanations considered (mix, promotion, price, stock-out);
- the controlled test that would confirm or reject it, with the metric, sample, and stop rule;
- the owner, review date, and decision record.

The skill does not change prices, menu boards, bundles, promotions, or supplier orders. A recommendation moves forward only after the owner approves it and a test is designed.

## Retention and deletion

- Basket gold tables are aggregate. Retention follows the approved policy for the source and for the gold layer.
- Synthetic samples are deleted or kept only in the sample schema.
- A change to a source's retention or rights terms reruns the affected gold tables or removes them.
- Contract versions and approval records are kept for the audit period.

## Approval gates

Explicit approval is required before:

- creating or altering a gold table, metric view, dashboard, or Genie space;
- granting access or sharing a dashboard;
- scheduling a recurring run;
- using a new source or a new cut;
- publishing any ranked pair list outside the analysis team.
