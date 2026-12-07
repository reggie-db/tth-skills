# Travel, Transportation, and Hospitality Skills

Reusable agent skills for hospitality, restaurant, and convenience-retail organizations building governed data products on Databricks.

Status: early development. The repository currently contains fourteen skills for source ingestion, fuel prices, POS modeling, basket and store analytics, trade-area context, food safety, regulated traceability, partner sharing, guest analytics, metadata governance, use-case discovery, and Genie adoption.

## Skill catalog

| Skill | Segment | Use it for | Primary artifact |
|---|---|---|---|
| [`external-ingestion`](skills/external-ingestion/SKILL.md) | QSR and c-store | Onboard approved APIs, managed connectors, files, webhooks, and unstructured sources. | Source contract, governed Delta pipeline, and AI/BI reliability dashboard |
| [`conexxus-naxml-ingestion`](skills/conexxus-naxml-ingestion/SKILL.md) | C-store | Ingest authorized Conexxus or NAXML XML using user-supplied XSDs and mappings. | Versioned message mapping, validated bronze, quarantine, and typed silver tables |
| [`fsma-204-traceability-records`](skills/fsma-204-traceability-records/SKILL.md) | QSR and c-store | Model receiving, shipping, and transformation records with traceability lot genealogy. | Traceability contract, KDE quality controls, and controlled sortable-spreadsheet export |
| [`voice-of-guest`](skills/voice-of-guest/SKILL.md) | QSR and c-store | Classify reviews, surveys, care tickets, and approved social feedback, then connect themes to operations. | Versioned taxonomy, enriched feedback model, evaluation set, and closed-loop action tracking |
| [`franchise-partner-data-sharing`](skills/franchise-partner-data-sharing/SKILL.md) | QSR and c-store | Replace emailed franchisee and supplier extracts with scoped, revocable data products. | Share contract, recipient-safe assets, k-safe peer benchmarks, and audit/revocation plan |
| [`genie-space-from-usage`](skills/genie-space-from-usage/SKILL.md) | QSR and c-store | Find recurring human-written SQL and turn observed demand into focused Genie Agent proposals. | Usage analysis, candidate Agent definitions, trusted examples, and benchmarks |
| [`generate-metadata`](skills/generate-metadata/SKILL.md) | Any | Use ontology, Genie, and governed evidence to propose and safely apply Unity Catalog descriptions. | Inline confidence-scored review, before-state backup, and verified metadata changes |
| [`fuel-price-ingestion`](skills/fuel-price-ingestion/SKILL.md) | C-store | Ingest public, licensed, and own-site fuel price data into one canonical price model. | Price-feed contract, canonical observations with tax basis and corrections, and freshness monitoring |
| [`pos-transaction-canonical-model`](skills/pos-transaction-canonical-model/SKILL.md) | QSR and c-store | Map several POS sources into one check, line, modifier, discount, tender, and event model. | Per-source mapping contract, coverage matrix, Mermaid ER and lineage diagrams, and PK/FK DDL |
| [`basket-analysis`](skills/basket-analysis/SKILL.md) | QSR and c-store | Measure what sells together by site, daypart, and channel, including fuel-to-inside attach. | Analysis contract, pair lift with count floors and suppression, and warehouse SQL |
| [`store-similarity-clustering`](skills/store-similarity-clustering/SKILL.md) | QSR and c-store | Define comparable stores from structure and location for comp sets, pilots, and benchmarks. | Feature contract, explained Gower peers, and versioned cohorts with size thresholds |
| [`census-demographics-enrichment`](skills/census-demographics-enrichment/SKILL.md) | QSR and c-store | Add Census ACS area metrics to trade areas, with margins of error kept. | Variable catalog, MOE and reliability flags, and H3 trade-area allocation |
| [`food-safety-and-weather-alerts`](skills/food-safety-and-weather-alerts/SKILL.md) | QSR and c-store | Route FDA and USDA recalls and weather alerts to store actions that people acknowledge. | Canonical alert model, reviewed recall matches, effective-dated rules matrix, and action queue |
| [`retail-use-case-discovery`](skills/retail-use-case-discovery/SKILL.md) | QSR and c-store | Brainstorm use cases from interviews or workspace evidence, then rank them. | Use-case library, value and feasibility scoring, quadrant chart, and build order |

## How the skills fit together

`external-ingestion` owns source authorization, credentials, raw landing, normalization, deduplication, and ingestion reliability. Domain skills consume its governed outputs when their source data is not already available.

- `conexxus-naxml-ingestion` specializes the ingestion pattern for licensed XML standards and user-supplied XSD bundles.
- `voice-of-guest` uses existing governed feedback or routes missing feeds through `external-ingestion`.
- `fsma-204-traceability-records` turns approved source records into traceability events, lot genealogy, and response exports.
- `franchise-partner-data-sharing` publishes approved internal products through Unity Catalog, OpenSharing, Clean Rooms, or partner-specific Genie Clean Rooms.
- `genie-space-from-usage` analyzes query history and lineage to propose Genie Agents from demonstrated analytical demand.
- `generate-metadata` improves descriptions for existing governed assets without changing their schema or business logic.

Each skill is proposal-first. Read-only discovery can proceed within the requested scope, but workspace resources, grants, recipients, credentials, schedules, shares, Clean Rooms, dashboards, and Genie Agents require explicit approval before creation or modification.

## Skill details

### External ingestion

Use [`external-ingestion`](skills/external-ingestion/SKILL.md) for approved third-party or operational sources delivered through APIs, connectors, files, SFTP, webhooks, email, HTML, or documents.

The skill defines:

- source rights, authentication references, cadence, retention, and operating targets;
- immutable raw landing, normalized tables, crosswalks, quarantine, and run audit;
- deterministic identity, deduplication, conflict, update, and deletion rules;
- Lakeflow orchestration and an AI/BI dashboard for freshness, reliability, errors, volume, and quarantine.

Start with [`source-contract.template.json`](skills/external-ingestion/assets/source-contract.template.json):

```bash
python3 skills/external-ingestion/scripts/validate_source_contract.py \
  path/to/source-contract.json --allow-draft
```

Remove `--allow-draft` after rights, mappings, retention, stop conditions, and approvals are resolved.

### Conexxus and NAXML ingestion

Use [`conexxus-naxml-ingestion`](skills/conexxus-naxml-ingestion/SKILL.md) for authorized POS/back-office, pricebook, movement, motor-fuel, or loyalty XML.

The skill requires an authorized XSD bundle and approved field mapping for every message type, standard version, and vendor profile. It does not obtain, reproduce, or infer restricted specifications.

Start with [`message-mapping.template.json`](skills/conexxus-naxml-ingestion/assets/message-mapping.template.json):

```bash
python3 skills/conexxus-naxml-ingestion/scripts/validate_message_mapping.py \
  path/to/message-mapping.json --allow-draft

python3 skills/conexxus-naxml-ingestion/scripts/validate_message_mapping.py \
  path/to/message-mapping.json --xsd-root path/to/xsd-bundle
```

The resulting design preserves the original XML and validation evidence, quarantines invalid or unknown variants, and publishes typed silver tables only through approved mappings.

### FSMA 204 traceability records

Use [`fsma-204-traceability-records`](skills/fsma-204-traceability-records/SKILL.md) to model receiving, shipping, and transformation events, link incoming and outgoing traceability lot codes, and prepare request-scoped sortable exports.

The skill supports compliance work but does not determine legal applicability, exemptions, Food Traceability List status, retention requirements, or compliance. Named legal and food-safety owners must approve those decisions, and current FDA dates and source materials must be reverified.

Start with [`traceability-contract.template.json`](skills/fsma-204-traceability-records/assets/traceability-contract.template.json):

```bash
python3 skills/fsma-204-traceability-records/scripts/validate_traceability_contract.py \
  path/to/traceability-contract.json --allow-draft
```

The skill includes the canonical CTE/KDE model, genealogy requirements, quality controls, export column definitions, response controls, and rehearsal guidance.

### Voice of Guest

Use [`voice-of-guest`](skills/voice-of-guest/SKILL.md) to normalize feedback, classify topic, sentiment, and severity, identify emerging themes, connect results to approved store-day or shift metrics, and track action ownership.

AI-derived labels remain reviewable outputs rather than guest facts or root-cause determinations. The skill preserves source evidence, versions the taxonomy and classification instructions, and separates restricted text from broader aggregates.

Start with [`taxonomy.template.json`](skills/voice-of-guest/assets/taxonomy.template.json):

```bash
python3 skills/voice-of-guest/scripts/validate_taxonomy.py \
  path/to/voice-of-guest-taxonomy.json --allow-draft
```

When approved samples are unavailable, generate deterministic synthetic feedback and store-day data:

```bash
python3 skills/voice-of-guest/scripts/generate_sample_feedback.py \
  --output-dir /tmp/voice-of-guest-samples --rows 2000 --seed 42
```

Generated records are labeled synthetic and are intended for local evaluation and smoke tests.

### Franchise partner data sharing

Use [`franchise-partner-data-sharing`](skills/franchise-partner-data-sharing/SKILL.md) to create agreement-scoped products for franchisees, suppliers, distributors, and other approved partners.

The skill covers:

- effective-dated recipient entitlements and recipient-property scoping;
- Unity Catalog, Databricks-to-Databricks OpenSharing, Databricks-to-Open sharing, Clean Rooms, and packaged Clean Rooms;
- peer benchmarks with approved contributor thresholds, suppression, concentration, and reconstruction controls;
- access review, audit evidence, expiration, incident response, and revocation;
- optional Genie Clean Room use over recipient-safe views and precomputed k-safe benchmarks.

Genie Clean Room is treated as a Beta, one-provider, one-recipient option. Natural-language answers may disclose row-level values. The feature does not enforce an aggregation threshold, and recipient conversations are not present in Clean Room audit events. The skill therefore requires safe underlying assets, a separate Agent per recipient, prompt limits, and adversarial privacy benchmarks.

Start with [`share-contract.template.json`](skills/franchise-partner-data-sharing/assets/share-contract.template.json):

```bash
python3 skills/franchise-partner-data-sharing/scripts/validate_share_contract.py \
  path/to/share-contract.json --allow-draft
```

### Genie Space from usage

Use [`genie-space-from-usage`](skills/genie-space-from-usage/SKILL.md) when query history and table lineage should determine which Genie Agents to build.

The skill separates likely interactive SQL from BI and automated traffic, groups frequently co-queried data, proposes team-scoped Agents, and derives questions, joins, examples, and benchmarks from observed usage. Popular SQL is treated as demand evidence and must still be reviewed for correctness.

The included SQL scripts profile clients, rank hot tables, identify recurring human-written query shapes, and measure table-pair affinity. Validate a serialized Genie definition before deployment:

```bash
python3 skills/genie-space-from-usage/scripts/validate_genie_space.py \
  path/to/serialized-genie-definition.json
```

Creation, grants, persisted discovery tables, bundle deployment, and recurring scans remain approval-gated.

### Generate metadata

Use [`generate-metadata`](skills/generate-metadata/SKILL.md) to create evidence-backed descriptions for Unity Catalog tables, views, Metric Views, columns, dimensions, and measures.

The skill asks Genie One for ontology and semantic context first, reconciles that evidence with current metadata and privacy-safe profiling, and returns the review inline with actions, confidence, eligibility, and unresolved items. Large scopes are reviewed in coherent batches or by an explicit confidence threshold.

Metadata writes remain approval-gated. Before applying an approved set, the skill rechecks for drift and creates a private timestamped backup under the user's home directory with before values and restore instructions.

## Repository structure

```text
skills/<skill-name>/
├── SKILL.md       Agent instructions, routing, constraints, and workflow
├── assets/        Contract or taxonomy templates copied into project output
├── references/    Detailed implementation and operating guidance
├── scripts/       Deterministic validators, generators, or analysis queries
├── tests/         Unit tests for included scripts
└── eval/          Behavioral prompts and expected skill decisions
```

Not every skill needs every directory. Tests and evals support development and are not runtime inputs.

## Common workflow

1. Open the relevant `SKILL.md` and collect its required inputs.
2. Copy the provided contract or taxonomy template when the skill includes one.
3. Validate the incomplete artifact with `--allow-draft`.
4. Resolve source rights, ownership, mappings, data classification, retention, operating targets, and approval fields.
5. Validate again without `--allow-draft`.
6. Review the proposed Databricks resources and exact mutations.
7. Deploy only after the required approvals, then run the skill-specific reconciliation, privacy, or reliability checks.

Contracts contain credential references only. Do not store passwords, tokens, private keys, activation links, or downloaded credential files in this repository.

## Development checks

Run every Python unit-test file from the repository root:

```bash
for test_file in skills/*/tests/test_*.py; do
  python3 "$test_file" || exit 1
done
```

Check JSON assets and eval files:

```bash
python3 - <<'PY'
import json
from pathlib import Path

for path in Path("skills").glob("**/*.json"):
    json.loads(path.read_text(encoding="utf-8"))
    print(path)
PY
```

