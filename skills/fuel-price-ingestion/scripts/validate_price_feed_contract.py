#!/usr/bin/env python3
"""Validate a fuel price feed contract without dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SOURCE_TYPES = {
    "public_government_api",
    "public_agency_file",
    "licensed_retail_survey_feed",
    "licensed_rack_feed",
    "retailer_pos_export",
    "retailer_price_sign_export",
}
COLLECTION_MODES = {"managed_connector", "poll", "webhook", "file_delivery", "bounded_batch"}
CREDENTIAL_REFERENCE_TYPES = {"uc_connection", "secret_scope", "external_secret_manager", "workload_identity", "none_public"}
PRICE_TYPES = {"street_posted", "rack", "retail_survey_average"}
GRADES = {"regular", "midgrade", "premium", "diesel", "e85"}
CANONICAL_UNIT = "usd_per_gallon"
SOURCE_UNITS = {"usd_per_gallon", "usd_per_liter", "cents_per_gallon"}
PADD_CODES = {"1", "1A", "1B", "1C", "2", "3", "4", "5"}
OBSERVED_AT_SEMANTICS = {"source_observed", "source_effective", "source_published"}
GRADE_MAPPING_BASES = {"source_documentation", "sample_payload", "name_inferred"}
GRADE_MAPPING_STATUSES = {"proposed", "approved"}
SUPERSEDED_COPY_POLICIES = {"treat_as_superseded", "route_to_conflict", "unresolved"}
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
# Guardrails that must be literally false in every contract, draft or deployable.
REQUIRED_FALSE_GUARDRAILS = (
    "competitor_facing_output",
    "automated_price_action",
    "shares_own_pricing_intentions",
    "automated_competitor_matching",
)
ISO_DURATION = re.compile(r"^P(?!$)(\d+D)?(T(?=\d)(\d+H)?(\d+M)?(\d+S)?)?$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG = re.compile(r"[a-z][a-z0-9_]{2,62}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON price feed contract")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow unresolved decisions, placeholders, and unconfirmed data rights",
    )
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


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_guardrails(contract: dict[str, Any], errors: list[str]) -> None:
    guardrails = get_path(contract, "guardrails")
    if not isinstance(guardrails, dict):
        errors.append("guardrails object is required")
        return
    for key in REQUIRED_FALSE_GUARDRAILS:
        if guardrails.get(key) is not False:
            errors.append(f"guardrails.{key} must be false; price outputs are decision support only")


def validate_canonical(contract: dict[str, Any], errors: list[str]) -> None:
    canonical = get_path(contract, "canonical")
    if not isinstance(canonical, dict):
        errors.append("canonical object is required")
        return

    if canonical.get("unit") != CANONICAL_UNIT:
        errors.append(f"canonical.unit must be {CANONICAL_UNIT}")

    currency = canonical.get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        errors.append("canonical.currency must be an ISO 4217 three-letter code")

    price_types = canonical.get("price_types")
    if not isinstance(price_types, list) or not price_types:
        errors.append("canonical.price_types must be a non-empty array")
    else:
        for price_type in price_types:
            if price_type not in PRICE_TYPES:
                errors.append(f"canonical.price_types contains unknown value: {price_type}")

    mappings = canonical.get("grade_mappings")
    if not isinstance(mappings, list) or not mappings:
        errors.append("canonical.grade_mappings must be a non-empty array")
    else:
        seen: set[str] = set()
        for index, mapping in enumerate(mappings):
            if not isinstance(mapping, dict):
                errors.append(f"canonical.grade_mappings[{index}] must be an object")
                continue
            source_grade = mapping.get("source_grade")
            canonical_grade = mapping.get("canonical_grade")
            if not source_grade:
                errors.append(f"canonical.grade_mappings[{index}].source_grade is required")
            elif source_grade in seen:
                errors.append(f"canonical.grade_mappings duplicates source_grade: {source_grade}")
            else:
                seen.add(source_grade)
            if canonical_grade not in GRADES:
                errors.append(
                    f"canonical.grade_mappings[{index}].canonical_grade must be one of: "
                    + ", ".join(sorted(GRADES))
                )
            basis = mapping.get("mapping_basis")
            status = mapping.get("mapping_status")
            if basis not in GRADE_MAPPING_BASES:
                errors.append(
                    f"canonical.grade_mappings[{index}].mapping_basis must be one of: "
                    + ", ".join(sorted(GRADE_MAPPING_BASES))
                )
            if status not in GRADE_MAPPING_STATUSES:
                errors.append(f"canonical.grade_mappings[{index}].mapping_status must be proposed or approved")
            if status == "approved" and basis == "name_inferred" and not mapping.get("approved_by"):
                errors.append(
                    f"canonical.grade_mappings[{index}] is name_inferred and approved, so approved_by is required"
                )

    conversions = canonical.get("unit_conversions", [])
    if not isinstance(conversions, list):
        errors.append("canonical.unit_conversions must be an array")
        conversions = []
    converted_units: set[str] = set()
    for index, conversion in enumerate(conversions):
        if not isinstance(conversion, dict):
            errors.append(f"canonical.unit_conversions[{index}] must be an object")
            continue
        from_unit = conversion.get("from_unit")
        if from_unit not in SOURCE_UNITS or from_unit == CANONICAL_UNIT:
            errors.append(f"canonical.unit_conversions[{index}].from_unit must be a non-canonical source unit")
        if conversion.get("to_unit") != CANONICAL_UNIT:
            errors.append(f"canonical.unit_conversions[{index}].to_unit must be {CANONICAL_UNIT}")
        factor = conversion.get("factor")
        if not is_number(factor) or factor <= 0:
            errors.append(f"canonical.unit_conversions[{index}].factor must be a positive number")
        effective_from = conversion.get("effective_from")
        if not isinstance(effective_from, str) or not ISO_DATE.match(effective_from):
            errors.append(f"canonical.unit_conversions[{index}].effective_from must be YYYY-MM-DD")
        if isinstance(from_unit, str):
            converted_units.add(from_unit)

    geography = canonical.get("geography_keys")
    if not isinstance(geography, list) or not geography:
        errors.append("canonical.geography_keys must list at least one of: state, padd, h3")
    else:
        for key in geography:
            if key not in {"state", "padd", "h3"}:
                errors.append(f"canonical.geography_keys contains unknown value: {key}")

    for padd in canonical.get("padd_codes_in_scope", []):
        if padd not in PADD_CODES:
            errors.append(f"canonical.padd_codes_in_scope contains unknown PADD code: {padd}")


def validate_feed(contract: dict[str, Any], errors: list[str]) -> None:
    feed = get_path(contract, "feed")
    if not isinstance(feed, dict):
        errors.append("feed object is required")
        return

    source_unit = feed.get("source_unit")
    if source_unit not in SOURCE_UNITS:
        errors.append("feed.source_unit must be one of: " + ", ".join(sorted(SOURCE_UNITS)))
    elif source_unit != CANONICAL_UNIT:
        converted = {c.get("from_unit") for c in get_path(contract, "canonical.unit_conversions") or []}
        if source_unit not in converted:
            errors.append(f"feed.source_unit {source_unit} needs a canonical.unit_conversions entry")

    semantics = feed.get("observed_at_semantics")
    if semantics not in OBSERVED_AT_SEMANTICS:
        errors.append(
            "feed.observed_at_semantics must be one of: " + ", ".join(sorted(OBSERVED_AT_SEMANTICS))
        )
    if not feed.get("observed_at_path"):
        errors.append("feed.observed_at_path is required")
    if not feed.get("received_at_path"):
        errors.append("feed.received_at_path is required")

    timezone = feed.get("source_timezone")
    if not timezone:
        errors.append("feed.source_timezone is required (IANA name or UTC)")

    if not feed.get("record_key_path"):
        errors.append("feed.record_key_path is required")

    correction = feed.get("correction_semantics")
    if correction not in {"append_with_supersedes_id", "full_snapshot_replace", "none_documented"}:
        errors.append(
            "feed.correction_semantics must be append_with_supersedes_id, full_snapshot_replace, or none_documented"
        )


def validate_dedup(contract: dict[str, Any], errors: list[str]) -> None:
    dedup = get_path(contract, "deduplication")
    if not isinstance(dedup, dict):
        errors.append("deduplication object is required")
        return
    logical = dedup.get("cross_source_logical_key")
    if isinstance(logical, list):
        for part in logical:
            lowered = part.lower() if isinstance(part, str) else ""
            is_amount = "price" in lowered and not lowered.endswith(("_type", "_basis", "_method"))
            if is_amount:
                errors.append(
                    f"deduplication.cross_source_logical_key must not include a price field: {part}"
                )
    if not get_path(contract, "feed.observed_at_path") and isinstance(logical, list):
        errors.append("deduplication.cross_source_logical_key requires feed.observed_at_path")

    superseded_copy = dedup.get("superseded_copy_policy")
    if superseded_copy not in SUPERSEDED_COPY_POLICIES:
        errors.append(
            "deduplication.superseded_copy_policy must be one of: "
            + ", ".join(sorted(SUPERSEDED_COPY_POLICIES))
        )


def validate(contract: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    required_paths = [
        "contract_version",
        "source.source_slug",
        "source.display_name",
        "source.source_type",
        "source.owner",
        "rights.data_rights_confirmed",
        "rights.license_reference",
        "authorization.credential_reference_type",
        "authorization.credential_reference",
        "collection.mode",
        "collection.cadence",
        "deduplication.per_source_key",
        "deduplication.cross_source_logical_key",
        "deduplication.conflict_policy",
        "operations.freshness_target",
        "privacy.classification",
    ]
    for required_path in required_paths:
        value = get_path(contract, required_path)
        if value is None or value == "":
            errors.append(f"Missing required value: {required_path}")

    slug = get_path(contract, "source.source_slug")
    if isinstance(slug, str) and not SLUG.fullmatch(slug):
        errors.append("source.source_slug must be 3-63 lowercase letters, numbers, or underscores")

    if get_path(contract, "source.source_type") not in SOURCE_TYPES:
        errors.append("source.source_type must be one of: " + ", ".join(sorted(SOURCE_TYPES)))
    if get_path(contract, "collection.mode") not in COLLECTION_MODES:
        errors.append("collection.mode must be one of: " + ", ".join(sorted(COLLECTION_MODES)))
    if get_path(contract, "authorization.credential_reference_type") not in CREDENTIAL_REFERENCE_TYPES:
        errors.append(
            "authorization.credential_reference_type must be one of: "
            + ", ".join(sorted(CREDENTIAL_REFERENCE_TYPES))
        )

    for path_key in ("collection.cadence", "operations.freshness_target"):
        value = get_path(contract, path_key)
        if (
            isinstance(value, str)
            and value
            and not value.startswith("replace_with")
            and not ISO_DURATION.match(value)
        ):
            errors.append(f"{path_key} must be an ISO 8601 duration such as PT1H or P1D")

    for path, value in walk(contract):
        key = path.rsplit(".", 1)[-1]
        if key in FORBIDDEN_SECRET_KEYS and value not in (None, "", [], {}):
            errors.append(f"Secret value field is forbidden: {path}")

    validate_guardrails(contract, errors)
    validate_canonical(contract, errors)
    validate_feed(contract, errors)
    validate_dedup(contract, errors)

    if get_path(contract, "normalization") is not None:
        errors.append("normalization is not a field of this contract; use canonical and feed")

    if not allow_draft:
        if get_path(contract, "rights.data_rights_confirmed") is not True:
            errors.append("rights.data_rights_confirmed must be true for a deployable contract")
        if not get_path(contract, "rights.confirmed_by"):
            errors.append("rights.confirmed_by is required for a deployable contract")
        if not get_path(contract, "rights.approved_purposes"):
            errors.append("rights.approved_purposes must be populated for a deployable contract")
        if not (get_path(contract, "documentation.docs_uri") or get_path(contract, "documentation.api_reference_uri")):
            errors.append("A documentation URI is required for a deployable contract")

        for path, value in walk(contract):
            if path.endswith(".decision_required") and value is True:
                errors.append(f"Unresolved decision: {path}")
            if isinstance(value, str) and value.strip().lower() == "unresolved":
                errors.append(f"Unresolved value: {path}")
            if isinstance(value, str) and value.strip().lower().startswith("replace_with"):
                errors.append(f"Placeholder value: {path}")

        if get_path(contract, "deduplication.conflict_policy") in (None, "", "unresolved"):
            errors.append("deduplication.conflict_policy must be approved for a deployable contract")
        if get_path(contract, "deduplication.superseded_copy_policy") not in ("treat_as_superseded", "route_to_conflict"):
            errors.append("deduplication.superseded_copy_policy must be approved for a deployable contract")

        for index, mapping in enumerate(get_path(contract, "canonical.grade_mappings") or []):
            if isinstance(mapping, dict) and mapping.get("mapping_status") != "approved":
                errors.append(f"canonical.grade_mappings[{index}] must be approved for a deployable contract")

        for retention_path in ("privacy.raw_retention_days", "privacy.normalized_retention_days"):
            retention = get_path(contract, retention_path)
            if not isinstance(retention, int) or isinstance(retention, bool) or retention <= 0:
                errors.append(f"{retention_path} must be a positive integer for a deployable contract")

        if not get_path(contract, "operations.stop_conditions"):
            errors.append("operations.stop_conditions must be populated for a deployable contract")

    return errors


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

    errors = validate(contract, allow_draft=args.allow_draft)
    if errors:
        print("Price feed contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    print(f"Price feed contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
