#!/usr/bin/env python3
"""Validate a basket-analysis contract without external dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any


ALLOWED_SEGMENTS = {"qsr", "c-store"}
ALLOWED_BASKET_DEFINITIONS = {"transaction", "visit_window"}
ALLOWED_ITEM_LEVELS = {"sku", "item", "category", "menu_family"}
ALLOWED_FUEL_HANDLING = {"separate_matrix", "exclude"}
ALLOWED_CUT_DIMENSIONS = {
    "location_cohort",
    "region",
    "daypart",
    "channel",
    "loyalty_status",
    "fuel_grade",
    "order_type",
}
ALLOWED_MULTIPLE_TESTING = {"benjamini_hochberg", "bonferroni", "exploratory_only"}
REQUIRED_FIELDS = [
    "contract_version",
    "segment",
    "owner",
    "source",
    "basket",
    "item_level",
    "exclusions",
    "segment_cuts",
    "thresholds",
    "date_window",
    "statistics",
    "privacy",
    "outputs",
    "recommendation_policy",
]
# Columns that would identify a loyalty member, card, phone, email, or account are never
# allowed in a visit key or a segment cut. Aggregate loyalty status is allowed.
FORBIDDEN_IDENTIFIER = re.compile(
    r"(loyalty|member|card|customer|account)_?(id|number|token|key|ref)|phone|email|customer_?name",
    re.IGNORECASE,
)
MIN_BASKET_FLOOR = 20
MIN_SEGMENT_FLOOR = 10
MIN_CELL_FLOOR = 5


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--allow-draft", action="store_true")
    return parser.parse_args()


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def iter_strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from iter_strings(item)


def check_threshold(errors: list[str], thresholds: dict[str, Any], key: str, floor: int) -> None:
    value = thresholds.get(key)
    if not is_int(value):
        errors.append(f"thresholds.{key} must be an integer")
    elif value < floor:
        errors.append(f"thresholds.{key} must be at least {floor}")


def validate_basket(errors: list[str], basket: Any) -> None:
    if not isinstance(basket, dict):
        errors.append("basket must be an object")
        return
    definition = basket.get("definition")
    if definition not in ALLOWED_BASKET_DEFINITIONS:
        errors.append("basket.definition must be transaction or visit_window")
    if definition == "transaction" and not non_empty_string(basket.get("transaction_id_column")):
        errors.append("basket.transaction_id_column is required for transaction baskets")
    if definition == "visit_window":
        minutes = basket.get("visit_window_minutes")
        if not is_int(minutes) or not 1 <= minutes <= 240:
            errors.append("basket.visit_window_minutes must be an integer from 1 to 240")
        visit_key = basket.get("visit_key")
        if not isinstance(visit_key, list) or not visit_key or not all(non_empty_string(item) for item in visit_key):
            errors.append("basket.visit_key must be a non-empty array of column names")
        else:
            for column in visit_key:
                if FORBIDDEN_IDENTIFIER.search(column):
                    errors.append(f"basket.visit_key contains a loyalty, contact, or account identifier: {column}")


def validate_exclusions(errors: list[str], exclusions: Any) -> None:
    if not isinstance(exclusions, dict):
        errors.append("exclusions must be an object")
        return
    for key in ["voids", "refunds", "bags_and_fees", "employee_meals"]:
        if exclusions.get(key) is not True:
            errors.append(f"exclusions.{key} must be true")
    if exclusions.get("fuel_lines") not in ALLOWED_FUEL_HANDLING:
        errors.append("exclusions.fuel_lines must be separate_matrix or exclude")
    # A combo header is revenue, not an item. Counting it in pairs double-counts the combo.
    if exclusions.get("combo_headers") != "exclude_from_pairs":
        errors.append("exclusions.combo_headers must be exclude_from_pairs")


def validate_segment_cuts(errors: list[str], cuts: Any) -> None:
    if not isinstance(cuts, list) or not cuts:
        errors.append("segment_cuts must be a non-empty array")
        return
    for index, cut in enumerate(cuts):
        if not isinstance(cut, dict):
            errors.append(f"segment_cuts[{index}] must be an object")
            continue
        dimension = cut.get("dimension")
        if dimension not in ALLOWED_CUT_DIMENSIONS:
            errors.append(f"segment_cuts[{index}].dimension is not an allowed cut")
        elif FORBIDDEN_IDENTIFIER.search(dimension):
            errors.append(f"segment_cuts[{index}].dimension must not be an identifier")
        values = cut.get("values")
        if not isinstance(values, list) or not values or not all(non_empty_string(item) for item in values):
            errors.append(f"segment_cuts[{index}].values must be a non-empty array of strings")
        if dimension == "loyalty_status" and cut.get("grain") != "aggregate_segment":
            errors.append("segment_cuts loyalty_status must use grain aggregate_segment")


def validate(contract: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    for field in REQUIRED_FIELDS:
        if field not in contract:
            errors.append(f"missing required field: {field}")

    version = contract.get("contract_version")
    if not non_empty_string(version):
        errors.append("contract_version is required")
    if contract.get("segment") not in ALLOWED_SEGMENTS:
        errors.append("segment must be qsr or c-store")
    if not non_empty_string(contract.get("owner")):
        errors.append("owner is required")

    source = contract.get("source")
    if not isinstance(source, dict):
        errors.append("source must be an object")
    else:
        for key in ["catalog", "schema", "line_table"]:
            if not non_empty_string(source.get(key)):
                errors.append(f"source.{key} is required")

    validate_basket(errors, contract.get("basket"))

    if contract.get("item_level") not in ALLOWED_ITEM_LEVELS:
        errors.append("item_level must be sku, item, category, or menu_family")

    validate_exclusions(errors, contract.get("exclusions"))
    validate_segment_cuts(errors, contract.get("segment_cuts"))

    thresholds = contract.get("thresholds")
    if not isinstance(thresholds, dict):
        errors.append("thresholds must be an object")
    else:
        check_threshold(errors, thresholds, "min_item_baskets", MIN_BASKET_FLOOR)
        check_threshold(errors, thresholds, "min_pair_baskets", MIN_BASKET_FLOOR)
        check_threshold(errors, thresholds, "min_segment_pair_baskets", MIN_SEGMENT_FLOOR)
        check_threshold(errors, thresholds, "lift_stability_baskets", MIN_BASKET_FLOOR)

    window = contract.get("date_window")
    if not isinstance(window, dict):
        errors.append("date_window must be an object")
    else:
        try:
            start = date.fromisoformat(window.get("start", ""))
            end = date.fromisoformat(window.get("end", ""))
            if start >= end:
                errors.append("date_window.start must be before date_window.end")
        except (TypeError, ValueError):
            errors.append("date_window.start and date_window.end must be ISO dates")
        if not non_empty_string(window.get("timezone")):
            errors.append("date_window.timezone is required")

    statistics = contract.get("statistics")
    if not isinstance(statistics, dict):
        errors.append("statistics must be an object")
    else:
        if statistics.get("multiple_testing") not in ALLOWED_MULTIPLE_TESTING:
            errors.append("statistics.multiple_testing must be benjamini_hochberg, bonferroni, or exploratory_only")
        if statistics.get("simpsons_check") is not True:
            errors.append("statistics.simpsons_check must be true")

    privacy = contract.get("privacy")
    if not isinstance(privacy, dict):
        errors.append("privacy must be an object")
    else:
        cell = privacy.get("min_cell_size")
        if not is_int(cell) or cell < MIN_CELL_FLOOR:
            errors.append(f"privacy.min_cell_size must be an integer of at least {MIN_CELL_FLOOR}")
        if privacy.get("loyalty_grain") != "aggregate_segment":
            errors.append("privacy.loyalty_grain must be aggregate_segment")
        if privacy.get("member_level_output") is not False:
            errors.append("privacy.member_level_output must be false")

    policy = contract.get("recommendation_policy")
    if not isinstance(policy, dict):
        errors.append("recommendation_policy must be an object")
    else:
        if policy.get("human_review_required") is not True:
            errors.append("recommendation_policy.human_review_required must be true")
        if policy.get("automated_pricing") is not False:
            errors.append("recommendation_policy.automated_pricing must be false")
        if policy.get("automated_placement_changes") is not False:
            errors.append("recommendation_policy.automated_placement_changes must be false")

    if not isinstance(contract.get("outputs"), dict):
        errors.append("outputs must be an object")

    if not allow_draft:
        if not non_empty_string(contract.get("approved_by")):
            errors.append("approved_by is required for an approved contract")
        if not non_empty_string(contract.get("approved_at")):
            errors.append("approved_at is required for an approved contract")
        if isinstance(version, str) and version.endswith("-draft"):
            errors.append("contract_version must not end in -draft for an approved contract")
        placeholders = sorted({text for text in iter_strings(contract) if "<" in text or ">" in text or text.strip().upper() == "TODO"})
        if placeholders:
            errors.append(f"placeholder values must be replaced before approval: {', '.join(placeholders)}")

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
        print("Analysis contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "approved"
    print(f"Analysis contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
