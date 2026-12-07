#!/usr/bin/env python3
"""Validate a franchise partner sharing contract without dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


DELIVERY_MODES = {
    "unity_catalog",
    "opensharing_databricks",
    "opensharing_open",
    "clean_room",
    "packaged_clean_room",
    "genie_clean_room",
    "genie_snapshot",
}
AUTHENTICATION_BY_MODE = {
    "unity_catalog": {"workspace_identity"},
    "opensharing_databricks": {"databricks_identity"},
    "opensharing_open": {"oidc_federation", "bearer_token"},
    "clean_room": {"databricks_identity"},
    "packaged_clean_room": {"databricks_identity"},
    "genie_clean_room": {"databricks_identity"},
    "genie_snapshot": {"databricks_identity"},
}
PARTNER_TYPES = {"franchisee", "supplier", "distributor", "other_partner"}
SCOPING_STRATEGIES = {
    "current_recipient_dynamic_view",
    "recipient_property_partition",
    "materialized_partner_output",
    "clean_room_safe_view",
}
SAFE_ASSET_TYPES = {
    "dynamic_view",
    "recipient_partitioned_table",
    "materialized_partner_output",
    "clean_room_view",
    "benchmark_output",
}
GENIE_MODES = {"none", "clean_room", "snapshot"}
FORBIDDEN_SECRET_KEYS = {
    "access_token",
    "activation_link",
    "bearer_token",
    "client_secret",
    "credential_file",
    "oidc_secret",
    "password",
    "private_key",
    "refresh_token",
    "secret_value",
}
PLAINTEXT_SECRET_PATTERNS = (
    re.compile(r"\bdapi[a-zA-Z0-9]{20,}\b"),
    re.compile(r"\bBearer\s+[a-zA-Z0-9._~+/=-]{12,}\b", re.IGNORECASE),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON share contract")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow unresolved decisions and missing deployment approvals",
    )
    return parser.parse_args()


def get_path(value: Any, dotted_path: str) -> Any:
    current = value
    for part in dotted_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def walk(value: Any, path: str = "$") -> list[tuple[str, str | None, Any]]:
    items: list[tuple[str, str | None, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            items.append((child_path, key, child))
            items.extend(walk(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{path}[{index}]"
            items.append((child_path, None, child))
            items.extend(walk(child, child_path))
    return items


def positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def validate(contract: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    required_paths = [
        "contract_version",
        "status",
        "agreement.agreement_reference",
        "agreement.legal_owner",
        "agreement.data_owner",
        "agreement.approved",
        "recipient.recipient_slug",
        "recipient.organization_name",
        "recipient.partner_type",
        "recipient.technical_owner",
        "delivery.mode",
        "delivery.authentication",
        "assets",
        "scoping.strategy",
        "scoping.entitlement_reference",
        "scoping.recipient_property_keys",
        "benchmark_policy.enabled",
        "genie.mode",
        "operations.access_review_cadence",
        "operations.support_owner",
        "operations.revocation_owner",
        "operations.approvals",
    ]
    for path in required_paths:
        value = get_path(contract, path)
        if value is None or value == "":
            errors.append(f"Missing required value: {path}")

    recipient_slug = get_path(contract, "recipient.recipient_slug")
    if isinstance(recipient_slug, str) and not re.fullmatch(
        r"[a-z][a-z0-9_]{2,62}", recipient_slug
    ):
        errors.append(
            "recipient.recipient_slug must be 3-63 lowercase letters, numbers, or underscores"
        )

    partner_type = get_path(contract, "recipient.partner_type")
    if partner_type not in PARTNER_TYPES:
        errors.append(
            f"recipient.partner_type must be one of: {', '.join(sorted(PARTNER_TYPES))}"
        )

    delivery_mode = get_path(contract, "delivery.mode")
    if delivery_mode not in DELIVERY_MODES:
        errors.append(f"delivery.mode must be one of: {', '.join(sorted(DELIVERY_MODES))}")

    authentication = get_path(contract, "delivery.authentication")
    allowed_authentication = AUTHENTICATION_BY_MODE.get(delivery_mode, set())
    if authentication not in allowed_authentication:
        errors.append(
            "delivery.authentication is incompatible with delivery.mode; allowed values are: "
            + ", ".join(sorted(allowed_authentication))
        )

    scoping_strategy = get_path(contract, "scoping.strategy")
    if scoping_strategy not in SCOPING_STRATEGIES:
        errors.append(
            f"scoping.strategy must be one of: {', '.join(sorted(SCOPING_STRATEGIES))}"
        )

    genie_mode = get_path(contract, "genie.mode")
    if genie_mode not in GENIE_MODES:
        errors.append(f"genie.mode must be one of: {', '.join(sorted(GENIE_MODES))}")
    expected_genie_mode = {
        "genie_clean_room": "clean_room",
        "genie_snapshot": "snapshot",
    }.get(delivery_mode, "none")
    if genie_mode != expected_genie_mode:
        errors.append(
            f"genie.mode must be {expected_genie_mode!r} when delivery.mode is {delivery_mode!r}"
        )

    for path, key, value in walk(contract):
        if key in FORBIDDEN_SECRET_KEYS and value not in (None, "", [], {}):
            errors.append(f"Secret-bearing field is forbidden: {path}")
        if isinstance(value, str) and any(pattern.search(value) for pattern in PLAINTEXT_SECRET_PATTERNS):
            errors.append(f"Plaintext credential-like value is forbidden: {path}")

    assets = get_path(contract, "assets")
    if not isinstance(assets, list) or not assets:
        errors.append("assets must be a non-empty array")
    else:
        for index, asset in enumerate(assets):
            if not isinstance(asset, dict):
                errors.append(f"assets[{index}] must be an object")
                continue
            for key in (
                "asset_name",
                "asset_type",
                "source_reference",
                "shared_name",
                "grain",
                "allowed_columns",
                "classification",
            ):
                if key not in asset:
                    errors.append(f"assets[{index}].{key} is required")
            asset_type = asset.get("asset_type")
            if asset_type == "base_table":
                errors.append(
                    f"assets[{index}] shares a base_table; expose a recipient-safe view, partition, or materialized output"
                )
            elif asset_type not in SAFE_ASSET_TYPES:
                errors.append(
                    f"assets[{index}].asset_type must be one of: {', '.join(sorted(SAFE_ASSET_TYPES))}"
                )

    property_keys = get_path(contract, "scoping.recipient_property_keys")
    if not isinstance(property_keys, list) or not property_keys:
        errors.append("scoping.recipient_property_keys must be a non-empty array")
    if get_path(contract, "scoping.effective_dated") is not True:
        errors.append("scoping.effective_dated must be true")
    if get_path(contract, "scoping.negative_scope_tests_required") is not True:
        errors.append("scoping.negative_scope_tests_required must be true")

    benchmark_enabled = get_path(contract, "benchmark_policy.enabled") is True
    if benchmark_enabled:
        k_value = get_path(contract, "benchmark_policy.k")
        if k_value is not None and (not positive_int(k_value) or k_value < 2):
            errors.append("benchmark_policy.k must be an integer of at least 2")
        for path in (
            "benchmark_policy.contributor_entity",
            "benchmark_policy.suppress_entire_row_below_k",
            "benchmark_policy.complementary_suppression",
            "benchmark_policy.differencing_tests_required",
        ):
            if get_path(contract, path) in (None, "", False):
                errors.append(f"{path} is required when benchmarks are enabled")

    if delivery_mode == "opensharing_open" and authentication == "bearer_token":
        if not get_path(contract, "delivery.expires_on"):
            errors.append("delivery.expires_on is required for bearer-token sharing")
        if not get_path(contract, "delivery.credential_reference"):
            errors.append("delivery.credential_reference is required for bearer-token sharing")

    if delivery_mode == "genie_clean_room":
        genie_requirements = {
            "genie.safe_assets_only": True,
            "genie.separate_agent_per_recipient": True,
            "genie.beta_acknowledged": True,
            "genie.conversation_audit_gap_acknowledged": True,
            "genie.adversarial_privacy_benchmarks_required": True,
        }
        for path, expected in genie_requirements.items():
            if get_path(contract, path) is not expected:
                errors.append(f"{path} must be true for Genie Clean Room")
        if not positive_int(get_path(contract, "genie.daily_prompt_limit")):
            errors.append("genie.daily_prompt_limit must be a positive integer for Genie Clean Room")
        verified_on = get_path(contract, "genie.documentation_verified_on")
        if not isinstance(verified_on, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", verified_on):
            errors.append(
                "genie.documentation_verified_on must be an ISO date for Genie Clean Room"
            )

    if delivery_mode == "genie_snapshot" and get_path(
        contract, "genie.contains_metric_views"
    ) is True:
        errors.append("Genie snapshots cannot contain Metric Views")

    if not allow_draft:
        if get_path(contract, "status") != "approved":
            errors.append("status must be approved for a deployable contract")
        if get_path(contract, "agreement.approved") is not True:
            errors.append("agreement.approved must be true for a deployable contract")

        for path in (
            "agreement.approved_purposes",
            "agreement.prohibited_uses",
            "assets",
            "operations.stop_conditions",
        ):
            value = get_path(contract, path)
            if not isinstance(value, list) or not value:
                errors.append(f"{path} must be a non-empty array for a deployable contract")

        for path in (
            "agreement.retention_days",
            "operations.audit_retention_days",
        ):
            if not positive_int(get_path(contract, path)):
                errors.append(f"{path} must be a positive integer for a deployable contract")

        if benchmark_enabled:
            for path in (
                "benchmark_policy.policy_reference",
                "benchmark_policy.k",
                "benchmark_policy.approved_dimensions",
                "benchmark_policy.approved_periods",
                "benchmark_policy.rounding_or_bucketing_policy",
                "benchmark_policy.dominant_contributor_policy",
            ):
                value = get_path(contract, path)
                if value in (None, "", []) or (
                    isinstance(value, str) and value.lower() == "unresolved"
                ):
                    errors.append(f"{path} must be resolved for a deployable contract")

        approvals = get_path(contract, "operations.approvals")
        if isinstance(approvals, dict):
            for key, value in approvals.items():
                if value is not True:
                    errors.append(f"operations.approvals.{key} must be true for deployment")

        for path, _, value in walk(contract):
            if path.endswith(".decision_required") and value is True:
                errors.append(f"Unresolved decision: {path}")
            if isinstance(value, str):
                normalized = value.strip().lower()
                if normalized == "unresolved":
                    errors.append(f"Unresolved value: {path}")
                if normalized.startswith("replace_with") or normalized.startswith(
                    "replace with"
                ):
                    errors.append(f"Placeholder value: {path}")

        if isinstance(assets, list):
            for index, asset in enumerate(assets):
                if not isinstance(asset, dict):
                    continue
                for key in ("grain", "allowed_columns"):
                    if not asset.get(key):
                        errors.append(
                            f"assets[{index}].{key} must be populated for a deployable contract"
                        )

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
        print("Share contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    print(f"Share contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
