# Location joining and H3 trade areas

Use this reference to attach Census area metrics to store and candidate-site coordinates. The result is an approximation of a catchment. Record every parameter so a reader can reproduce it and see its limits.

## Functions checked

The Databricks H3 SQL reference lists these functions. Source: https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-h3-geospatial-functions (fetched 2026-12-04).

| Function | Signature | Use here |
|---|---|---|
| `h3_longlatash3` | `h3_longlatash3(longitude, latitude, resolution)` | Site or store point to H3 cell. |
| `h3_pointash3` | `h3_pointash3(geography, resolution)` | Point geography to cell. |
| `h3_kring` | `h3_kring(cell, k)` | Cells within grid distance `k` of a site cell. |
| `h3_polyfillash3` | `h3_polyfillash3(geography, resolution)` | Cells whose centroids lie inside an areal geography (for example a ZCTA polygon). |
| `h3_coverash3` | `h3_coverash3(geography, resolution)` | Minimal set of cells covering a geography, including partly covered cells. |
| `h3_boundaryaswkt` | `h3_boundaryaswkt(cell)` | Cell boundary as WKT, for maps and checks. |
| `h3_h3tostring` | `h3_h3tostring(cell)` | Hexadecimal string form of a cell ID. |

The docs say H3 has 16 resolutions. The H3 core library table gives 0 as the lowest and 15 as the highest. Source: https://h3geo.org/docs/core-library/restable (fetched 2026-12-04).

The fetched Databricks page says H3 expressions work in Databricks Runtime 17.0 and above on all compute types except classic Databricks SQL warehouses. Re-check that statement against the runtime you deploy to.

## Average cell size

From the H3 core library table, average hexagon edge length:

| Resolution | Average edge length |
|---|---|
| 7 | about 1.41 km |
| 8 | about 0.53 km |
| 9 | about 0.20 km |

Resolution 8 is the default for trade areas in this skill. It is fine enough to separate ZCTAs and tracts in most metro areas and coarse enough that a k-ring stays small. Test resolution 7 and 9 against a known trade area before you fix the choice.

## Reach of a k-ring

A k-ring is all cells within grid distance `k` of the origin cell, including the origin. For a hexagonal grid, the center spacing between neighboring cells is about `sqrt(3)` times the edge length. So the approximate reach from the origin cell center is about:

`reach_km ≈ k × sqrt(3) × average_edge_km`

At resolution 8 that is about 0.92 km for `k = 1` and about 2.8 km for `k = 3`. This is a geometry estimate from the edge length table, not a measured value. Check the reach with `h3_boundaryaswkt` on a test cell before publishing it. Record the actual `k` and resolution on every gold row.

## Join pattern

1. Clean the site table: stable ID, latitude and longitude as decimal degrees, and a reject reason for missing or out-of-range coordinates. Quarantine rows that fail. Do not assign them to a nearby area.
2. Compute the site cell with `h3_longlatash3(lon, lat, res)`.
3. Compute the trade-area cells with `h3_kring(site_cell, k)`.
4. Compute the cells for each area polygon with `h3_polyfillash3(geometry, res)` on the boundary file for the ACS geography. Use the boundary file for the same year as the ACS vintage, or record the mismatch.
5. Join cells to area cells. Each area cell now has the area's metric values and its ratio of overlap with the trade area.
6. Allocate each area's estimate to the trade area with one of the methods below. Keep the method name in the output.

`h3_polyfillash3` includes a cell when its centroid is inside the polygon. A small ZCTA or tract may contain no centroid at resolution 8, so it would be missing from the join. Check for this with `h3_coverash3` or with a finer resolution, and record any area that returns no cells.

## Allocation methods

Each method splits an area's count between trade areas that share the area.

| Method | Weight for area `a` in a trade area `t` | Use when |
|---|---|---|
| `area_weighted` | Share of the area's H3 cells that fall in `t`, or of its geometry area if exact intersection is available. | Geography is the unit of interest and population is evenly spread. |
| `population_weighted` | Share of the area's population that lives in the cells of `t`, using a finer population distribution such as block-group counts. | Population is concentrated and the trade area is smaller than the area. |
| `none` | No allocation. Report the area's value as a whole, with a flag that it may cover more than the trade area. | Exploratory views only. |

The area weighting is an approximation. A ZCTA that is mostly outside the trade area still contributes its whole count under `none`. Under `area_weighted`, a count is split by the share of the area that falls in the trade area. Under `population_weighted`, the split follows population, which is closer for residential counts but needs a finer population layer.

Counts (population, households, workers) allocate by weight and sum. Medians, averages, Gini values, and shares do not. For a share, allocate the numerator and denominator separately, sum them, and recompute the share. For a median, do not allocate. Report the area's median with a flag, or compute a new median from the block-group counts if the owner approves that method.

## Using the margin of error

- A sum over allocated pieces uses the root-sum-squares rule only when the pieces are independent. Overlapping geographies are not independent, so state the approximation.
- Propagate the allocation weight into the error: a piece with a weight of 0.3 and an MOE of 100 contributes an MOE of about 30 before the sum. Record the method used.
- A trade area with several low-reliability pieces is low reliability overall, even if the total looks precise.

## Choosing trade-area shapes

| Shape | How | Limit |
|---|---|---|
| k-ring | `h3_kring(site_cell, k)` | Fixed shape and reach. Not a drive time. Ignores roads, rivers, and barriers. |
| Radius | Cells whose centers fall within a distance of the site | Same as k-ring, with a continuous distance. Needs a distance check on each cell center. |
| Drive time or routed | Out of scope for v1 | Needs a routing source and its own terms review. |
| Competitor-adjusted | Out of scope for v1 | Needs competitor location data with its own terms and a separate design. |

Use the k-ring for quick comparison across many sites. Use a shape from a routing source for any decision that depends on travel time.

## Store similarity and analogs

For store similarity, compare sites on the allocated context metrics and their reliability. Do not treat similar Census profiles as similar customers. Store-similarity outputs are inputs to a human review. They do not change pricing, staffing, or service for individuals.

## Franchise benchmarking

Benchmark stores against peers that share a context profile only after the peer rule is approved. Do not present a peer's context as a comparison of the operators' skill. Report the context values and the reliability next to the store metric, and show the allocation method on the same page.

## Checks before publishing a trade area

- Every site has a cell, or appears in a quarantine table with a reason.
- Every trade area has at least one area cell, and the share of total area weight is reported.
- The k value, resolution, shape, and allocation method are on each gold row.
- The sum of allocated counts is close to the total of the contributing areas, and differences are explained.
- No site coordinate is stored in a table that also holds a person-level identifier.
