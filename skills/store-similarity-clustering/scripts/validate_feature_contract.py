#!/usr/bin/env python3
"""Validate a store similarity feature contract without external dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


ID_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,62}")
FAMILIES = {
    "format_building",
    "site_attributes",
    "region_urbanicity",
    "trade_area_demographics",
    "traffic_channel_daypart",
    "performance_evaluation",
}
FEATURE_TYPES = {"categorical", "ordinal", "binary", "numeric"}
MISSING_POLICIES = {"require_value", "separate_missing_level", "skip_feature_for_pair"}
ROLES = {"similarity", "evaluation_only"}
TRANSFORMS = {"none", "log1p"}
OPERATORS = {"eq", "in", "gte", "lte"}
AGGREGATION_LEVELS = {"block_group", "tract", "trade_area_aggregate"}
APPROVED_USES = {"comp_set", "matched_control", "benchmark_cohort", "assortment"}
REQUIRED_PROHIBITED_USES = {"protected_characteristic_inference", "individual_guest_or_employee_inference"}
CLUSTERING_METHODS = {"k_prototypes", "k_means_one_hot", "hierarchical"}
# Token-level match, so "race" matches "race_group" but not "trace_area".
PROTECTED_TOKENS = {
    "race", "racial", "ethnic", "ethnicity", "hispanic", "latino", "black", "white", "asian",
    "religion", "religious", "national", "origin", "ancestry", "disability", "disabled", "sex",
    "gender", "pregnancy", "marital", "immigrant", "immigration", "age",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--allow-draft", action="store_true")
    return parser.parse_args()


def valid_id(value: Any) -> bool:
    return isinstance(value, str) and ID_PATTERN.fullmatch(value) is not None


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def protected_hits(feature_id: str) -> list[str]:
    tokens = set(feature_id.split("_"))
    return sorted(tokens & PROTECTED_TOKENS)


def validate_features(features: Any, errors: list[str]) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(features, list) or not features:
        errors.append("features must be a non-empty array")
        return by_id

    for index, feature in enumerate(features):
        label = f"features[{index}]"
        if not isinstance(feature, dict):
            errors.append(f"{label} must be an object")
            continue
        feature_id = feature.get("feature_id")
        if not valid_id(feature_id):
            errors.append(f"{label}.feature_id must be lowercase snake_case")
            continue
        if feature_id in by_id:
            errors.append(f"Duplicate feature_id: {feature_id}")
            continue
        by_id[feature_id] = feature
        label = f"feature {feature_id}"

        family = feature.get("family")
        if family not in FAMILIES:
            errors.append(f"{label}: family must be one of {', '.join(sorted(FAMILIES))}")
        ftype = feature.get("type")
        if ftype not in FEATURE_TYPES:
            errors.append(f"{label}: type must be one of {', '.join(sorted(FEATURE_TYPES))}")
        if ftype in {"categorical", "ordinal"}:
            allowed = feature.get("allowed_values")
            if not isinstance(allowed, list) or not allowed or len(allowed) != len(set(allowed)):
                errors.append(f"{label}: allowed_values must be a non-empty array of unique values")
        if feature.get("missing_policy") not in MISSING_POLICIES:
            errors.append(f"{label}: missing_policy must be one of {', '.join(sorted(MISSING_POLICIES))}")
        elif feature["missing_policy"] == "separate_missing_level" and ftype not in {"categorical", "ordinal", "binary"}:
            errors.append(f"{label}: separate_missing_level applies only to categorical, ordinal, or binary features")
        elif feature["missing_policy"] == "skip_feature_for_pair" and ftype == "ordinal":
            errors.append(f"{label}: skip_feature_for_pair is not supported for ordinal features; use require_value")

        if feature.get("role") not in ROLES:
            errors.append(f"{label}: role must be similarity or evaluation_only")
            continue

        if feature.get("role") == "similarity":
            if family == "performance_evaluation":
                errors.append(f"{label}: performance features must not be similarity features; clusters must not become sales tiers")
            if not is_number(feature.get("weight")) or feature["weight"] <= 0:
                errors.append(f"{label}: similarity features require a positive numeric weight")
            if ftype == "numeric":
                transform = feature.get("transform")
                if transform not in TRANSFORMS:
                    errors.append(f"{label}: numeric similarity features need transform none or log1p")
        else:
            if family != "performance_evaluation":
                errors.append(f"{label}: only performance_evaluation features may use role evaluation_only")
            if feature.get("weight") is not None:
                errors.append(f"{label}: evaluation_only features must not carry a weight")

        if family == "trade_area_demographics":
            if feature.get("individual_level") is not False:
                errors.append(f"{label}: trade-area demographics must set individual_level to false")
            if feature.get("aggregation_level") not in AGGREGATION_LEVELS:
                errors.append(f"{label}: aggregation_level must be one of {', '.join(sorted(AGGREGATION_LEVELS))}")
            hits = protected_hits(feature_id)
            if hits:
                errors.append(
                    f"{label}: name contains protected-characteristic term(s) {', '.join(hits)}; "
                    "remove it. Demographic composition must not drive comp sets or cohorts"
                )
    return by_id


def validate_tiers(tiers: Any, features: dict[str, dict[str, Any]], errors: list[str]) -> None:
    if not isinstance(tiers, list) or not tiers:
        errors.append("rule_tiers must be a non-empty array")
        return
    seen: set[str] = set()
    for index, tier in enumerate(tiers):
        label = f"rule_tiers[{index}]"
        if not isinstance(tier, dict):
            errors.append(f"{label} must be an object")
            continue
        tier_id = tier.get("tier_id")
        if not valid_id(tier_id):
            errors.append(f"{label}.tier_id must be lowercase snake_case")
        elif tier_id in seen:
            errors.append(f"Duplicate tier_id: {tier_id}")
        else:
            seen.add(tier_id)
        conditions = tier.get("conditions")
        if not isinstance(conditions, list):
            errors.append(f"{label}.conditions must be an array")
            continue
        for cindex, condition in enumerate(conditions):
            clabel = f"{label}.conditions[{cindex}]"
            if not isinstance(condition, dict):
                errors.append(f"{clabel} must be an object")
                continue
            feature_id = condition.get("feature_id")
            feature = features.get(feature_id)
            if feature is None:
                errors.append(f"{clabel} references unknown feature: {feature_id}")
                continue
            if feature.get("family") == "performance_evaluation" or feature.get("role") == "evaluation_only":
                errors.append(f"{clabel} uses performance feature {feature_id}; tiers must be structural")
            operator = condition.get("operator")
            value = condition.get("value")
            if operator not in OPERATORS:
                errors.append(f"{clabel}.operator must be one of {', '.join(sorted(OPERATORS))}")
            elif operator in {"gte", "lte"} and not is_number(value):
                errors.append(f"{clabel}: {operator} requires a numeric value")
            elif operator == "in" and (not isinstance(value, list) or not value):
                errors.append(f"{clabel}: in requires a non-empty list")
            elif operator == "eq" and isinstance(value, (list, dict)):
                errors.append(f"{clabel}: eq requires a scalar value")
    last = tiers[-1] if isinstance(tiers[-1], dict) else {}
    if last.get("conditions") != []:
        errors.append("The last rule tier must be a catch-all with an empty conditions array")


def validate(contract: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    version = contract.get("contract_version")
    if not isinstance(version, str) or not version:
        errors.append("contract_version is required")
    status = contract.get("status")
    if status not in {"draft", "approved"}:
        errors.append("status must be draft or approved")

    uses = contract.get("approved_uses")
    if not isinstance(uses, list) or not uses or not set(uses) <= APPROVED_USES:
        errors.append(f"approved_uses must be a non-empty subset of {', '.join(sorted(APPROVED_USES))}")

    prohibited = contract.get("prohibited_uses")
    if not isinstance(prohibited, list) or not REQUIRED_PROHIBITED_USES <= set(prohibited):
        errors.append("prohibited_uses must include protected_characteristic_inference and individual_guest_or_employee_inference")

    entity = contract.get("entity")
    if not isinstance(entity, dict) or not valid_id(entity.get("key_field")):
        errors.append("entity.key_field is required and must be lowercase snake_case")

    features = validate_features(contract.get("features"), errors)
    validate_tiers(contract.get("rule_tiers"), features, errors)

    cohorting = contract.get("cohorting")
    if not isinstance(cohorting, dict):
        errors.append("cohorting is required")
    else:
        if cohorting.get("similarity_method") != "gower":
            errors.append("cohorting.similarity_method must be gower")
        if cohorting.get("clustering_method") not in CLUSTERING_METHODS:
            errors.append(f"cohorting.clustering_method must be one of {', '.join(sorted(CLUSTERING_METHODS))}")
        k = cohorting.get("peer_count_k")
        if not is_int(k) or k < 1:
            errors.append("cohorting.peer_count_k must be a positive integer")
        size = cohorting.get("minimum_cohort_size")
        if size is not None and (not is_int(size) or size < 3):
            errors.append("cohorting.minimum_cohort_size must be null or an integer of at least 3")
        stability = cohorting.get("stability")
        if not isinstance(stability, dict):
            errors.append("cohorting.stability is required")
        else:
            iterations = stability.get("bootstrap_iterations")
            if not is_int(iterations) or iterations < 20:
                errors.append("cohorting.stability.bootstrap_iterations must be an integer of at least 20")
            jaccard = stability.get("min_mean_jaccard")
            if not is_number(jaccard) or not 0 < jaccard <= 1:
                errors.append("cohorting.stability.min_mean_jaccard must be in (0, 1]")
            silhouette = stability.get("silhouette_floor")
            if not is_number(silhouette) or not -1 <= silhouette <= 1:
                errors.append("cohorting.stability.silhouette_floor must be in [-1, 1]")
        if cohorting.get("assignment_versioning") is not True:
            errors.append("cohorting.assignment_versioning must be true")

    benchmark = contract.get("benchmark_sharing")
    if not isinstance(benchmark, dict):
        errors.append("benchmark_sharing is required")
    elif benchmark.get("enabled") is True:
        if not isinstance(benchmark.get("policy_reference"), str) or not benchmark["policy_reference"].strip():
            errors.append("benchmark_sharing.policy_reference is required when benchmark sharing is enabled")
        if benchmark.get("exclude_recipient_before_threshold") is not True:
            errors.append("benchmark_sharing.exclude_recipient_before_threshold must be true when sharing is enabled")
        threshold = benchmark.get("min_distinct_contributors")
        if threshold is not None and (not is_int(threshold) or threshold < 2):
            errors.append("benchmark_sharing.min_distinct_contributors must be null or an integer of at least 2")

    if contract.get("synthetic_data") is True and status == "approved":
        errors.append("A synthetic-data contract must not be approved")

    if not allow_draft:
        if status != "approved":
            errors.append("status must be approved for an approved contract")
        if not contract.get("approved_by"):
            errors.append("approved_by is required for an approved contract")
        if not contract.get("approved_at"):
            errors.append("approved_at is required for an approved contract")
        if isinstance(version, str) and version.endswith("-draft"):
            errors.append("contract_version must not end in -draft for an approved contract")
        if isinstance(benchmark, dict) and benchmark.get("enabled") is True and benchmark.get("min_distinct_contributors") is None:
            errors.append("benchmark_sharing.min_distinct_contributors must be set before approval; the policy owner chooses it")
        if isinstance(cohorting, dict) and cohorting.get("minimum_cohort_size") is None:
            errors.append("cohorting.minimum_cohort_size must be set before approval")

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

    errors = validate(contract, args.allow_draft)
    if errors:
        print("Feature contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "approved"
    print(f"Feature contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
