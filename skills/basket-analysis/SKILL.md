---
name: basket-analysis
description: >-
  Measure basket composition from POS lines: penetration, attach rate, items per basket, pair lift, and fuel-plus-inside or combo and add-on patterns by site, daypart, channel, and aggregate loyalty status. Use an approved analysis contract, check thresholds and Simpson effects, and send recommendations to a human. For line-level POS modelling use pos-transaction-canonical-model; for guest feedback use voice-of-guest.
metadata:
  category: Revenue, pricing and menu
  summary: "Find which items sell together by site and daypart, and report attach as reviewable evidence."
  version: "0.1.0"
  author: reggie-db
  segments: [qsr, c-store]
---

# Basket Analysis

## Overview

Turn POS line data into governed basket metrics: how often an item appears, how often it appears with another item, how much more often than chance, and how those patterns change by location cohort, daypart, channel, and aggregate loyalty status. For c-store, the core question is whether fuel buyers also buy inside. For QSR, it is whether combos, add-ons, and modifiers attach the way the menu intends.

The skill defines the analysis contract as data first. Then it computes metrics with a warehouse SQL path, or with Spark FP-Growth at scale, and checks small counts, unstable lift, multiple comparisons, and Simpson-style reversals before anything is shown. Results are evidence for a human. Bundles, placement, and promotions are proposals, never automated changes.

## Stop points

Genie Code and other agents must treat these as hard stops. At each one, show what you plan to do, end your turn, and wait for the user to reply with an explicit yes for that specific action. An earlier approval, a general "go ahead", or approval for a different object does not count.

- Creating, replacing, or altering any table, view, volume, function, dashboard, Genie space, job, pipeline, or alert.
- Granting or changing permissions, creating shares or recipients, or writing secrets.
- Writing to agent memory or workspace instructions.
- Showing or saving any aggregate that falls below the approved minimum group or count threshold. Suppress it instead.

Never do these, even when asked:

- Never show, rank, chart, or export any item pair, item, segment, or cell whose count is below a contract floor: 20 baskets for items and pairs, 10 for segment pairs, and the published minimum cell size. A suppressed row carries NULL metrics and `suppressed = true`. Pairs below the floor appear only as a count.
- Never lower a floor or the cell size to show more results. Use a longer date window or more data instead.
- Never profile, list, or rank individual loyalty members, guests, cards, or employees. Never output a member-level or per-customer basket.
- Never set, suggest a number for, or write a price, discount, bundle price, promotion rule, or menu-board placement. Never call a POS, pricing, or menu-board system.
- Never present an observational lift or attach as causal, or as a launch decision, without a controlled-test design and a named human owner.
- Never join basket data to guest feedback, loyalty, or employee records.

If a request would cross one of these lines, say which rule applies, offer the safe alternative, and stop.

## When to Use

Use this skill when the user needs to:

- measure fuel-only vs fuel-plus-inside baskets, pump-to-store conversion, or attach by grade, daypart, or site;
- measure combo vs a-la-carte mix, add-on attach, or modifier attach for QSR items;
- compare basket composition across drive-thru, in-store, pickup, or delivery channels;
- find item pairs with positive or negative association, with support, confidence, and lift;
- prepare governed basket gold tables, a metric view, an AI/BI dashboard, or Genie trusted assets for basket questions;
- evaluate whether a menu, placement, or bundle idea deserves a controlled test.

Do not use this skill to rank or profile individual guests or employees, to build member-level lists, to set or change prices, to automate promotions or menu-board placement, or to infer a causal effect from observational attach alone. Route guest comments to `voice-of-guest` and the line-level model to `pos-transaction-canonical-model`.

## Prerequisites

Collect or resolve:

- the approved POS line source, or the canonical tables from `pos-transaction-canonical-model` (transaction header, line, modifier, discount, tender, location, business date, daypart, channel);
- the item hierarchy (SKU, item, category, menu family) from `menu-item-master-data` or an approved equivalent;
- the basket definition: one transaction, or a visit window that links a pump ticket and an inside ticket;
- exclusion rules for voids, refunds, bags and fees, employee meals, fuel lines, and combo headers;
- approved segment cuts, the location cohort crosswalk, the reporting time zone, and the date window;
- minimum item, pair, and segment counts, the multiple-testing policy, and the minimum published cell size;
- the owner who approves the contract and the audience for each output;
- an explicit Databricks profile, SQL warehouse, catalog, and schema for any workspace work.

Resolve the Databricks profile before every workspace CLI operation and pass `--profile <name>`. Do not silently use the CLI default.

## Minimum input columns

The skill reads one line grain. It works on any table that provides these columns, whether or not it comes from the canonical POS model:

| Column | Meaning |
|---|---|
| `basket_id` | The contract's basket key: the transaction id for transaction baskets, or the visit key for visit windows. `pair_lift.py` reads this column by default. |
| `visit_group_key` | Links split tickets from one visit (optional; needed for fuel-plus-inside) |
| `business_date` | Reporting business date, not the timestamp |
| `item_id` | Item key at the contract item level |
| `line_type` | fuel, food, beverage, merchandise, modifier, combo, fee |
| `is_valid_sale` | False for voids and refunds |
| `is_analysis_line` | True only for lines that count in item pairs |
| `line_amount` | Extended amount for average basket value |
| `segment_value` | One value from an approved cut, or `all` |

Read [basket definition and contract](references/basket-definition-and-contract.md) before mapping a source.

## Quick Start

1. Confirm the source, basket definition, item level, exclusions, cuts, thresholds, and approver.
2. Copy [assets/analysis-contract.template.json](assets/analysis-contract.template.json) into the project and validate it as a draft:

   ```bash
   python3 skills/basket-analysis/scripts/validate_analysis_contract.py \
     path/to/analysis-contract.json --allow-draft
   ```

3. Test the metric logic on a small local sample before touching the workspace:

   ```bash
   python3 skills/basket-analysis/scripts/generate_synthetic_transactions.py \
     --output-dir /tmp/basket-analysis-samples --segment c-store --baskets 3000 --seed 42

   python3 skills/basket-analysis/scripts/pair_lift.py \
     /tmp/basket-analysis-samples/synthetic_basket_lines.csv \
     --segment-col daypart --top 10
   ```

4. Compute warehouse metrics with [pair counts](scripts/pair_counts.sql), [fuel matrix](scripts/basket_matrix.sql), and [penetration and attach](scripts/basket_metrics.sql). Use Spark FP-Growth for large itemset or rule mining; see [implementation](references/fp-growth-and-sql-implementation.md).
5. Review thresholds, lift stability, Simpson flags, and multiple-testing adjustments before reading any ranked result.
6. Validate the approved contract without `--allow-draft`, then present findings and stop for approval before any workspace write.

## Workflow

### 1. Define the basket and the contract

Choose `transaction` when one ticket is the purchase decision. Choose `visit_window` when a fuel purchase and an inside purchase are separate tickets. A visit window links tickets at the same location and business date within a stated number of minutes. State the window and the key, and test how many visits split.

Set the item level before counting. SKU-level pairs are sparse and noisy; menu-family or category pairs are usually the first useful cut. Record the contract in [assets/analysis-contract.template.json](assets/analysis-contract.template.json) shape. Read [basket definition and contract](references/basket-definition-and-contract.md) for the field rules.

### 2. Apply exclusions and profile the lines

Remove voids, refunds, bags and fees, and employee meals before counting. Count each item once per basket. Treat combo headers and fuel lines separately: explode combo components into their own lines and exclude the header from pairs, or the combo is counted twice. Profile line type, item counts, and basket size distribution before any metric.

### 3. Compute basket metrics

Use [metrics and statistics](references/metrics-and-statistics.md) for exact definitions. In short:

- one denominator, N: the valid-sale baskets in the cell, including fuel-only visits. Penetration, pair support, leverage, and lift all divide by N. Every script uses this definition (see [metrics and statistics](references/metrics-and-statistics.md#the-one-denominator));
- penetration: baskets containing the item divided by N;
- attach rate: baskets containing the target item and a trigger item divided by baskets containing the trigger;
- items per basket and average basket value over all N baskets, reported with counts and denominators;
- pair support, confidence in each direction, lift, leverage, and conviction.

Report every rate with its numerator and denominator.

### 4. Choose the computation path

- **Local or review (up to a few million lines):** `scripts/pair_lift.py` reads a CSV and prints ranked pairs, lift stability, and segment checks. It is stdlib only and intended for samples, reviews, and contract checks.
- **Warehouse SQL:** run `scripts/pair_counts.sql`, `scripts/basket_matrix.sql`, and `scripts/basket_metrics.sql` once per segment value. Pass named parameter markers; do not concatenate values.
- **Scale:** use Spark MLlib `FPGrowth` in `pyspark.ml.fpm` on one row per basket with an array of distinct items, then filter rules by lift and count. Verify the target runtime before use.

Keep a sample run that matches the SQL on the same data before scaling.

### 5. Check thresholds and statistics

Apply the floors in the contract: at least 20 baskets per item and per pair, at least 10 per segment pair, and a stated lift-stability count. Mark pairs below the stability count as unstable. Do not rank by lift alone; sort by lift and show count, support, and confidence together.

When many pairs are tested, control false discoveries with Benjamini-Hochberg or an explicit exploratory label. Treat a pair that appears in one segment only as a hypothesis for a controlled test.

### 6. Check segments for Simpson effects

Compute the overall lift and the lift within every approved cut. A sign reversal, where the overall lift is above 1 and a segment's is below 1, or the reverse, means the aggregate is confounded by mix. Do not report the aggregate as the finding until the reversal is explained. `pair_lift.py` sets `simpson_flag` for this case.

### 7. Map results to c-store or QSR patterns

Read [segment patterns](references/segment-patterns.md) for the fuel-only vs fuel-plus-inside matrix, pay-at-pump and inside tender, grade and daypart attach, combo and add-on attach, and channel differences.

### 8. Prepare governed outputs and dashboards

Publish gold tables, a metric view, and a dashboard spec as described in [outputs and governance](references/outputs-and-governance.md). Suppress cells below the published minimum. Keep member-level data out of every output; loyalty appears only as an aggregate segment.

### 9. Hand recommendations to a human

A recommendation such as a bundle, placement change, or promotion is a hypothesis with evidence: counts, lift, stability, Simpson check, and the controlled test that would confirm it. Name an owner and a review date. Do not write prices, menu-board changes, or promotion rules from this skill.

## Key Parameters

| Parameter | Required | Meaning |
|---|---:|---|
| `profile` | yes for workspace work | Explicit Databricks profile. |
| `catalog` / `schema` | yes for workspace work | Governed targets for basket gold tables. |
| `line_table` | yes | Source view with the minimum input columns. |
| `basket.definition` | yes | `transaction` or `visit_window`, with the key and window. |
| `item_level` | yes | `sku`, `item`, `category`, or `menu_family`. |
| `exclusions` | yes | Voids, refunds, fees, employee meals, fuel handling, and combo headers. |
| `segment_cuts` | yes | Approved cuts, with loyalty as aggregate status only. |
| `thresholds` | yes | Minimum item, pair, segment, and lift-stability counts. |
| `date_window` | yes | Start, end, and reporting time zone. |
| `statistics` | yes | Multiple-testing policy and Simpson check. |
| `privacy` | yes | Minimum published cell size and member-level output flag. |
| `recommendation_policy` | yes | Human review required; no automated pricing or placement. |

## Expected Outputs

- a validated analysis contract with an approver and version;
- item penetration, attach-rate, items-per-basket, and average-basket-value tables with denominators;
- a fuel-only vs fuel-plus-inside matrix by approved cut;
- ranked pairs with support, confidence in both directions, lift, leverage, stability flags, and Simpson flags;
- a statistics note listing thresholds, correction method, and excluded cells;
- a metric view and an AI/BI dashboard spec built from the gold tables;
- optional Genie trusted assets (example SQL and metric views) with a benchmark plan;
- a recommendation register for human review, with each hypothesis linked to a controlled test.

## Guardrails

- Use only approved POS sources and honor retention and rights terms. Synthetic samples are labeled `synthetic_flag = true` and kept separate from production metrics.
- Do not produce member-level outputs, member lists, or per-customer baskets. Loyalty appears only as an aggregate segment at or above the published cell size.
- Do not infer identity or sensitive attributes from baskets. Do not join basket data to guest feedback or employee records without an approved key and review.
- Do not treat observational attach or lift as causal. Recommendations need a controlled test, such as matched-store or split-period, before rollout.
- Do not automate prices, promotions, bundles, menu-board placement, or supplier orders from this analysis. Pricing decisions go to a human owner.
- Report counts, the shared denominator N, thresholds, and exclusions with every rate. Suppress cells below the minimum as NULL metrics with `suppressed = true`. A suppressed cell is never dropped silently and never shown as zero.
- Lift below the stability count and pairs flagged by the Simpson check are not headline findings.
- Require explicit approval before workspace writes, deployment, grants, schedules, metric views, dashboards, or Genie resources.

## References

- [Basket definition and contract](references/basket-definition-and-contract.md)
- [Metrics and statistics](references/metrics-and-statistics.md)
- [FP-Growth and SQL implementation](references/fp-growth-and-sql-implementation.md)
- [Segment patterns for c-store and QSR](references/segment-patterns.md)
- [Outputs and governance](references/outputs-and-governance.md)
- [Analysis contract template](assets/analysis-contract.template.json)
- [Pair lift calculator](scripts/pair_lift.py)
- [Contract validator](scripts/validate_analysis_contract.py)
- [Synthetic basket line generator](scripts/generate_synthetic_transactions.py)
- [Pair counts SQL](scripts/pair_counts.sql)
- [Fuel matrix SQL](scripts/basket_matrix.sql)
- [Penetration and attach SQL](scripts/basket_metrics.sql)
- Sibling skills (planned, not linked until present): `pos-transaction-canonical-model` for the line grain and `menu-item-master-data` for the item hierarchy.
