# Sources, vintages, and geography

Use this reference to choose the Census product, vintage, and geography before any API call. Check each claim against the source named in the catalog's `verification` section when you refresh.

## Products

| Product | Use it for | Notes |
|---|---|---|
| ACS 5-year (`acs/acs5`) | Default for every geography the skill supports: ZCTA, tract, block group, county. | Largest sample, most reliable, least current. The 2024 release covers 2020 through 2024 in its label. Published latest vintage at check time: 2024. |
| ACS 1-year (`acs/acs1`) | Areas with 65,000 or more population, when recency matters more than precision. | Not for ZCTAs, tracts, or block groups. A 2025 1-year variables endpoint responded at check time; the 2025 5-year endpoint did not. |
| Decennial 2020 PL (`dec/pl`) | Population cross-check at ZCTA, tract, block group, county. | A count, not a sample estimate. No margin of error. |

The ACS Census page says the 5-year data covers all areas, that the 1-year data covers areas of 65,000 or more, and that 3-year estimates are discontinued. Source: https://www.census.gov/programs-surveys/acs/guidance/estimates.html (fetched 2026-12-04).

The 5-year data page lists ZCTAs, tracts, block groups, and counties as supported geographies. Detailed tables go to block group. Subject tables and data profiles go to tract. Source: https://www.census.gov/data/developers/data-sets/acs-5year.html (fetched 2026-12-04).

### Choosing a vintage

1. Query the metadata for the latest 5-year vintage before each refresh: `https://api.census.gov/data.json` lists the ACS 5-year vintages. At check time the list ended at 2024.
2. Pin the vintage in the contract. Never use "latest" in a stored table without recording the year it resolved to.
3. When the vintage changes, compare variable labels between the new and old years for every metric ID. The catalog records one observed change: `B08301_016E` changed from "Taxicab" (2023) to "Taxi or ride-hailing services" (2024). The same ID now describes a different concept, so do not chain it into a single series.
4. Dollar metrics carry the year in their label, for example "(in 2024 inflation-adjusted dollars)". Compare across vintages only after deflating.

## Geography

### ZCTA versus ZIP

- A ZCTA (ZIP Code Tabulation Area) is a Census Bureau geographic product that approximates the areas of USPS ZIP Codes. The Census page says ZCTAs are "generalized areal representations of the geographic extent and distribution of the point-based ZIP Codes" and that "Not all valid ZIP Codes are represented by a 2020 ZCTA." Source: https://www.census.gov/programs-surveys/geography/guidance/geo-areas/zctas.html (fetched 2026-12-04).
- USPS ZIP Codes are delivery routes, not areas. Store and site records often carry a ZIP. Treat it as a label, then join by coordinates.
- The ACS API exposes ZCTAs as `zip code tabulation area`. The API returned a redirect to a missing-key page for data queries on this machine, so the ZCTA vintage used by the ACS 2024 release was not confirmed in this build. Record the ZCTA vintage from the geography metadata in the contract. Do not assume it.
- A ZIP-level question answered with ZCTA data is an approximation. Show the difference when totals disagree.

### ZIP-to-tract allocation (HUD-USPS crosswalk)

The HUD-USPS ZIP crosswalk maps ZIP codes to tracts with residential, business, and other ratios. It is a possible way to allocate ZIP-level values to tracts. **Its access method and terms were not verified in this build.** The HUD dataset page returned empty content on every fetch. Before enabling it:

- confirm the current access method (API token or download), any registration step, and any redistribution limit on the dataset page;
- record the access decision and the terms check in `geography.zip_to_tract_crosswalk`;
- store no HUD token in the repository.

Until those checks are done, the contract's crosswalk stays disabled and ZIP questions use ZCTA data.

### Boundary files

Use boundary geometry only for allocation and map display. The Census Bureau publishes:

- TIGER/Line ZCTA 2024: `https://www2.census.gov/geo/tiger/TIGER2024/ZCTA520/tl_2024_us_zcta520.zip` (directory and file name verified 2026-12-04).
- Cartographic boundary tract and block group 2024 at 1:500,000: `https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_tract_500k.zip` and `cb_2024_us_bg_500k.zip` (both returned 200).
- The cartographic ZCTA file under `GENZ2024` returned not found. Use the TIGER/Line ZCTA file for ZCTA geometry.

The Census cartographic boundary and TIGER/Line pages are at https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html and https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html.

Pin the boundary year to the ACS vintage or document the mismatch. A 2024 boundary file does not match a 2024 ACS estimate exactly if the geography changed.

### Geography changes across years

Tract and block group boundaries change with each decennial census. A tract ID from one decade is not guaranteed to match the same area in the next. Store the geography vintage with every row. Do not join a tract from one vintage to a boundary file from another without a documented crosswalk.

## Access, keys, and terms

- Data queries to the Census Data API require a key. The 5-year data page says: "All data queries to the Census Data API now require an API key." Source: https://www.census.gov/data/developers/data-sets/acs-5year.html.
- Metadata endpoints (for example `variables.json` and `groups/<table>.json`) returned data without a key. Data endpoints returned a redirect to `https://api.census.gov/data/missing_key.html` without one. Metadata work does not need a key; data pulls do.
- The terms of service are at https://www.census.gov/data/developers/about/terms-of-service.html. Clauses that shape this skill:
  - Use is for statistical research and analysis. Users may not use the data, alone or with other data, to identify any individual person, household, business, or other entity.
  - Users may not link or combine the data with other datasets in a way that identifies an individual or entity.
  - Users may not publish information from the files in a way that identifies any individual, household, or business.
  - Any service using the API must display the Census Bureau attribution. Users may not imply endorsement by the Census Bureau.
  - Use may be limited if the Census Bureau reasonably believes access is being exceeded or circumvented.
- The key signup page links to these terms. Source: https://api.census.gov/data/key_signup.html.

Store the key reference only in the contract. Keep the key in an approved secret store and resolve it at runtime. Redact the `key` query parameter in logs, raw landing, and error messages.

## Sentinel values and suppression

Read [variable-catalog-and-moe.md](variable-catalog-and-moe.md) for the six negative sentinel values and their treatment.

## Optional daytime-population source (not in v1)

The ACS measures where workers live, not where they work. A workplace-based source is needed for daytime population. LEHD LODES is published by the Census Bureau's LEHD program. The LODES directory at `https://lehd.ces.census.gov/data/lodes/LODES8/` responded at check time. **The LODES file layout, field names, and terms were not verified in this build.** Treat it as a separate source with its own contract, written through `external-ingestion`, before any daytime metric is computed.

## Sources to verify before publication

- The 5-year sentinel table: the notes page covers the 1-year product, and the 5-year notes page returned not found at check time.
- The ACS handbook chapter on margins of error: the PDF text was extracted, but the product formula text did not extract, so the skill does not implement product MOEs.
- The 2020 Census disclosure-avoidance method for small-area counts.
- The HUD-USPS ZIP crosswalk access method and terms.
- The Census Data API rate limits and any throttling guidance. Not verified in this build.
