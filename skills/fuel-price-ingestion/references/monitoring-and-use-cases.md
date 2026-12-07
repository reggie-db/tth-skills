# Monitoring and use cases

Read this after the canonical model is approved. The use cases below all run on governed `fuel_price_current` and `fuel_price_observation` outputs. Each output is decision support for an authorized employee. Nothing here sets, posts, or recommends a price on its own.

## Use cases

### 1. Market trend context against the PADD benchmark

**Question.** How does the licensed survey's regular-grade median for a PADD compare with the public EIA weekly PADD series for the same week?

**Inputs.** Licensed survey rows (`price_type = retail_survey_average`), public benchmark rows (`price_type = retail_survey_average`, `source_slug` = the EIA-backed feed), aligned on PADD and period.

**Output.** A PADD by week table with both values, the difference, and the number of stations behind the licensed median. Show the delta as context, not as a finding.

**Caveats to show with the output.**

- The two series use different methods and coverage. A difference can come from method, not market movement.
- EIA data is a published survey average. It is not a price for any station.
- Show the approved minimum station count next to every licensed median. Suppress medians below it.

### 2. Own-site posted-price history audit

**Question.** Did each site post the approved price for each grade, and when did it change?

**Inputs.** Retailer posted-price exports (`price_type = street_posted`), the approved price-change log, and the effective-dated crosswalk.

**Output.** An effective-dated history per site and grade. Flags for gaps (no observation for a grade over an approved window), changes without a matching approval, and posted prices that differ from the approved value.

**Use.** Store operations and pricing governance review. Findings go to the named site owner. Do not automate corrections to the posting system.

### 3. Rack-to-street spread as a margin input

**Question.** What is the replacement-cost spread between a terminal's rack price and the own street posted price, by PADD and grade, by day?

**Inputs.** Rack rows (`price_type = rack`, converted to dollars per gallon, `tax_basis` recorded) and own street posted rows for the same grade and date, joined through the terminal-to-PADD reference.

**Output.** `rack_to_street_spread_usd_per_gallon` by site, grade, and day, with the tax basis and conversion version on each row. This table is an input to the catalog's `fuel-margin-bridge` skill, which is not part of this skill.

**Caveats.** Rack prices can move intraday. Join on the posting time the contract defines, not on the day alone. Do not compare rack and street rows where `tax_basis` differs or is unknown.

### 4. Freshness and coverage monitoring

**Question.** Are the feeds arriving on time, and how many expected sites and grades reported?

**Inputs.** Run audit and the canonical tables.

**Output.** The monitoring views and dashboard described below.

## Monitoring views

Build these as governed views over the run audit (from `external-ingestion`) and the canonical tables. Do not query raw payloads from the dashboard.

`fuel_price_source_health`: one row per source and price type.

| Field | Notes |
|---|---|
| `source_slug`, `price_type`, `as_of` | Keys. |
| `latest_received_at`, `freshness_age_minutes` | From `received_at_utc`. |
| `freshness_target_minutes` | Approved target from the contract. Null when unresolved. |
| `is_stale` | Null when the target is unresolved. |
| `expected_sites`, `reporting_sites` | Expected count from the approved site list. |
| `coverage_pct` | Reporting over expected. Null when expected is unknown. |
| `unmapped_grade_count`, `unmapped_site_count` | Quarantine aggregates. |
| `duplicate_rate`, `correction_rate`, `late_arrival_rate` | Share of rows in the period. Zero-denominator safe. |
| `rescued_data_rows` | Schema-drift signal. |
| `health_status` | `unknown` when any required target is unresolved. |

`fuel_price_coverage_daily`: one row per source, price type, PADD, grade, and day. Counts reporting sites and minimum-count suppression flags. Aggregates below the approved minimum are suppressed rather than shown.

`fuel_price_quarantine_summary`: counts by source, reason code, retryability, and review status. No raw values, no site-level detail beyond what the viewer is entitled to.

## Dashboard

Build the AI/BI dashboard with the `databricks-aibi-dashboards` skill. Use the dashboard docs at [Dashboards](https://docs.databricks.com/aws/en/dashboards/) for datasets, filters, and publishing.

Layout:

- **Global filters:** source, price type, PADD, grade, and time range. Apply the source filter to every dataset.
- **Top KPIs:** freshness status for sources, coverage percentage, quarantine rate, and duplicate or correction rate. Use text labels as well as color.
- **Freshness trend:** latest received time by source against the target line.
- **Coverage by PADD and grade:** reporting over expected, with suppressed cells shown as suppressed.
- **Source health table:** freshness age, target, coverage, latest status, and rescued-data count.
- **Quarantine drilldown:** counts by reason, with review status.

Thresholds come from the approved contract. If a target is unresolved, show the number and label the status `unknown`.

## Alerts

Alert on:

- freshness age past the approved target;
- a sudden drop in reporting sites for a source;
- an unmapped grade or site rate above the approved threshold;
- a new `_rescued_data` schema change;
- an authentication or license-scope failure;
- an approved benchmark that is missing for a period.

Route alerts to the owner in the contract. Do not route competitor-identifiable detail to general channels.

## Reliability and drift signals

- Compare the source's grade codes and unit fields against the crosswalk each run. A new code is a mapping change, not a silent pass.
- Track conversion-version changes in run audit.
- Track the share of rows whose `observed_at_semantics` is not the approved value.
- Record every recompute caused by a late correction.

## Guardrails for outputs

- Outputs go to authorized employees only. Competitor-identifiable station prices are not shown in general dashboards, exports, or alerts.
- Aggregates show only PADD or state grain, with an approved minimum station count.
- No output is sent to a competitor, a franchisee, a supplier, or any external party. Partner sharing is a separate skill with its own approval.
- Do not add a feature that sets prices, drafts price-change notices to competitors, or ranks competitors to match them. The [DOJ guidance on price fixing, bid rigging, and market allocation](https://www.justice.gov/atr/price-fixing-bid-rigging-and-market-allocation-schemes) applies to these outputs.
