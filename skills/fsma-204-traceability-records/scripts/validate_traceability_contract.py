#!/usr/bin/env python3
"""Validate an FSMA 204 traceability implementation contract."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


STATUSES = {"draft", "approved", "retired"}
APPLICABILITY_STATUSES = {"unresolved", "in_scope", "partially_in_scope", "out_of_scope"}
SUPPORTED_CTES = {"receiving", "shipping", "transformation", "receiving_from_exempt"}
REASSIGNMENT_POLICIES = {"prohibited", "assign_only_when_legally_required_and_approved"}
UNKNOWN_VALUE_POLICIES = {"quarantine", "preserve_source", "reject_batch"}
CORRECTION_MODES = {"append_superseding_version", "append_correction_event"}
PLACEHOLDER_PREFIXES = ("replace_with", "unresolved")
SEMVER_PATTERN = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
SECRET_KEY_PATTERN = re.compile(r"(?:^|_)(?:password|passwd|token|api_key|access_key|private_key|secret)(?:$|_)")
TOKEN_VALUE_PATTERNS = (
    re.compile(r"\bdapi[a-zA-Z0-9]{20,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)

COMMON_FIELDS = {
    "event_id",
    "event_date",
    "tlc",
    "quantity",
    "unit_of_measure",
    "product_id_or_description",
    "tlc_source_location_or_reference",
    "reference_document_type",
    "reference_document_number",
    "source_record_id",
}
REQUIRED_FIELDS = {
    "receiving": COMMON_FIELDS | {"immediate_previous_source_location", "receiving_location"},
    "shipping": COMMON_FIELDS | {"immediate_subsequent_recipient_location", "shipping_location"},
    "receiving_from_exempt": COMMON_FIELDS
    | {"immediate_previous_source_location", "receiving_location"},
    "transformation": {
        "event_id",
        "event_date",
        "input_tlc",
        "input_quantity",
        "input_unit_of_measure",
        "input_product_id_or_description",
        "output_tlc",
        "output_quantity",
        "output_unit_of_measure",
        "output_product_id_or_description",
        "transformation_location",
        "tlc_source_location_or_reference",
        "reference_document_type",
        "reference_document_number",
        "source_record_id",
    },
}
REQUIRED_GENEALOGY_FIELDS = {
    "edge_id",
    "input_lot_key",
    "output_lot_key",
    "source_evidence_reference",
    "cycle_check_required",
}
REQUIRED_CANONICAL_TABLES = {
    "event",
    "event_lot",
    "lot",
    "lot_genealogy",
    "location",
    "product",
    "reference_document",
    "quarantine",
    "export_request",
    "export_manifest",
}
REQUIRED_PROHIBITED_INFERENCES = {
    "tlc",
    "quantity",
    "unit_of_measure",
    "event_date",
    "location",
    "transformation",
    "exemption",
    "ftl_status",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON traceability contract")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow draft status, placeholders, and unresolved approval decisions",
    )
    return parser.parse_args()


def get_path(value: Any, dotted_path: str) -> Any:
    current = value
    for part in dotted_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def walk(value: Any, path: str = "$") -> list[tuple[str, str, Any]]:
    items: list[tuple[str, str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            items.append((child_path, key, child))
            items.extend(walk(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(walk(child, f"{path}[{index}]"))
    return items


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_placeholder(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower().startswith(PLACEHOLDER_PREFIXES)


def valid_https_url(value: Any) -> bool:
    if not is_nonempty_string(value):
        return False
    try:
        parsed = urlparse(value)
        return (
            parsed.scheme == "https"
            and bool(parsed.netloc)
            and parsed.username is None
            and parsed.password is None
        )
    except ValueError:
        return False


def has_url_credentials(value: str) -> bool:
    if "://" not in value:
        return False
    try:
        parsed = urlparse(value)
        return parsed.username is not None or parsed.password is not None
    except ValueError:
        return False


def valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def validate(contract: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    required_paths = [
        "contract_id",
        "contract_version",
        "status",
        "owner",
        "regulatory_snapshot.rule_citation",
        "regulatory_snapshot.rule_url",
        "regulatory_snapshot.ftl_url",
        "regulatory_snapshot.sortable_spreadsheet_url",
        "regulatory_snapshot.compliance_timing_summary",
        "regulatory_snapshot.applicability_status",
        "regulatory_snapshot.legal_owner",
        "regulatory_snapshot.food_safety_owner",
        "scope.ctes",
        "tlc_policy.preserve_source_tlc",
        "tlc_policy.reassignment_policy",
        "canonical_tables",
        "event_mappings",
        "quality.unknown_value_policy",
        "quality.correction_mode",
        "document_extraction.prohibited_inferences",
        "export.response_sla_hours",
        "export.template_url",
        "export.manifest_table",
        "operations.stop_conditions",
    ]
    for path in required_paths:
        value = get_path(contract, path)
        if value is None or value == "":
            errors.append(f"Missing required value: {path}")

    status = get_path(contract, "status")
    if status not in STATUSES:
        errors.append("status must be draft, approved, or retired")
    version = get_path(contract, "contract_version")
    if isinstance(version, str) and not SEMVER_PATTERN.fullmatch(version):
        errors.append("contract_version must be semantic version text such as 1.0.0 or 0.1.0-draft")

    applicability = get_path(contract, "regulatory_snapshot.applicability_status")
    if applicability not in APPLICABILITY_STATUSES:
        errors.append("regulatory_snapshot.applicability_status is unsupported")

    for path in (
        "regulatory_snapshot.rule_url",
        "regulatory_snapshot.ftl_url",
        "regulatory_snapshot.sortable_spreadsheet_url",
        "export.template_url",
    ):
        value = get_path(contract, path)
        if value is not None and not valid_https_url(value):
            errors.append(f"{path} must be an HTTPS URL without embedded credentials")

    ctes = get_path(contract, "scope.ctes")
    if not isinstance(ctes, list) or not ctes:
        errors.append("scope.ctes must be a non-empty array")
        scoped_ctes: set[str] = set()
    else:
        scoped_ctes = {value for value in ctes if isinstance(value, str)}
        unsupported = scoped_ctes - SUPPORTED_CTES
        if unsupported:
            errors.append("Unsupported CTEs: " + ", ".join(sorted(unsupported)))
        if len(scoped_ctes) != len(ctes):
            errors.append("scope.ctes must contain unique string values")

    if get_path(contract, "tlc_policy.preserve_source_tlc") is not True:
        errors.append("tlc_policy.preserve_source_tlc must be true")
    if get_path(contract, "tlc_policy.reassignment_policy") not in REASSIGNMENT_POLICIES:
        errors.append(
            "tlc_policy.reassignment_policy must prohibit reassignment or limit assignment to an approved legally required scenario"
        )
    if get_path(contract, "tlc_policy.aliases_preserved_separately") is not True:
        errors.append("tlc_policy.aliases_preserved_separately must be true")

    tables = get_path(contract, "canonical_tables")
    if not isinstance(tables, dict):
        errors.append("canonical_tables must be an object")
    else:
        missing_tables = sorted(REQUIRED_CANONICAL_TABLES - set(tables))
        if missing_tables:
            errors.append("Missing canonical table keys: " + ", ".join(missing_tables))
        for key in REQUIRED_CANONICAL_TABLES & set(tables):
            if not is_nonempty_string(tables[key]):
                errors.append(f"canonical_tables.{key} must be non-empty")

    mappings = get_path(contract, "event_mappings")
    mapped_ctes: set[str] = set()
    if not isinstance(mappings, list) or not mappings:
        errors.append("event_mappings must be a non-empty array")
    else:
        for index, mapping in enumerate(mappings):
            if not isinstance(mapping, dict):
                errors.append(f"event_mappings[{index}] must be an object")
                continue
            cte = mapping.get("cte")
            if cte not in SUPPORTED_CTES:
                errors.append(f"event_mappings[{index}].cte is unsupported")
                continue
            if cte in mapped_ctes:
                errors.append(f"Duplicate event mapping for CTE: {cte}")
            mapped_ctes.add(cte)
            for key in ("source_name", "source_object", "grain"):
                if not is_nonempty_string(mapping.get(key)):
                    errors.append(f"event_mappings[{index}].{key} is required")
            fields = mapping.get("fields")
            if not isinstance(fields, dict):
                errors.append(f"event_mappings[{index}].fields must be an object")
            else:
                missing_fields = sorted(REQUIRED_FIELDS[cte] - set(fields))
                if missing_fields:
                    errors.append(f"{cte} mapping is missing KDE fields: " + ", ".join(missing_fields))
                for key in REQUIRED_FIELDS[cte] & set(fields):
                    if not is_nonempty_string(fields[key]):
                        errors.append(f"{cte} mapping field {key} must be non-empty")
            if cte == "transformation":
                genealogy = mapping.get("genealogy")
                if not isinstance(genealogy, dict):
                    errors.append("transformation mapping requires a genealogy object")
                else:
                    missing = sorted(REQUIRED_GENEALOGY_FIELDS - set(genealogy))
                    if missing:
                        errors.append("transformation genealogy is missing: " + ", ".join(missing))
                    for key in REQUIRED_GENEALOGY_FIELDS - {"cycle_check_required"}:
                        if key in genealogy and not is_nonempty_string(genealogy[key]):
                            errors.append(f"transformation genealogy {key} must be non-empty")
                    if genealogy.get("cycle_check_required") is not True:
                        errors.append("transformation genealogy cycle_check_required must be true")

    missing_mappings = scoped_ctes - mapped_ctes
    if missing_mappings:
        errors.append("Missing event mappings for scoped CTEs: " + ", ".join(sorted(missing_mappings)))
    extra_mappings = mapped_ctes - scoped_ctes
    if extra_mappings:
        errors.append("Event mappings exist outside scope.ctes: " + ", ".join(sorted(extra_mappings)))

    if get_path(contract, "quality.unknown_value_policy") not in UNKNOWN_VALUE_POLICIES:
        errors.append("quality.unknown_value_policy is unsupported")
    if get_path(contract, "quality.correction_mode") not in CORRECTION_MODES:
        errors.append("quality.correction_mode must preserve superseded evidence")
    for path in ("quality.preserve_rejected_records", "quality.reconciliation_required"):
        if get_path(contract, path) is not True:
            errors.append(f"{path} must be true")

    prohibited = get_path(contract, "document_extraction.prohibited_inferences")
    if not isinstance(prohibited, list):
        errors.append("document_extraction.prohibited_inferences must be an array")
    else:
        missing = REQUIRED_PROHIBITED_INFERENCES - set(prohibited)
        if missing:
            errors.append("document extraction must prohibit inference of: " + ", ".join(sorted(missing)))
    for path in (
        "document_extraction.deterministic_parsing_first",
        "document_extraction.source_documents_preserved",
        "document_extraction.human_review_required_for_uncertain_values",
    ):
        if get_path(contract, path) is not True:
            errors.append(f"{path} must be true")

    sla = get_path(contract, "export.response_sla_hours")
    if not isinstance(sla, int) or isinstance(sla, bool) or sla < 1 or sla > 24:
        errors.append("export.response_sla_hours must be an integer from 1 through 24")
    for path in (
        "export.request_scope_required",
        "export.verify_current_template_before_export",
        "export.human_approval_required_before_delivery",
    ):
        if get_path(contract, path) is not True:
            errors.append(f"{path} must be true")
    rules = get_path(contract, "export.reconciliation_rules")
    if not isinstance(rules, list) or not rules:
        errors.append("export.reconciliation_rules must be a non-empty array")
    if get_path(contract, "sharing.broaden_source_permissions") is not False:
        errors.append("sharing.broaden_source_permissions must be false")

    for path, key, value in walk(contract):
        key_lower = key.lower()
        if "reference" not in key_lower and SECRET_KEY_PATTERN.search(key_lower):
            if value not in (None, "", [], {}):
                errors.append(f"Plaintext secret-like field is not allowed: {path}")
        if isinstance(value, str):
            if has_url_credentials(value):
                errors.append(f"Embedded URL credentials are not allowed: {path}")
            for pattern in TOKEN_VALUE_PATTERNS:
                if pattern.search(value):
                    errors.append(f"Plaintext credential material is not allowed: {path}")

    if not allow_draft:
        if status != "approved":
            errors.append("Deployable contracts must have status approved")
        for path in ("approved_by", "regulatory_snapshot.legal_owner", "regulatory_snapshot.food_safety_owner"):
            if not is_nonempty_string(get_path(contract, path)):
                errors.append(f"Deployable contracts require {path}")
        if applicability not in {"in_scope", "partially_in_scope"}:
            errors.append("Deployable contracts require a resolved in-scope applicability decision")
        if get_path(contract, "regulatory_snapshot.exemptions_reviewed") is not True:
            errors.append("Deployable contracts require regulatory_snapshot.exemptions_reviewed true")
        if not valid_iso_date(get_path(contract, "regulatory_snapshot.verified_on")):
            errors.append("Deployable contracts require regulatory_snapshot.verified_on as YYYY-MM-DD")
        for path in (
            "regulatory_snapshot.applicability_basis_reference",
            "regulatory_snapshot.retention_policy_reference",
            "scope.covered_products_reference",
            "scope.ftl_determination_owner",
            "tlc_policy.assignment_authority_reference",
            "export.owner",
            "export.reviewer",
            "export.approved_delivery_channel_reference",
            "operations.quarantine_owner",
            "operations.deadline_alert_reference",
        ):
            if not is_nonempty_string(get_path(contract, path)):
                errors.append(f"Deployable contracts require {path}")
        for path in ("scope.legal_entities", "scope.facilities", "scope.source_systems"):
            value = get_path(contract, path)
            if not isinstance(value, list) or not value:
                errors.append(f"Deployable contracts require a non-empty {path} array")
        if "receiving_from_exempt" in scoped_ctes and not is_nonempty_string(
            get_path(contract, "tlc_policy.receiving_from_exempt_policy_reference")
        ):
            errors.append("receiving_from_exempt requires an approved TLC policy reference")
        for path, _, value in walk(contract):
            if is_placeholder(value):
                errors.append(f"Placeholder is not allowed in a deployable contract: {path}")

    return sorted(set(errors))


def main() -> int:
    args = parse_args()
    try:
        contract = json.loads(args.contract.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Contract not found: {args.contract}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors = validate(contract, args.allow_draft)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    mode = "draft structure" if args.allow_draft else "approved deployment contract"
    print(f"Valid {mode}: {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
