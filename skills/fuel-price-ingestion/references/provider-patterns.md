# Provider patterns

Use this reference to classify a fuel price source before writing its contract. Each pattern says what the source is, what it is good for, and what must be resolved before ingestion. Every pattern still needs a contract that passes `scripts/validate_price_feed_contract.py`.

Categories are generic on purpose. Customer-specific feeds, vendor-specific field layouts, and copied provider documentation do not belong in this skill.

## 1. Public government series

**Examples**

- U.S. Energy Information Administration (EIA) weekly retail gasoline and diesel prices, published through the EIA Open Data API v2.
- State agency price postings or weights-and-measures datasets, where the agency publishes them under open terms.

**What it is good for**

- Market context. A regional benchmark for trend lines and for checking that an internal feed is plausible.
- Not a competitor price. A survey average is not an observation of any specific station.

**Verified facts (checked 2026-12-04)**

- The API v2 base URL is `https://api.eia.gov/v2/`. The EIA documentation says an API key is required. Store it as a secret reference, never in the contract or repo.
- The weekly retail gasoline and diesel route is reported as `petroleum/pri/gnd`. Confirm the exact route, facets, and frequency in the EIA API browser before writing a request, because EIA may change route metadata.
- Series codes follow `EMM_EPM0_PTE_[area]_DPG`. The U.S. code is `EMM_EPM0_PTE_NUS_DPG`. The EIA gasoline page lists PADD codes such as `R10`, `R20`, `R30`, `R40`, and `R50`, and state codes such as `SCA`, and city codes such as `YORD`. Area codes are part of the contract mapping, not hard-coded constants.
- Prices are dollars per gallon, including taxes. The page shows "All Grades" and Regular, Midgrade, Premium, and Diesel selectors.
- Weekly release timing and survey-date convention must be read from the current EIA release notes before use as a join key. Do not infer them from sample dates.

**Contract notes**

- `source_type`: `public_government_api`.
- `authorization.credential_reference_type`: `secret_scope` for the API key reference, or `none_public` if the endpoint is keyless at approval time.
- `feed.source_unit`: `usd_per_gallon`.
- `feed.observed_at_semantics`: `source_effective` or `source_published`, as stated by the provider for the survey week.
- `correction_semantics`: `full_snapshot_replace` if EIA republishes history. Record revisions as new snapshots, not overwrites.

**Example benchmark mapping (illustrative, not deployable as written)**

```json
{
  "feed": {
    "source_unit": "usd_per_gallon",
    "observed_at_path": "period",
    "received_at_path": "_collected_at",
    "record_key_path": "series",
    "correction_semantics": "full_snapshot_replace"
  },
  "canonical": {
    "grade_mappings": [
      { "source_grade": "EPM0", "canonical_grade": "regular" },
      { "source_grade": "<diesel product code from live metadata>", "canonical_grade": "diesel" }
    ],
    "geography_keys": ["padd"],
    "padd_codes_in_scope": ["1", "2", "3", "4", "5"]
  }
}
```

Verify the diesel product code before using it. The mapping above shows the pattern, and the codes must come from the live metadata.

### PADD reference

Confirmed against the EIA glossary entry for the Petroleum Administration for Defense District:

| PADD | Region | Notes |
|---|---|---|
| 1A | New England | Subdistrict of PADD 1 |
| 1B | Central Atlantic | Subdistrict of PADD 1 |
| 1C | Lower Atlantic | Subdistrict of PADD 1 |
| 2 | Midwest | |
| 3 | Region name per the EIA glossary | Confirm the name and state list in the EIA glossary before use. |
| 4 | Rocky Mountain | |
| 5 | West Coast | |

The 50 states and the District of Columbia are divided into five districts. PADD 1 is split into three subdistricts. PADDs 6 and 7 cover U.S. territories and are outside U.S. totals. Store the state-to-PADD mapping as an effective-dated reference table, not in code.

## 2. Licensed retail survey feed

**Examples**

- A commercial survey of retail street prices delivered under the user's own subscription. Stations are surveyed on a schedule and prices are delivered as files or an API.

**What it is good for**

- Market price context at station, ZIP, metro, or PADD grain, depending on the license.

**Must be resolved before ingestion**

- License text. Allowed internal uses, prohibited uses (often competitor-facing display or redistribution), attribution, retention, and deletion duties.
- Whether the licensed data may be combined with own-site data and shown at site-identifiable grain.
- Survey timing. Whether the vendor provides a survey time, an effective time, a published time, or only a delivery time. If only delivery time exists, set `observed_at_semantics` to a value that is not treated as observation time without approval, and keep the field honest in the dashboard.
- Station identifiers and how they map to own sites. Crosswalk is effective-dated. No fuzzy match is auto-merged.

**Contract notes**

- `source_type`: `licensed_retail_survey_feed`.
- Use `rights.license_reference` to point at the contract by reference. Never paste license text into the repo.
- `prohibited_uses` must include competitor-facing display and resale, and it must not be removed.
- Output grain is governed by the license. The skill produces PADD and state aggregates with an approved minimum station count, not station-identifiable competitor views.

## 3. Licensed rack price feed

**Examples**

- Wholesale rack or terminal price postings by supply terminal and product, delivered under a licensed agreement or published by an authorized source.

**What it is good for**

- Replacement-cost input for margin analysis: rack-to-street spread by terminal, PADD, and date. This feeds the catalog's `fuel-margin-bridge` later.

**Must be resolved before ingestion**

- Rack timing semantics. Rack prices usually change intraday. Define the posting-time field and whether it is an effective time.
- Units. Rack feeds often quote dollars per liter, cents per gallon, or dollars per gallon with taxes excluded or included. Preserve the source unit and tax basis. Convert with a versioned factor.
- Tax and fee basis. Record whether the price includes excise tax. Never compare rack and street prices across tax bases without a documented adjustment.

**Contract notes**

- `source_type`: `licensed_rack_feed`.
- `feed.source_unit`: `usd_per_liter` in the test fixture, with a conversion entry `from_unit: usd_per_liter`, `to_unit: usd_per_gallon`, `factor: 3.785411784`. The factor is liters per gallon. Multiply dollars per liter by it to get dollars per gallon.
- `price_types`: `["rack"]`.

## 4. Retailer posted-price and price-sign exports

**Examples**

- Price sign or forecourt controller exports listing the posted price per site, grade, and effective time.
- Back-office or POS price file exports listing the price in the register for each grade and site.
- Price change logs with approval and effective times.

**What it is good for**

- Own-site posted-price history, audit of posted versus charged prices, and the own side of market comparisons.

**Must be resolved before ingestion**

- The export's source of truth. Price sign, controller, pricebook, and POS can disagree. Record which one is authoritative for each question.
- Effective time versus file time. Posted prices change at a specific time. The export's generation time is not the effective time.
- Grade code mapping. Register codes such as `87`, `89`, `93`, and `Diesel #2` differ from posting labels.
- Conexxus or NAXML messages, when the retailer uses them, are handled by `conexxus-naxml-ingestion`. Do not reimplement XML handling here.

**Contract notes**

- `source_type`: `retailer_pos_export` or `retailer_price_sign_export`.
- `price_types`: `["street_posted"]`.
- Own-site data is still subject to the guardrails. Do not publish own prices to competitors or to any external party.

## Choosing a pattern for a new feed

1. Is the data public and open for the intended use? Use pattern 1.
2. Is it licensed for the intended use? Use pattern 2 or 3, and copy no license text into the repo.
3. Is it the retailer's own data? Use pattern 4.
4. If none applies, stop and ask for the rights decision. Do not scrape a site or substitute a public page for a feed.

Do not add a source whose terms prohibit the intended analysis, even if the data is technically reachable.
