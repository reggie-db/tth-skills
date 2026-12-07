#!/usr/bin/env python3
"""Validate a Conexxus/NAXML message mapping and optional XSD bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any


STANDARD_FAMILIES = {"pos_back_office", "motor_fuels", "loyalty", "other"}
DIRECTIONS = {"configuration", "report", "request", "response", "exchange", "other"}
NAMESPACE_POLICIES = {"preserve", "ignore"}
STATUSES = {"draft", "approved", "retired"}
MODES = {"PERMISSIVE", "FAILFAST", "DROPMALFORMED"}
CORRECTION_MODES = {"append", "replace_file", "auto_cdc_type_1", "auto_cdc_type_2"}
UNKNOWN_VALUE_POLICIES = {"quarantine", "preserve_source", "reject_batch"}
KNOWN_TRANSFORMS = {
    "identity",
    "trim",
    "upper",
    "lower",
    "to_boolean",
    "to_date",
    "to_timestamp",
    "to_decimal",
    "map_code",
}
# Template placeholders such as `replace_with_owner`, `bronze_replace_with_message`,
# `replace.with.authorized.path`, or `<record element>`. Matched anywhere in a string, case-insensitively.
PLACEHOLDER_PATTERN = re.compile(
    r"replace[\s_.\-]+with(?![a-z0-9])|^(?:replace\.|unresolved)|<[A-Za-z_][^<>]*>",
    re.IGNORECASE,
)


def is_placeholder(value: str) -> bool:
    return PLACEHOLDER_PATTERN.search(value.strip()) is not None
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
SLUG_PATTERN = re.compile(r"[a-z][a-z0-9_]{2,127}")
SEMVER_PATTERN = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
TARGET_TYPE_PATTERN = re.compile(
    r"(?:STRING|BOOLEAN|BYTE|SHORT|INT|INTEGER|LONG|BIGINT|FLOAT|DOUBLE|DATE|TIMESTAMP|TIMESTAMP_NTZ|"
    r"DECIMAL\(\d{1,2},\d{1,2}\)|ARRAY<.+>|MAP<.+>|STRUCT<.+>)"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON message mapping contract")
    parser.add_argument("--xsd-root", type=Path, help="Verify XSD paths and fingerprints below this directory")
    parser.add_argument("--allow-draft", action="store_true", help="Allow placeholders and unapproved rights")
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


def valid_relative_xsd_path(value: Any) -> bool:
    if not isinstance(value, str) or not value.lower().endswith(".xsd"):
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts and "." not in path.parts


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def bundle_sha256(files: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for relative_path, sha256 in sorted(files):
        digest.update(relative_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def validate(contract: Any, allow_draft: bool, xsd_root: Path | None) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    required_paths = [
        "contract_id",
        "mapping_version",
        "status",
        "owner",
        "rights.schema_use_confirmed",
        "source.source_slug",
        "source.trading_partner_profile",
        "source.landing_path",
        "source.routing_discriminator",
        "message.standard_family",
        "message.standard_name",
        "message.standard_version",
        "message.message_type",
        "message.direction",
        "message.grain",
        "xsd.entrypoint",
        "xsd.bundle_sha256",
        "xsd.files",
        "xml.row_tag",
        "xml.namespace_policy",
        "xml.reader_case_sensitive",
        "xml.mode",
        "xml.corrupt_record_column",
        "xml.rescued_data_column",
        "target.bronze_table",
        "target.quarantine_table",
        "target.silver_table",
        "target.primary_key",
        "target.correction_mode",
        "mappings",
        "business_rules.unknown_value_policy",
        "privacy.classification",
        "operations.cadence",
        "operations.stop_conditions",
    ]
    for required_path in required_paths:
        value = get_path(contract, required_path)
        if value is None or value == "":
            errors.append(f"Missing required value: {required_path}")

    for path in (
        "contract_id",
        "source.source_slug",
        "message.message_type",
        "target.bronze_table",
        "target.quarantine_table",
        "target.silver_table",
    ):
        value = get_path(contract, path)
        if isinstance(value, str) and not SLUG_PATTERN.fullmatch(value):
            errors.append(f"{path} must be 3-128 lowercase letters, numbers, or underscores")

    mapping_version = get_path(contract, "mapping_version")
    if isinstance(mapping_version, str) and not SEMVER_PATTERN.fullmatch(mapping_version):
        errors.append("mapping_version must be semantic version text such as 1.0.0 or 0.1.0-draft")

    if get_path(contract, "message.standard_family") not in STANDARD_FAMILIES:
        errors.append("message.standard_family must be one of: " + ", ".join(sorted(STANDARD_FAMILIES)))
    if get_path(contract, "status") not in STATUSES:
        errors.append("status must be one of: " + ", ".join(sorted(STATUSES)))
    if get_path(contract, "message.direction") not in DIRECTIONS:
        errors.append("message.direction must be one of: " + ", ".join(sorted(DIRECTIONS)))
    if get_path(contract, "xml.namespace_policy") not in NAMESPACE_POLICIES:
        errors.append("xml.namespace_policy must be preserve or ignore")
    if get_path(contract, "xml.mode") not in MODES:
        errors.append("xml.mode must be one of: " + ", ".join(sorted(MODES)))
    if get_path(contract, "target.correction_mode") not in CORRECTION_MODES:
        errors.append("target.correction_mode must be one of: " + ", ".join(sorted(CORRECTION_MODES)))
    if get_path(contract, "business_rules.unknown_value_policy") not in UNKNOWN_VALUE_POLICIES:
        errors.append(
            "business_rules.unknown_value_policy must be one of: "
            + ", ".join(sorted(UNKNOWN_VALUE_POLICIES))
        )

    if not isinstance(get_path(contract, "xml.reader_case_sensitive"), bool):
        errors.append("xml.reader_case_sensitive must be boolean")
    if get_path(contract, "xml.namespace_policy") == "ignore" and get_path(
        contract, "xml.namespace_collision_reviewed"
    ) is not True:
        errors.append("xml.namespace_collision_reviewed must be true when namespace_policy is ignore")
    if get_path(contract, "xml.corrupt_record_column") == get_path(contract, "xml.rescued_data_column"):
        errors.append("Corrupt-record and rescued-data columns must be different")

    xsd_entrypoint = get_path(contract, "xsd.entrypoint")
    if xsd_entrypoint is not None and not valid_relative_xsd_path(xsd_entrypoint):
        errors.append("xsd.entrypoint must be a relative .xsd path without parent traversal")

    xsd_files = get_path(contract, "xsd.files")
    observed_files: list[tuple[str, str]] = []
    listed_paths: set[str] = set()
    if not isinstance(xsd_files, list) or not xsd_files:
        errors.append("xsd.files must be a non-empty array")
    else:
        for index, item in enumerate(xsd_files):
            if not isinstance(item, dict):
                errors.append(f"xsd.files[{index}] must be an object")
                continue
            path = item.get("path")
            sha256 = item.get("sha256")
            if not valid_relative_xsd_path(path):
                errors.append(f"xsd.files[{index}].path must be a relative .xsd path without parent traversal")
                continue
            if path in listed_paths:
                errors.append(f"Duplicate XSD path: {path}")
            listed_paths.add(path)
            if not isinstance(sha256, str) or not SHA256_PATTERN.fullmatch(sha256):
                if not allow_draft:
                    errors.append(f"xsd.files[{index}].sha256 must be 64 lowercase hexadecimal characters")
                continue
            observed_files.append((path, sha256))

    if isinstance(xsd_entrypoint, str) and listed_paths and xsd_entrypoint not in listed_paths:
        errors.append("xsd.entrypoint must also appear in xsd.files")

    declared_bundle_sha = get_path(contract, "xsd.bundle_sha256")
    if isinstance(declared_bundle_sha, str) and SHA256_PATTERN.fullmatch(declared_bundle_sha) and observed_files:
        calculated_from_contract = bundle_sha256(observed_files)
        if declared_bundle_sha != calculated_from_contract:
            errors.append("xsd.bundle_sha256 does not match the listed XSD paths and hashes")
    elif not allow_draft:
        errors.append("xsd.bundle_sha256 must be 64 lowercase hexadecimal characters")

    if xsd_root is not None:
        if not xsd_root.is_dir():
            errors.append(f"XSD root is not a directory: {xsd_root}")
        elif isinstance(xsd_files, list):
            actual_files: list[tuple[str, str]] = []
            for index, item in enumerate(xsd_files):
                if not isinstance(item, dict) or not valid_relative_xsd_path(item.get("path")):
                    continue
                relative_path = item["path"]
                resolved = xsd_root.joinpath(*PurePosixPath(relative_path).parts)
                if not resolved.is_file():
                    errors.append(f"XSD file not found below --xsd-root: {relative_path}")
                    continue
                actual_sha = file_sha256(resolved)
                actual_files.append((relative_path, actual_sha))
                if item.get("sha256") != actual_sha:
                    errors.append(f"XSD fingerprint mismatch: {relative_path}")
            if actual_files and declared_bundle_sha != bundle_sha256(actual_files):
                errors.append("xsd.bundle_sha256 does not match files below --xsd-root")

    mappings = get_path(contract, "mappings")
    target_columns: set[str] = set()
    if not isinstance(mappings, list) or not mappings:
        errors.append("mappings must be a non-empty array")
    else:
        for index, mapping in enumerate(mappings):
            if not isinstance(mapping, dict):
                errors.append(f"mappings[{index}] must be an object")
                continue
            for key in ("source_path", "target_column", "target_type", "required", "preserve_source", "transform"):
                if key not in mapping or mapping[key] == "":
                    errors.append(f"mappings[{index}].{key} is required")
            target_column = mapping.get("target_column")
            if isinstance(target_column, str):
                if not SLUG_PATTERN.fullmatch(target_column):
                    errors.append(f"mappings[{index}].target_column must be lowercase snake_case")
                if target_column in target_columns:
                    errors.append(f"Duplicate target column: {target_column}")
                target_columns.add(target_column)
            target_type = mapping.get("target_type")
            if isinstance(target_type, str) and not TARGET_TYPE_PATTERN.fullmatch(target_type.upper()):
                errors.append(f"mappings[{index}].target_type is not an approved explicit Spark SQL type")
            if not isinstance(mapping.get("required"), bool):
                errors.append(f"mappings[{index}].required must be boolean")
            if not isinstance(mapping.get("preserve_source"), bool):
                errors.append(f"mappings[{index}].preserve_source must be boolean")
            if mapping.get("transform") not in KNOWN_TRANSFORMS:
                errors.append(
                    f"mappings[{index}].transform must be one of: " + ", ".join(sorted(KNOWN_TRANSFORMS))
                )
            if mapping.get("transform") == "map_code" and not mapping.get("code_map"):
                errors.append(f"mappings[{index}].code_map is required for map_code")
            if mapping.get("transform") != "identity" and mapping.get("preserve_source") is not True:
                errors.append(f"mappings[{index}] must preserve the source value when a transform is applied")

    primary_key = get_path(contract, "target.primary_key")
    if not isinstance(primary_key, list):
        errors.append("target.primary_key must be an array")
    else:
        for key in primary_key:
            if key not in target_columns:
                errors.append(f"target.primary_key references an unmapped target column: {key}")

    for path in (
        "target.source_document_id_column",
        "target.source_record_id_column",
        "target.event_time_column",
    ):
        value = get_path(contract, path)
        if value not in (None, "") and value not in target_columns:
            errors.append(f"{path} references an unmapped target column: {value}")
    sequence_columns = get_path(contract, "target.sequence_columns")
    if not isinstance(sequence_columns, list):
        errors.append("target.sequence_columns must be an array")
    else:
        for value in sequence_columns:
            if value not in target_columns:
                errors.append(f"target.sequence_columns references an unmapped target column: {value}")

    correction_mode = get_path(contract, "target.correction_mode")
    if correction_mode in {"auto_cdc_type_1", "auto_cdc_type_2"}:
        if not primary_key:
            errors.append("Auto CDC correction modes require target.primary_key")
        if not sequence_columns:
            errors.append("Auto CDC correction modes require target.sequence_columns")

    required_columns = get_path(contract, "business_rules.required_columns")
    if not isinstance(required_columns, list):
        errors.append("business_rules.required_columns must be an array")
    else:
        for value in required_columns:
            if value not in target_columns:
                errors.append(f"business_rules.required_columns references an unmapped target column: {value}")

    for retention_path in ("privacy.raw_retention_days", "privacy.silver_retention_days"):
        value = get_path(contract, retention_path)
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value <= 0):
            errors.append(f"{retention_path} must be null or a positive integer")

    if not allow_draft:
        if get_path(contract, "status") != "approved":
            errors.append("status must be approved for a deployable contract")
        if get_path(contract, "rights.schema_use_confirmed") is not True:
            errors.append("rights.schema_use_confirmed must be true for a deployable contract")
        for path in ("approved_by", "rights.confirmation_reference", "rights.allowed_purposes"):
            if not get_path(contract, path):
                errors.append(f"{path} is required for a deployable contract")
        if not primary_key:
            errors.append("target.primary_key must be populated for a deployable contract")
        for path, value in walk(contract):
            if isinstance(value, str) and is_placeholder(value):
                errors.append(f"Placeholder or unresolved value: {path}")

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

    errors = validate(contract, allow_draft=args.allow_draft, xsd_root=args.xsd_root)
    if errors:
        print("Message mapping is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    suffix = " with verified XSD bundle" if args.xsd_root else ""
    print(f"Message mapping is valid ({state}{suffix}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
