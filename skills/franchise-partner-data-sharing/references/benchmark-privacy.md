# Benchmark privacy

Peer benchmarks require a documented disclosure policy. The model must not choose `k` or claim that k-anonymity alone makes a measure safe.

## Required policy fields

Define and approve:

- contributor entity, such as franchisee, supplier, or independently owned location group;
- whether the recipient's own entity is excluded before the threshold test;
- minimum distinct contributor count `k`;
- eligible peer universe and effective-date rules;
- fixed dimensions, period grains, measures, and minimum history;
- rounding, bucketing, winsorization, or other precision limits;
- dominant-contributor and concentration limits;
- primary and complementary suppression rules;
- overlap, differencing, repeated-query, and reconstruction controls;
- release cadence and policy version;
- prohibited sensitive or competitively significant measures.

## Safe publication sequence

1. Resolve eligible entities from the approved peer universe.
2. Apply agreement, effective-date, data-quality, and measure-eligibility rules.
3. Exclude the recipient when policy requires it.
4. Count distinct contributor entities, never source records.
5. Calculate concentration and dominant-contributor tests.
6. Suppress the entire output row if any required test fails.
7. Apply approved precision controls.
8. Apply complementary suppression so totals do not reveal a suppressed cell.
9. Publish the benchmark, peer count or approved peer-count band, period, and policy version.
10. Keep contributing entity IDs, suppressed values, and intermediate aggregates in restricted tables.

Do not emit a row with a null benchmark but precise totals that allow the value to be derived. Do not publish minimum, maximum, exact rank, or narrow percentiles unless the policy explicitly addresses singling-out risk.

## Filtering and repeated releases

Recipient-controlled filters can defeat the threshold by isolating a small cohort. Expose only approved dimensions and values. Re-evaluate the distinct contributor count after every allowed filter. Do not allow arbitrary SQL, free-form dimensions, or drill-through from a safe aggregate to contributor rows.

Test reconstruction across:

- adjacent periods;
- overlapping regions, concepts, tiers, and cohorts;
- totals and subtotals;
- the same cohort with one entity entering or leaving;
- multiple recipients comparing outputs;
- repeated releases after corrections or late-arriving data.

Use stable cohorting or delayed releases where required. Record why each released dimension is safe enough for the approved use.

## Required tests

For each benchmark family, include:

- `k-1`: entire row suppressed;
- `k`: row released only if all other controls pass;
- `k+1`: row released only if all other controls pass;
- many records from fewer than `k` entities: suppressed;
- one dominant entity: suppressed or transformed per policy;
- complementary cell: cannot be derived from totals;
- overlapping cohorts and adjacent periods: no practical differencing disclosure;
- recipient exclusion: count and value are recalculated correctly;
- late corrections: no unauthorized historical disclosure.

## Interpretation

K-anonymity is a release rule, not a general privacy proof. Similarity within the cohort, background knowledge, concentration, exact extrema, commercial sensitivity, and repeated releases can still disclose another partner's operations. Require legal and data-owner review for competitive metrics such as price, future plans, supplier terms, margins, royalties, and store-level performance.
