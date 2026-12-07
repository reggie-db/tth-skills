#!/usr/bin/env python3
"""Validate an external ingestion source contract without dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SOURCE_TYPES = {
    "managed_connector",
    "rest_api",
    "graphql_api",
    "webhook",
    "sftp",
    "object_storage",
    "database",
    "email",
    "html",
    "document",
}
COLLECTION_MODES = {"managed_connector", "poll", "webhook", "file_delivery", "bounded_batch"}
CREDENTIAL_REFERENCE_TYPES = {"uc_connection", "secret_scope", "external_secret_manager", "workload_identity"}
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


# Template placeholders such as `replace_with_owner`, `Replace with approved source name`,
# `bronze_replace_with_message`, or `<source name>`. Matched anywhere in a string, case-insensitively.
PLACEHOLDER_PATTERN = re.compile(r"replace[\s_.\-]+with(?![a-z0-9])|<[A-Za-z_][^<>]*>", re.IGNORECASE)


def is_placeholder(value: str) -> bool:
    return PLACEHOLDER_PATTERN.search(value) is not None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON source contract")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow unresolved decisions and unconfirmed data rights",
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
            child_path = f"{path}[{index}]"
            items.extend(walk(child, child_path))
    return items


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
        "authorization.method",
        "authorization.credential_reference_type",
        "authorization.credential_reference",
        "collection.mode",
        "collection.cadence",
        "entities",
        "records",
        "deduplication.per_source_key",
        "deduplication.cross_source_logical_key",
        "deduplication.conflict_policy",
        "normalization.canonical_timezone",
        "normalization.preserve_source_values",
        "privacy.classification",
        "operations.freshness_target",
    ]
    for required_path in required_paths:
        value = get_path(contract, required_path)
        if value is None or value == "":
            errors.append(f"Missing required value: {required_path}")

    source_slug = get_path(contract, "source.source_slug")
    if isinstance(source_slug, str) and not re.fullmatch(r"[a-z][a-z0-9_]{2,62}", source_slug):
        errors.append("source.source_slug must be 3-63 lowercase letters, numbers, or underscores")

    source_type = get_path(contract, "source.source_type")
    if source_type not in SOURCE_TYPES:
        errors.append(f"source.source_type must be one of: {', '.join(sorted(SOURCE_TYPES))}")

    collection_mode = get_path(contract, "collection.mode")
    if collection_mode not in COLLECTION_MODES:
        errors.append(f"collection.mode must be one of: {', '.join(sorted(COLLECTION_MODES))}")

    reference_type = get_path(contract, "authorization.credential_reference_type")
    if reference_type not in CREDENTIAL_REFERENCE_TYPES:
        errors.append(
            "authorization.credential_reference_type must be one of: "
            + ", ".join(sorted(CREDENTIAL_REFERENCE_TYPES))
        )

    for path, value in walk(contract):
        key = path.rsplit(".", 1)[-1]
        if key in FORBIDDEN_SECRET_KEYS and value not in (None, "", [], {}):
            errors.append(f"Secret value field is forbidden: {path}")

    entities = get_path(contract, "entities")
    if not isinstance(entities, list) or not entities:
        errors.append("entities must be a non-empty array")
    else:
        for index, entity in enumerate(entities):
            if not isinstance(entity, dict):
                errors.append(f"entities[{index}] must be an object")
                continue
            for key in ("source_entity_type", "canonical_entity_type", "source_entity_id_path", "crosswalk_keys"):
                if key not in entity:
                    errors.append(f"entities[{index}].{key} is required")

    records = get_path(contract, "records")
    if not isinstance(records, list) or not records:
        errors.append("records must be a non-empty array")
    else:
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                errors.append(f"records[{index}] must be an object")
                continue
            for key in ("record_type", "endpoint_or_object", "destination_table", "source_record_key", "field_mapping"):
                if key not in record:
                    errors.append(f"records[{index}].{key} is required")

    preserve_source = get_path(contract, "normalization.preserve_source_values")
    if preserve_source is not True:
        errors.append("normalization.preserve_source_values must be true")

    if not allow_draft:
        if get_path(contract, "rights.data_rights_confirmed") is not True:
            errors.append("rights.data_rights_confirmed must be true for a deployable contract")
        if not get_path(contract, "rights.confirmed_by"):
            errors.append("rights.confirmed_by is required for a deployable contract")
        if not get_path(contract, "rights.approved_purposes"):
            errors.append("rights.approved_purposes must be populated for a deployable contract")
        if not (
            get_path(contract, "documentation.openapi_uri")
            or get_path(contract, "documentation.docs_uri")
        ):
            errors.append("At least one documentation URI is required for a deployable contract")

        for path, value in walk(contract):
            if path.endswith(".decision_required") and value is True:
                errors.append(f"Unresolved decision: {path}")
            if isinstance(value, str) and value.strip().lower() == "unresolved":
                errors.append(f"Unresolved value: {path}")
            if isinstance(value, str) and is_placeholder(value):
                errors.append(f"Placeholder value: {path}")

        if not get_path(contract, "deduplication.per_source_key"):
            errors.append("deduplication.per_source_key must be populated for a deployable contract")
        if get_path(contract, "deduplication.conflict_policy") in (None, "", "unresolved"):
            errors.append("deduplication.conflict_policy must be approved for a deployable contract")

        if isinstance(entities, list):
            for index, entity in enumerate(entities):
                if not isinstance(entity, dict):
                    continue
                if not entity.get("source_entity_id_path") and not entity.get("crosswalk_keys"):
                    errors.append(
                        f"entities[{index}] requires source_entity_id_path or crosswalk_keys for a deployable contract"
                    )

        if isinstance(records, list):
            for index, record in enumerate(records):
                if not isinstance(record, dict):
                    continue
                for key in ("endpoint_or_object", "source_record_key", "field_mapping"):
                    if not record.get(key):
                        errors.append(f"records[{index}].{key} must be populated for a deployable contract")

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
        print("Source contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    print(f"Source contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
