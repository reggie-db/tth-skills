#!/usr/bin/env python3
"""Validate a POS canonical mapping contract and print a coverage report.

Structural problems always fail. Unresolved items (missing required mappings,
unreviewed mappings, unmapped source columns, missing unified-view policies,
unapproved status) are warnings with --allow-draft and errors for a deployable
contract. Use --matrix to print a canonical-field by source Markdown table.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = SKILL_DIR / "assets" / "canonical-model.json"

SEGMENTS = {"qsr", "c-store"}
STATUSES = {"draft", "approved", "retired"}
ORIGINS = {"direct_table", "conexxus_naxml_silver", "api_landing", "file_landing", "other"}
EVIDENCE = {"documentation", "sample", "profile", "inferred", "ai_suggested"}
CONFIDENCE = {"high", "medium", "low"}
REVIEW_STATES = {"proposed", "approved", "rejected"}
REVISION_POLICIES = {"monotonic_revision", "event_timestamp", "append_only"}
CORRECTION_MODES = {"append_events", "auto_cdc_type_1", "auto_cdc_type_2"}
REOPEN_POLICIES = {"same_check_new_revision", "linked_new_check", "not_supported"}
BUSINESS_DATE_POLICIES = {"mapped", "derived_from_cutover"}
UNIFIED_STRATEGIES = {"source_scoped", "source_precedence"}
SOURCE_OVERLAP = {"disjoint_locations", "possible_duplicate_checks"}
MAX_LISTED = 25
CLASSIFICATIONS = {"internal", "confidential", "restricted"}
TRANSFORM_ARGS = {
    "identity": [],
    "trim": [],
    "upper": [],
    "cast_string": [],
    "to_boolean": [],
    "to_date": [],
    "to_timestamp": ["timezone"],
    "to_decimal": ["scale"],
    "map_code": ["code_map", "unmapped_value"],
    "crosswalk": ["crosswalk_table"],
    "constant": ["value"],
}
NATURAL_KEY = {"location_id", "business_date", "source_check_id"}
REVISION_FIELD = {"monotonic_revision": "check.source_revision", "event_timestamp": "check.event_ts_utc"}
REQUIRED_PATHS = [
    "contract_id",
    "contract_version",
    "status",
    "owner",
    "canonical_model.model_version",
    "segment_scope",
    "rights.schema_use_confirmed",
    "privacy.restricted_canonical_fields",
    "source_overlap",
    "operations.cadence",
    "operations.stop_conditions",
    "sources",
]
FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "api_secret",
    "client_secret",
    "password",
    "access_token",
    "refresh_token",
    "private_key",
    "secret_value",
}
PLACEHOLDER_PREFIXES = ("replace_with", "replace.", "unresolved")
SLUG = re.compile(r"[a-z][a-z0-9_]{2,62}")
SEMVER = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
CUTOVER = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
TYPE = re.compile(r"(STRING|BOOLEAN|BIGINT|INT|DATE|TIMESTAMP|DECIMAL\(\d{1,2},\d{1,2}\))")
PAYMENT_PATH = re.compile(r"(?i)(^|[._])(pan|card_?number|account_?number|cvv2?|track[12]?|magstripe)([._]|$)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON POS mapping contract")
    parser.add_argument("--canonical-model", type=Path, default=DEFAULT_MODEL, help="Canonical model JSON")
    parser.add_argument("--allow-draft", action="store_true", help="Downgrade unresolved items to warnings")
    parser.add_argument("--matrix", action="store_true", help="Print the coverage matrix as Markdown")
    return parser.parse_args()


def get_path(value: Any, dotted_path: str) -> Any:
    current = value
    for part in dotted_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def walk(value: Any, path: str = "$") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            items.append((child_path, child))
            items.extend(walk(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(walk(child, f"{path}[{index}]"))
    return items


def check_model(model: Any) -> list[str]:
    """Validate the canonical model: keys reference real fields, types and classifications are known."""
    if not isinstance(model, dict) or not isinstance(model.get("entities"), dict):
        return ["Canonical model must be a JSON object with an entities object"]
    errors: list[str] = []
    entities = model["entities"]
    for entity, spec in entities.items():
        fields = spec.get("fields", {})
        pk = spec.get("primary_key", [])
        if not pk:
            errors.append(f"model.{entity}: primary_key is required")
        for column in pk:
            if column not in fields:
                errors.append(f"model.{entity}: primary key column {column} is not a field")
        for fk in spec.get("foreign_keys", []):
            columns = fk.get("columns", [])
            ref = fk.get("references")
            ref_columns = fk.get("referenced_columns", [])
            if ref not in entities:
                errors.append(f"model.{entity}: foreign key {fk.get('name')} references unknown entity {ref}")
                continue
            if len(columns) != len(ref_columns):
                errors.append(f"model.{entity}: foreign key {fk.get('name')} column counts differ")
            for column in columns:
                if column not in fields:
                    errors.append(f"model.{entity}: foreign key column {column} is not a field")
            for column in ref_columns:
                if column not in entities[ref].get("fields", {}):
                    errors.append(f"model.{entity}: foreign key references missing {ref}.{column}")
        for name, field in fields.items():
            if not TYPE.fullmatch(str(field.get("type", ""))):
                errors.append(f"model.{entity}.{name}: unsupported type {field.get('type')}")
            if field.get("classification") not in CLASSIFICATIONS:
                errors.append(f"model.{entity}.{name}: classification must be one of {sorted(CLASSIFICATIONS)}")
    return errors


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


def canonical_fields(model: dict) -> dict[str, dict]:
    return {
        f"{entity}.{name}": {**spec, "entity": entity, "field": name}
        for entity, entity_spec in model["entities"].items()
        for name, spec in entity_spec["fields"].items()
    }


def validate(contract: Any, model: Any, allow_draft: bool) -> tuple[list[str], list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []
    report: list[str] = []
    grid: dict[str, dict[str, str]] = {}

    def gate(message: str) -> None:
        (warnings if allow_draft else errors).append(message)

    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"], warnings, report, grid
    errors.extend(check_model(model))
    if errors:
        return errors, warnings, report, grid

    for path in REQUIRED_PATHS:
        value = get_path(contract, path)
        if value is None or value == "":
            errors.append(f"Missing required value: {path}")

    if get_path(contract, "canonical_model.model_version") != model.get("model_version"):
        errors.append("canonical_model.model_version does not match the canonical model file")
    if get_path(contract, "contract_version") and not SEMVER.fullmatch(str(get_path(contract, "contract_version"))):
        errors.append("contract_version must be semantic version text such as 1.0.0 or 0.1.0-draft")

    status = get_path(contract, "status")
    if status not in STATUSES:
        errors.append("status must be one of: " + ", ".join(sorted(STATUSES)))
    elif status != "approved":
        gate(f"status is {status}; a deployable contract must be approved")
    if get_path(contract, "rights.schema_use_confirmed") is not True:
        gate("rights.schema_use_confirmed must be true for a deployable contract")
    if not allow_draft and not get_path(contract, "approved_by"):
        errors.append("approved_by is required for a deployable contract")

    segments = get_path(contract, "segment_scope")
    if not isinstance(segments, list) or not segments or not set(segments) <= SEGMENTS:
        errors.append("segment_scope must be a non-empty array drawn from: qsr, c-store")

    for path, value in walk(contract):
        if path.rsplit(".", 1)[-1] in FORBIDDEN_SECRET_KEYS and value not in (None, "", [], {}):
            errors.append(f"Secret value field is forbidden: {path}")

    fields = canonical_fields(model)
    restricted = {name for name, spec in fields.items() if spec["classification"] == "restricted"}
    listed = get_path(contract, "privacy.restricted_canonical_fields")
    if not isinstance(listed, list):
        errors.append("privacy.restricted_canonical_fields must be an array")
        listed = []
    for name in sorted(restricted - set(listed)):
        errors.append(f"privacy.restricted_canonical_fields must list restricted field {name}")
    for name in listed:
        if name not in fields:
            errors.append(f"privacy.restricted_canonical_fields references unknown field {name}")

    sources = get_path(contract, "sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be a non-empty array")
        return errors, warnings, report, grid

    overlap = get_path(contract, "source_overlap")
    if overlap not in SOURCE_OVERLAP:
        errors.append("source_overlap must be one of: " + ", ".join(sorted(SOURCE_OVERLAP)))

    seen_ids: set[str] = set()
    scopes: dict[str, set[str]] = {}
    mapped_by: dict[str, list[str]] = defaultdict(list)
    policies_raw = contract.get("unified_view_policies") or []
    if not isinstance(policies_raw, list):
        errors.append("unified_view_policies must be an array")
        policies_raw = []

    for index, src in enumerate(sources):
        prefix = f"sources[{index}]"
        if not isinstance(src, dict):
            errors.append(f"{prefix} must be an object")
            continue
        source_id = src.get("source_id")
        if not isinstance(source_id, str) or not SLUG.fullmatch(source_id):
            errors.append(f"{prefix}.source_id must be 3-63 lowercase letters, numbers, or underscores")
            continue
        if source_id in seen_ids:
            errors.append(f"Duplicate source_id: {source_id}")
        seen_ids.add(source_id)
        if src.get("origin") not in ORIGINS:
            errors.append(f"{prefix}.origin must be one of: " + ", ".join(sorted(ORIGINS)))
        if not src.get("source_version"):
            errors.append(f"{prefix}.source_version is required")

        supported = src.get("supported_entities")
        if not isinstance(supported, list) or not supported:
            errors.append(f"{prefix}.supported_entities must be a non-empty array")
            supported = []
        for entity in supported:
            if entity not in model["entities"]:
                errors.append(f"{prefix}.supported_entities has unknown entity {entity}")

        keys = src.get("keys")
        if not isinstance(keys, dict):
            errors.append(f"{prefix}.keys must be an object")
            keys = {}
        if set(keys.get("check_natural_key") or []) != NATURAL_KEY:
            errors.append(f"{prefix}.keys.check_natural_key must be exactly location_id, business_date, source_check_id")
        if keys.get("revision_policy") not in REVISION_POLICIES:
            errors.append(f"{prefix}.keys.revision_policy must be one of: " + ", ".join(sorted(REVISION_POLICIES)))
        if keys.get("correction_mode") not in CORRECTION_MODES:
            errors.append(f"{prefix}.keys.correction_mode must be one of: " + ", ".join(sorted(CORRECTION_MODES)))
        if keys.get("reopen_policy") not in REOPEN_POLICIES:
            errors.append(f"{prefix}.keys.reopen_policy must be one of: " + ", ".join(sorted(REOPEN_POLICIES)))
        business_date_policy = keys.get("business_date_policy")
        if business_date_policy not in BUSINESS_DATE_POLICIES:
            errors.append(f"{prefix}.keys.business_date_policy must be one of: " + ", ".join(sorted(BUSINESS_DATE_POLICIES)))
        if business_date_policy == "derived_from_cutover" and not CUTOVER.fullmatch(
            str(keys.get("business_date_cutover_local", ""))
        ):
            errors.append(f"{prefix}.keys.business_date_cutover_local must be HH:mm when derived_from_cutover")

        mappings = src.get("mappings")
        if not isinstance(mappings, list):
            errors.append(f"{prefix}.mappings must be an array")
            mappings = []
        mapped: dict[str, dict] = {}
        source_paths: set[str] = set()
        for j, mapping in enumerate(mappings):
            mp = f"{prefix}.mappings[{j}]"
            if not isinstance(mapping, dict):
                errors.append(f"{mp} must be an object")
                continue
            canonical = mapping.get("canonical_field")
            if canonical not in fields:
                errors.append(f"{mp}: unknown canonical field {canonical}")
                continue
            if canonical in mapped:
                errors.append(f"{mp}: duplicate mapping for {canonical}")
            source_path = mapping.get("source_path")
            if not isinstance(source_path, str) or not source_path.strip():
                errors.append(f"{mp}.source_path is required")
                continue
            if PAYMENT_PATH.search(source_path):
                errors.append(f"{mp}: source path looks like card or account data; map a tokenized reference instead")
            transform = mapping.get("transform")
            if transform not in TRANSFORM_ARGS:
                errors.append(f"{mp}.transform must be one of: " + ", ".join(sorted(TRANSFORM_ARGS)))
            else:
                args = mapping.get("args") or {}
                for needed in TRANSFORM_ARGS[transform]:
                    if args.get(needed) in (None, "", {}, []):
                        errors.append(f"{mp}: transform {transform} requires args.{needed}")
                allowed = allowed_values_for(model, canonical)
                if transform == "map_code" and allowed:
                    # Unmapped source codes must land in an explicit bucket that is counted, never NULL.
                    unmapped_value = args.get("unmapped_value")
                    if unmapped_value and unmapped_value not in allowed:
                        errors.append(f"{mp}: args.unmapped_value {unmapped_value} must be an allowed {canonical} value (the unmapped bucket)")
                    code_map = args.get("code_map") if isinstance(args.get("code_map"), dict) else {}
                    for source_code, target in code_map.items():
                        if target not in allowed:
                            gate(f"{mp}: code_map sends {source_code} to {target}, which is not an allowed {canonical} value")
            if mapping.get("evidence") not in EVIDENCE:
                errors.append(f"{mp}.evidence must be one of: " + ", ".join(sorted(EVIDENCE)))
            if mapping.get("confidence") not in CONFIDENCE:
                errors.append(f"{mp}.confidence must be one of: " + ", ".join(sorted(CONFIDENCE)))
            review = mapping.get("review_status")
            if review not in REVIEW_STATES:
                errors.append(f"{mp}.review_status must be one of: " + ", ".join(sorted(REVIEW_STATES)))
            if review == "approved" and not mapping.get("reviewed_by"):
                errors.append(f"{mp}: an approved mapping requires reviewed_by (AI suggestions need a named reviewer)")
            if review != "approved":
                gate(f"{mp}: {canonical} is {review}, not approved")
            mapped[canonical] = mapping
            source_paths.add(source_path)

        waivers: dict[str, dict] = {}
        for w in src.get("waivers") or []:
            if not isinstance(w, dict) or w.get("canonical_field") not in fields or not w.get("reason"):
                errors.append(f"{prefix}.waivers entries need a known canonical_field and a reason")
            else:
                waivers[w["canonical_field"]] = w

        derived_business_date = business_date_policy == "derived_from_cutover"
        required_total = 0
        required_mapped = 0
        for name, spec in fields.items():
            if spec["entity"] not in supported:
                state = "n/a"
            elif spec.get("derived"):
                state = "derived"
            elif name in mapped:
                state = mapped[name]["review_status"]
            elif name in waivers:
                state = "waived"
            elif spec["required"] and not (derived_business_date and spec["field"] == "business_date"):
                state = "GAP"
            else:
                state = "-"
            grid.setdefault(name, {})[source_id] = state
            if spec["entity"] in supported and spec["required"] and not spec.get("derived"):
                if derived_business_date and spec["field"] == "business_date":
                    continue
                required_total += 1
                if name in mapped:
                    required_mapped += 1
                elif name not in waivers:
                    gate(f"{prefix} has no mapping for required {name}")

        for name, mapping in mapped.items():
            if mapping.get("transform") != "constant":
                mapped_by[name].append(source_id)

        scope = src.get("location_scope")
        if overlap == "disjoint_locations":
            if not isinstance(scope, list) or not scope:
                errors.append(f"{prefix}.location_scope is required when source_overlap is disjoint_locations")
            else:
                scopes[source_id] = set(scope)

        ignored: dict[str, dict] = {}
        for item in src.get("ignored_source_paths") or []:
            if not isinstance(item, dict) or not item.get("source_path") or not item.get("reason"):
                errors.append(f"{prefix}.ignored_source_paths entries need source_path and reason")
            else:
                ignored[item["source_path"]] = item
        inventory = src.get("inventory")
        if not isinstance(inventory, list):
            errors.append(f"{prefix}.inventory must be an array of source columns")
            inventory = []
        unmapped = [path for path in inventory if path not in source_paths and path not in ignored]
        if unmapped:
            gate(f"{prefix} has {len(unmapped)} unmapped source column(s): {', '.join(unmapped[:10])}")

        if "check" in supported:
            revision_policy = keys.get("revision_policy")
            sequence_field = REVISION_FIELD.get(revision_policy)
            if sequence_field and sequence_field not in mapped and sequence_field not in waivers:
                gate(f"{prefix} revision_policy {revision_policy} needs a mapping for {sequence_field}")
            if keys.get("correction_mode") in {"auto_cdc_type_1", "auto_cdc_type_2"} and sequence_field is None:
                errors.append(f"{prefix}: auto_cdc correction modes need a monotonic_revision or event_timestamp sequence")

        report.append(
            f"{source_id}: required coverage {required_mapped}/{required_total}, "
            f"approved {sum(1 for m in mapped.values() if m.get('review_status') == 'approved')}/{len(mapped)} mappings, "
            f"unmapped columns {len(unmapped)}"
        )

    policies: dict[str, dict] = {}
    for item in policies_raw:
        if not isinstance(item, dict) or item.get("canonical_field") not in fields:
            errors.append("unified_view_policies entries need a known canonical_field")
            continue
        policies[item["canonical_field"]] = item
        if item.get("strategy") not in UNIFIED_STRATEGIES:
            errors.append(f"unified_view_policies {item['canonical_field']}: strategy must be one of: " + ", ".join(sorted(UNIFIED_STRATEGIES)))
    if overlap == "disjoint_locations":
        names = sorted(scopes)
        for left_index, left in enumerate(names):
            for right in names[left_index + 1 :]:
                shared = scopes[left] & scopes[right]
                if shared:
                    errors.append(f"location_scope overlaps between {left} and {right}: {', '.join(sorted(shared))}")
    for name, sids in sorted(mapped_by.items()):
        if overlap == "disjoint_locations" or len(sids) < 2:
            continue
        policy = policies.get(name)
        if policy is None:
            gate(f"{name} is mapped by {', '.join(sids)}; add a unified_view_policies entry")
        elif policy.get("strategy") == "source_precedence":
            precedence = policy.get("precedence") or []
            if not set(sids) <= set(precedence):
                errors.append(f"unified_view_policies {name}: precedence must list every mapping source")
        report.append(f"unified view {name}: {len(sids)} sources ({'policy set' if policy else 'policy missing'})")

    if not allow_draft:
        for path, value in walk(contract):
            if isinstance(value, str) and value.strip().lower().startswith(PLACEHOLDER_PREFIXES):
                errors.append(f"Placeholder or unresolved value: {path}")

    return errors, warnings, report, grid


def matrix_markdown(grid: dict[str, dict[str, str]]) -> str:
    if not grid:
        return ""
    source_ids = sorted({sid for row in grid.values() for sid in row})
    lines = ["| canonical field | " + " | ".join(source_ids) + " |", "|---|" + "---|" * len(source_ids)]
    for name, row in grid.items():
        states = [row.get(sid, "n/a") for sid in source_ids]
        if all(state in {"n/a", "-"} for state in states):
            continue
        lines.append(f"| {name} | " + " | ".join(states) + " |")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    try:
        contract = json.loads(args.contract.read_text(encoding="utf-8"))
        model = json.loads(args.canonical_model.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        print(f"File not found: {error.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors, warnings, report, grid = validate(contract, model, allow_draft=args.allow_draft)
    if errors:
        print("POS mapping contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    if warnings:
        print(f"Unresolved items ({len(warnings)}), resolve before deployment:", file=sys.stderr)
        for warning in warnings[:MAX_LISTED]:
            print(f"- {warning}", file=sys.stderr)
        if len(warnings) > MAX_LISTED:
            print(f"- ... {len(warnings) - MAX_LISTED} more", file=sys.stderr)
    print("Coverage report:")
    for line in report:
        print(f"- {line}")
    if args.matrix:
        print()
        print(matrix_markdown(grid))
    print(f"POS mapping contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
