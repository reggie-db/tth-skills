#!/usr/bin/env python3
"""Propose source-to-canonical mappings and key candidates from a column profile.

Input is a profile JSON exported by profile_source_columns.sql. Values appear only as
SHA-256 hashes, never as raw data. Output is a JSON document of proposals for human
review. Every proposal has evidence "inferred" and review_status "proposed". Nothing
here approves a mapping or writes to a workspace.

Rules, applied to each canonical field and source column:
1. Restricted names (card, PAN, CVV, track, token, bank or account, employee, cashier,
   customer, loyalty, member) are never scored or hashed. They are listed by name only in
   "restricted_columns" and need a manual, reviewed mapping.
2. Type categories must match (string, numeric, date, timestamp, boolean). A mismatch is
   never a proposal. It is listed in "rejected_candidates" with the reason.
3. Name evidence is one of: exact normalized name (1.0), curated synonym (0.95), or a shared
   non-generic token (partial match, 0.5 to 0.8). No shared token means no evidence.
   Generic tokens such as at, utc, id, no, code, name, or amount never count as shared.
4. A canonical field with allowed_values is a code field. Its proposal uses map_code, needs
   a code map and an unmapped bucket, and is always low confidence.
5. Confidence is medium only for an exact or synonym name match with no tie and no code map.
   Every other proposal carries review_flags (ambiguous, partial_name_match,
   code_map_required, low_confidence).

Profile shape:
{
  "source_id": "vendor_a_v1",
  "tables": [
    {"table": "orders", "row_count": 1200, "columns": [
      {"name": "ticket_no", "data_type": "string", "distinct_count": 900,
       "null_fraction": 0.0, "value_hashes": ["<sha256>", "..."]}
    ]}
  ]
}
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from itertools import permutations
from pathlib import Path
from typing import Any


SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = SKILL_DIR / "assets" / "canonical-model.json"

MIN_SCORE = 0.6
TOP_N = 3
CONTAINMENT_THRESHOLD = 0.95
MIN_HASHES_FOR_KEY = 5

# Generic naming synonyms. Matches are a hint for a reviewer, never an approval.
SYNONYMS: dict[str, set[str]] = {
    "source_check_id": {"check_number", "check_no", "ticket", "ticket_no", "ticket_number", "order_id", "transaction_id", "check_id"},
    "event_ts_utc": {"updated_at", "modified_at", "last_modified", "event_time", "event_ts", "update_time"},
    "source_revision": {"revision", "version", "sequence_no", "seq", "revision_no", "rev", "rev_no"},
    "total_amount": {"total", "grand_total", "net_total", "amount_total", "total_amount"},
    "tender_type_code": {"tender_type", "payment_type", "tender_code", "payment_method"},
    "tender_amount": {"payment_amount", "tendered", "amount_tendered"},
    "item_source_id": {"item_code", "item_id", "sku", "plu", "product_code"},
    "line_number": {"line_no", "item_seq", "line_seq", "sequence"},
    "business_date": {"business_day", "store_day", "operating_date", "sales_date"},
    "location_id": {"site_id", "store_id", "location_code", "site_code"},
    "extended_amount": {"line_total", "ext_amount", "amount", "line_amount"},
    "quantity": {"qty", "units", "count"},
    "unit_price": {"price", "unit_amount"},
    "tax_amount": {"tax", "tax_total"},
    "channel_code": {"order_type", "channel", "service_type"},
}

# Tokens that carry no identity on their own. They never create name evidence.
GENERIC_TOKENS = {"at", "utc", "id", "no", "num", "number", "code", "name", "amount", "date", "time", "ts", "count", "is", "flag", "source", "value", "seq"}

# A column with any of these tokens is restricted. It is never scored, hashed, or named in proposals.
RESTRICTED_TOKENS = {
    "pan", "card", "cvv", "cvc", "track", "magstripe", "token", "account", "acct", "iban", "routing",
    "bank", "cashier", "employee", "staff", "badge", "operator", "user", "authorized", "actor",
    "password", "secret", "phone", "email", "loyalty", "member", "customer", "ssn",
}

TYPE_CATEGORY_FOR_CANONICAL = {
    "STRING": "string",
    "BOOLEAN": "boolean",
    "BIGINT": "numeric",
    "INT": "numeric",
    "DATE": "date",
    "TIMESTAMP": "timestamp",
}
TRANSFORM_FOR_CATEGORY = {
    "string": "trim",
    "boolean": "to_boolean",
    "date": "to_date",
    "timestamp": "to_timestamp",
}
ARGS_REQUIRED = {
    "map_code": ["code_map", "unmapped_value"],
    "to_decimal": ["scale"],
    "to_timestamp": ["timezone"],
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile", type=Path, help="Profile JSON from profile_source_columns.sql")
    parser.add_argument("--canonical-model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="Write JSON to this path instead of stdout")
    return parser.parse_args()


def normalize(name: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-z0-9]+", "_", spaced.lower()).strip("_")


def leaf(name: str) -> str:
    return normalize(name.split(".")[-1])


def source_category(data_type: str) -> str:
    lowered = data_type.lower()
    if lowered.startswith("decimal") or lowered in {"int", "integer", "bigint", "long", "short", "double", "float", "number"}:
        return "numeric"
    if lowered.startswith("date"):
        return "date"
    if lowered.startswith("timestamp"):
        return "timestamp"
    if lowered in {"boolean", "bool"}:
        return "boolean"
    return "string"


def canonical_category(canonical_type: str) -> str:
    if canonical_type.startswith("DECIMAL"):
        return "numeric"
    return TYPE_CATEGORY_FOR_CANONICAL.get(canonical_type, "string")


def canonical_transform(canonical_type: str) -> str:
    if canonical_type.startswith("DECIMAL"):
        return "to_decimal"
    category = canonical_category(canonical_type)
    if category == "numeric":
        return "identity"
    return TRANSFORM_FOR_CATEGORY.get(category, "trim")


def allowed_values_for(model: dict, field_name: str) -> list[str]:
    """Allowed code values for entity.field, following a single-column foreign key to its referenced code field."""
    entity, field = field_name.split(".", 1)
    spec = model["entities"][entity]["fields"][field]
    if spec.get("allowed_values"):
        return spec["allowed_values"]
    for fk in model["entities"][entity].get("foreign_keys", []):
        if fk.get("columns") == [field] and len(fk.get("referenced_columns", [])) == 1:
            return allowed_values_for(model, f"{fk['references']}.{fk['referenced_columns'][0]}")
    return []


def is_restricted(column_name: str) -> bool:
    return bool(set(normalize(column_name).split("_")) & RESTRICTED_TOKENS)


def tokens(name: str) -> set[str]:
    return {part for part in name.split("_") if part} - GENERIC_TOKENS


def name_match(source_leaf: str, canonical_leaf: str) -> tuple[str | None, float]:
    """Return (match kind, name score). A partial match scores 0.5 to 0.8 and needs a shared non-generic token."""
    if source_leaf == canonical_leaf:
        return "exact", 1.0
    if source_leaf in SYNONYMS.get(canonical_leaf, set()):
        return "synonym", 0.95
    source_tokens = tokens(source_leaf)
    canonical_tokens = tokens(canonical_leaf)
    shared = source_tokens & canonical_tokens
    if not shared:
        return None, 0.0
    jaccard = len(shared) / len(source_tokens | canonical_tokens)
    return "partial_token", round(0.5 + 0.3 * jaccard, 4)


def type_fit(canonical_type: str, data_type: str) -> tuple[float, str, str]:
    """Return (fit, transform hint, rejection reason). Fit is 1.0 for a category match and 0.0 otherwise."""
    wanted = canonical_category(canonical_type)
    actual = source_category(data_type)
    if actual == wanted:
        return 1.0, canonical_transform(canonical_type), ""
    return 0.0, "review_required", f"type_incompatible: source {actual} cannot map to canonical {wanted}"


def propose(profile: dict, model: dict) -> tuple[list[dict], list[dict], list[str]]:
    canonical = [
        (f"{entity}.{name}", spec)
        for entity, entity_spec in model["entities"].items()
        for name, spec in entity_spec["fields"].items()
        if not spec.get("derived")
    ]
    columns: list[tuple[str, dict]] = []
    restricted: list[str] = []
    for table in profile.get("tables", []):
        for column in table.get("columns", []):
            if is_restricted(column["name"]):
                restricted.append(f"{table['table']}.{column['name']}")
                continue
            columns.append((table["table"], column))

    proposals: list[dict] = []
    rejected: list[dict] = []
    for field_name, spec in canonical:
        canonical_leaf = normalize(field_name.split(".", 1)[1])
        code_field = bool(allowed_values_for(model, field_name))
        pool: list[dict] = []
        for table_name, column in columns:
            match, names = name_match(normalize(column["name"]), canonical_leaf)
            if match is None:
                continue
            source_path = f"{table_name}.{column['name']}"
            fit, hint, reason = type_fit(spec["type"], column.get("data_type", "string"))
            if fit == 0.0:
                rejected.append({"canonical_field": field_name, "source_path": source_path, "reason": reason})
                continue
            score = round(0.8 * names + 0.2 * fit, 4)
            if score < MIN_SCORE:
                continue
            pool.append(
                {
                    "source_path": source_path,
                    "score": score,
                    "name_match": match,
                    "transform": "map_code" if code_field else hint,
                }
            )
        if not pool:
            continue
        pool.sort(key=lambda item: (-item["score"], item["source_path"]))
        best, alternatives = pool[0], pool[1:TOP_N]
        ambiguous = bool(alternatives) and alternatives[0]["score"] == best["score"]
        confident = best["name_match"] in {"exact", "synonym"} and not ambiguous and not code_field
        flags: list[str] = []
        if ambiguous:
            flags.append("ambiguous")
        if best["name_match"] == "partial_token":
            flags.append("partial_name_match")
        if code_field:
            flags.append("code_map_required")
        if not confident:
            flags.append("low_confidence")
        proposals.append(
            {
                "canonical_field": field_name,
                "source_path": best["source_path"],
                "transform": best["transform"],
                "args_required": ARGS_REQUIRED.get(best["transform"], []),
                "args": {},
                "evidence": "inferred",
                "confidence": "medium" if confident else "low",
                "review_status": "proposed",
                "reviewed_by": "",
                "score": best["score"],
                "name_match": best["name_match"],
                "ambiguous": ambiguous,
                "review_flags": flags,
                "alternatives": [item["source_path"] for item in alternatives],
            }
        )
    return proposals, rejected, restricted


def key_candidates(profile: dict) -> list[dict]:
    """Find column pairs whose hashed distinct values are contained in another table's column."""
    columns = []
    for table in profile.get("tables", []):
        for column in table.get("columns", []):
            if is_restricted(column["name"]):
                continue
            hashes = set(column.get("value_hashes") or [])
            if len(hashes) >= MIN_HASHES_FOR_KEY:
                columns.append((f"{table['table']}.{column['name']}", hashes, column.get("distinct_count") or len(hashes), table["table"]))

    found = []
    for (child, child_hashes, child_distinct, child_table), (parent, parent_hashes, parent_distinct, parent_table) in permutations(columns, 2):
        if child_table == parent_table:
            continue
        shared = len(child_hashes & parent_hashes)
        containment = shared / len(child_hashes)
        if containment >= CONTAINMENT_THRESHOLD and parent_distinct >= child_distinct:
            found.append(
                {
                    "child": child,
                    "parent": parent,
                    "containment": round(containment, 4),
                    "status": "candidate_foreign_key",
                    "note": "Confirm with the source owner. Value overlap does not prove a relationship.",
                }
            )
    found.sort(key=lambda item: (-item["containment"], item["child"], item["parent"]))
    return found


def main() -> int:
    args = parse_args()
    try:
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        model = json.loads(args.canonical_model.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        print(f"File not found: {error.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    proposals, rejected, restricted = propose(profile, model)
    result: dict[str, Any] = {
        "source_id": profile.get("source_id", ""),
        "proposals": proposals,
        "rejected_candidates": rejected,
        "restricted_columns": restricted,
        "key_candidates": key_candidates(profile),
        "notes": [
            "Proposals are inferred from names and types only. Review each one before adding it to the mapping contract.",
            "Rows with review_flags need a reviewer decision. Code fields need a code map and an unmapped bucket.",
            "Restricted columns are listed by name only. Map them by hand from an approved vault reference, if at all.",
            "Key candidates come from hashed value overlap and need source-owner confirmation.",
            "This output never sets review_status to approved.",
        ],
    }
    text = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {len(result['proposals'])} proposals to {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
