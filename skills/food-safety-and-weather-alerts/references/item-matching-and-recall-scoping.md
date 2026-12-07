# Item matching and recall scoping

Use this reference after alerts are normalized and before any store notification. The goal is to find which operator items, suppliers, and lots a recall may touch, and to show the evidence for each link. Matching produces candidates and evidence. A named food-safety owner confirms the match before stores act.

## Match order

Apply deterministic rules first. Stop at the first rule that produces a candidate, and record which rule did it. Every candidate stays a candidate until a named reviewer confirms it (see [Link status](#link-status)).

| Order | Key | Source of the key | Result | Confirmation |
|---|---|---|---|---|
| 1 | Lot code exact match | Alert `lot_candidates` against FSMA 204 traceability lots (`traceability_lot`) | `lot_exact` candidate linked to lots and their genealogy | Created automatically; the food-safety owner confirms before any store notice |
| 2 | GTIN exact match | Structured GTIN, or reviewed GTIN pattern in `code_info`, validated by GS1 check digit | `gtin_exact` candidate linked to item master | Created automatically; item steward confirms |
| 3 | Supplier alias exact match | `recalling_firm_key` against the supplier alias table | `supplier_exact` link to supplier and its items | Candidate; steward confirms the supplier-to-item relationship |
| 4 | Item description rule | Reviewed normalized description match, such as brand plus size | `description_rule` candidate | Steward review required |
| 5 | Fuzzy candidates | `ai_similarity` or AI Search on descriptions | Ranked candidates only | Steward review required; never automatic |

Rules for each key:

- `product_code` from openFDA is an FDA classification code. It is never a GTIN and never a join key to the item master.
- GTIN values are used only when validated. A value that fails the check digit is quarantined as `GTIN_CHECK_FAILED`, not dropped.
- Lot tokens come from a reviewed pattern for each source. A token from free text is a candidate until a steward confirms it against the lot record.
- Supplier alias keys (`recalling_firm_key`) are built with the suffix rules in [assets/supplier-suffixes.json](../assets/supplier-suffixes.json). Record that file's version on each key. A stripped key is an alias candidate, not an identity. Two different suppliers that produce the same key need a steward decision, and they are never merged automatically.

## AI-assisted matching

Use AI only for candidate generation and ranking.

- `ai_similarity(expr1, expr2)` returns a FLOAT score for semantic similarity. Databricks documents it as Public Preview and says the score is relative and should be used for ranking. Set no fixed cut-off as a match rule. Choose a candidate count, such as top 5, and let a steward decide. Requires Databricks Runtime 15.4 LTS or later (18.2 or later recommended) and is not available on Databricks SQL Classic.
- `ai_query(endpoint, request)` can extract structured attributes (brand, size, pack, variety) from a recall description into a schema. It takes a Model Serving endpoint name the caller can query, and `responseFormat` constrains JSON output on chat models in runtimes 15.4 LTS and later. Store the prompt, endpoint, and output with the candidate.
- AI Search (formerly Vector Search) can index item master descriptions with a Delta Sync index for candidate retrieval. The index returns neighbors; it does not confirm them.

Name the match rule with the `ai_` prefix (`ai_similarity`, `ai_search`, `ai_extract`) and use `scope_basis = ai_candidate`. An `ai_` rule always produces `status = candidate`. Attaching a steward's name to the row does not change that. The first draft of a link table once proposed inserting an AI match as `confirmed`; that insert is refused. `scripts/validate_match_links.py` rejects it.

Never let an AI score or extracted attribute:

- create a confirmed item, supplier, or lot link, or set any link's status to `confirmed`;
- overwrite a deterministic field;
- change a GTIN, lot code, or quantity;
- trigger a store notice on its own.

## Link status

Every link row carries one status:

| `status` | Meaning | Required fields |
|---|---|---|
| `candidate` | Produced by a rule or by AI. No reviewer decision yet. Never the basis of a store notice. | `match_rule`, `scope_basis`, evidence |
| `confirmed` | A named reviewer role confirmed the match. Only a non-AI rule's candidate can reach this state. | `reviewed_by` (a role, not a personal email), `decision_at`, `reason` |
| `rejected` | A reviewer decided it is not a match. | `reviewed_by`, `decision_at`, `reason` |
| `superseded` | A later candidate version or decision replaced it. | pointer to the replacing row |

Check a link export with `scripts/validate_match_links.py path/to/links.json` before any store notice is built from it. The check fails when an `ai_` rule is confirmed, when a confirmed row lacks a reviewer, decision time, or reason, when a scope does not match its rule, and when a personal email appears.

## Scoping rules

Each link carries a `scope_basis` value. A store notice is built only from a `confirmed` link, and only after a named person approves the notice. The "Store notice allowed" column says what the scope can support once it is confirmed:

| `scope_basis` | Meaning | Store notice allowed |
|---|---|---|
| `lot_exact` | Recall lot matches a lot in traceability records | Yes, lot-specific; list the stores that received or hold the lot |
| `gtin_exact` | GTIN matches the item, no lot data | Yes, item-level, with a note that lot scope is unknown |
| `supplier_exact` | Supplier matches, item not confirmed | Ops review only |
| `description_candidate` or `ai_candidate` | Text or AI match | Ops review only |
| `state_only` | Distribution states only, no item match | Ops review only; no store-specific claim |

Store scope comes from records, not from the alert text:

1. Lot-exact links use FSMA 204 lot genealogy. Forward trace from the recalled input lot to outgoing lots (`traceability_lot_genealogy` edges), then to the shipping events (`traceability_event_lot`) that name the receiving store location. If genealogy is broken, report the gap; do not assume the lot reached every store in a state.
2. Item-level links use shipments or receipts of the item in the period the recall covers, where the item master and receiving events exist.
3. When no shipment data exists, `distribution_states` may narrow the review to stores in those states. Label the result `state_only` and never present it as confirmed store exposure.

Handoff to `fsma-204-traceability-records`: lot genealogy, quarantine of broken edges, and the 24-hour export remain in that skill. This skill reads the resulting lot and shipment tables. It does not create genealogy edges.

## Review and audit

Store the candidate table with:

- alert key, item or lot key, match rule, score or rule version, and evidence text;
- reviewer role, decision, decision time, and reason;
- the list of stores notified, the notice text version, and the acknowledgment state.

Re-run matching when the item master, supplier aliases, or traceability lots change. A changed decision creates a new candidate version; it does not overwrite an earlier decision.

## Privacy and scope

- Recall data is public. Shipment and store-level data is operator data. Keep store-level exposure tables restricted to the operations and food-safety audience.
- Do not publish supplier-level exposure outside the operator. Partner sharing goes through `franchise-partner-data-sharing` and needs its own approval.
- Report by store and lot to the responsible team. Do not rank individual employees for recall response performance.
