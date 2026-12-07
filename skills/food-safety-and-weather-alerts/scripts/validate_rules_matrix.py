#!/usr/bin/env python3
"""Validate a weather and food safety store-action rules matrix without dependencies.

The matrix maps observed conditions to recommended store actions for a human
owner. Every rule needs official sources, a rule owner, and effective dates.
No rule may close a store, discipline staff, or act without a person.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


MATRIX_STATUSES = {"draft", "approved", "retired"}
RULE_STATUSES = {"active", "draft", "pending_source_verification", "retired"}
DEPLOYABLE_RULE_STATUSES = {"active", "retired"}
CONDITION_TYPES = {"numeric_band", "nws_alert_event"}
STORE_ACTIONS = {
    "notify_store_manager",
    "notify_ops_manager",
    "escalate_to_safety_owner",
    "provide_water_and_rest",
    "increase_break_monitoring",
    "review_shade_and_cooling",
    "monitor_onsite_wbgt",
    "review_winter_access_and_staffing",
    "review_wind_hazards_outdoors",
    "review_flood_access_plan",
    "review_air_quality_plan",
}
FORBIDDEN_ACTION_PATTERN = re.compile(r"close|discipl|terminat|suspend|automat", re.IGNORECASE)
SEMVER_PATTERN = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
PLACEHOLDER_PREFIXES = ("replace_with", "unresolved")
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path, help="Path to a JSON rules matrix")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow draft status, placeholders, pending rules, and missing approvals",
    )
    return parser.parse_args()


def parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def valid_https_url(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc) and parsed.username is None and parsed.password is None


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    # Placeholders can sit inside a longer value, e.g. a User-Agent string.
    return normalized.startswith(PLACEHOLDER_PREFIXES) or "replace_with" in normalized


def iter_strings(value: Any, path: str = "$") -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    if isinstance(value, str):
        items.append((path, value))
    elif isinstance(value, dict):
        for key, child in value.items():
            items.extend(iter_strings(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(iter_strings(child, f"{path}[{index}]"))
    return items


def effective_end(rule: dict[str, Any]) -> date:
    return rule["effective_to"] or date.max


def windows_overlap(first: dict[str, Any], second: dict[str, Any]) -> bool:
    # effective_from is inclusive and effective_to is exclusive; null means open-ended.
    return first["effective_from"] < effective_end(second) and second["effective_from"] < effective_end(first)


def band_bounds(rule: dict[str, Any]) -> tuple[float, float]:
    low = rule["min_inclusive"] if rule["min_inclusive"] is not None else float("-inf")
    high = rule["max_exclusive"] if rule["max_exclusive"] is not None else float("inf")
    return low, high


def is_banded(rule: dict[str, Any]) -> bool:
    return rule["min_inclusive"] is not None or rule["max_exclusive"] is not None


def bands_overlap(first: dict[str, Any], second: dict[str, Any]) -> bool:
    low_1, high_1 = band_bounds(first)
    low_2, high_2 = band_bounds(second)
    return low_1 < high_2 and low_2 < high_1


def validate(matrix: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(matrix, dict):
        return ["Rules matrix root must be a JSON object"]

    for key in ("matrix_id", "matrix_version", "status", "owner", "verified_on", "rule_groups", "rules"):
        if matrix.get(key) in (None, "", [], {}):
            errors.append(f"Missing required value: {key}")

    if matrix.get("status") not in MATRIX_STATUSES:
        errors.append("status must be draft, approved, or retired")
    version = matrix.get("matrix_version")
    if isinstance(version, str) and not SEMVER_PATTERN.fullmatch(version):
        errors.append("matrix_version must be semantic version text such as 1.0.0 or 0.1.0-draft")
    if matrix.get("verified_on") not in (None, "") and parse_iso_date(matrix.get("verified_on")) is None:
        errors.append("verified_on must be an ISO date (YYYY-MM-DD) for the official source check")

    groups: dict[str, dict[str, Any]] = {}
    raw_groups = matrix.get("rule_groups")
    if not isinstance(raw_groups, list) or not raw_groups:
        errors.append("rule_groups must be a non-empty array")
        raw_groups = []
    for index, group in enumerate(raw_groups):
        if not isinstance(group, dict):
            errors.append(f"rule_groups[{index}] must be an object")
            continue
        group_id = group.get("group_id")
        if not isinstance(group_id, str) or not group_id.strip():
            errors.append(f"rule_groups[{index}].group_id is required")
            continue
        if group_id in groups:
            errors.append(f"Duplicate rule_group group_id: {group_id}")
        groups[group_id] = group
        if group.get("condition_type") not in CONDITION_TYPES:
            errors.append(f"{group_id}.condition_type must be numeric_band or nws_alert_event")
        if group.get("condition_type") == "numeric_band":
            if not isinstance(group.get("parameter"), str) or not group["parameter"].strip():
                errors.append(f"{group_id}.parameter is required for numeric_band groups")
            if not isinstance(group.get("unit"), str) or not group["unit"].strip():
                errors.append(f"{group_id}.unit is required for numeric_band groups")
        if not isinstance(group.get("contiguous"), bool):
            errors.append(f"{group_id}.contiguous must be true or false")
        source_urls = group.get("source_urls")
        if not isinstance(source_urls, list) or not source_urls:
            errors.append(f"{group_id}.source_urls must be a non-empty array")
        else:
            for url in source_urls:
                if not valid_https_url(url):
                    errors.append(f"{group_id}.source_urls must contain HTTPS URLs without credentials")

    rules: list[dict[str, Any]] = []
    raw_rules = matrix.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        errors.append("rules must be a non-empty array")
        raw_rules = []
    for index, raw in enumerate(raw_rules):
        if not isinstance(raw, dict):
            errors.append(f"rules[{index}] must be an object")
            continue
        rule_id = raw.get("rule_id")
        label = f"rules[{index}] ({rule_id})"
        for key in (
            "rule_id",
            "group_id",
            "label",
            "status",
            "effective_from",
            "store_actions",
            "human_review_required",
            "auto_close_allowed",
            "severity_level",
            "source_citation",
            "source_urls",
        ):
            if raw.get(key) in (None, "", [], {}) and key not in ("auto_close_allowed",):
                errors.append(f"{label} is missing {key}")
        if raw.get("group_id") not in groups:
            errors.append(f"{label} references an unknown group_id")
        if raw.get("status") not in RULE_STATUSES:
            errors.append(f"{label} has unsupported status")

        start = parse_iso_date(raw.get("effective_from"))
        if start is None:
            errors.append(f"{label}.effective_from must be an ISO date")
        end: date | None = None
        if raw.get("effective_to") not in (None, ""):
            end = parse_iso_date(raw.get("effective_to"))
            if end is None:
                errors.append(f"{label}.effective_to must be an ISO date or null")
            elif start is not None and end <= start:
                errors.append(f"{label}.effective_to must be after effective_from")

        actions = raw.get("store_actions")
        if not isinstance(actions, list) or not actions:
            errors.append(f"{label}.store_actions must be a non-empty array")
        else:
            for action in actions:
                if isinstance(action, str) and FORBIDDEN_ACTION_PATTERN.search(action):
                    errors.append(f"{label} store action must not close, discipline, terminate, suspend, or automate: {action}")
                elif action not in STORE_ACTIONS:
                    errors.append(f"{label} has unsupported store action: {action}")

        if raw.get("human_review_required") is not True:
            errors.append(f"{label}.human_review_required must be true")
        if raw.get("auto_close_allowed") is not False:
            errors.append(f"{label}.auto_close_allowed must be false; rules never close stores or discipline staff")
        severity = raw.get("severity_level")
        if not isinstance(severity, int) or isinstance(severity, bool) or not 1 <= severity <= 4:
            errors.append(f"{label}.severity_level must be an integer from 1 through 4")
        if not isinstance(raw.get("source_citation"), str) or not raw["source_citation"].strip():
            errors.append(f"{label}.source_citation is required")
        urls = raw.get("source_urls")
        if not isinstance(urls, list) or not urls:
            errors.append(f"{label}.source_urls must be a non-empty array")
        else:
            for url in urls:
                if not valid_https_url(url):
                    errors.append(f"{label}.source_urls must contain HTTPS URLs without credentials")
        if raw.get("source_verified_on") not in (None, "") and parse_iso_date(raw.get("source_verified_on")) is None:
            errors.append(f"{label}.source_verified_on must be an ISO date")
        if raw.get("status") == "active" and parse_iso_date(raw.get("source_verified_on")) is None:
            errors.append(f"{label} is active and requires source_verified_on as an ISO date")

        group = groups.get(raw.get("group_id"), {})
        lower = raw.get("min_inclusive")
        upper = raw.get("max_exclusive")
        if group.get("condition_type") == "numeric_band":
            pending = raw.get("status") == "pending_source_verification"
            if lower is None and upper is None and not pending:
                errors.append(f"{label} needs min_inclusive or max_exclusive unless pending_source_verification")
            for name, bound in (("min_inclusive", lower), ("max_exclusive", upper)):
                if bound is not None and not is_number(bound):
                    errors.append(f"{label}.{name} must be a number or null")
            if is_number(lower) and is_number(upper) and lower >= upper:
                errors.append(f"{label} has min_inclusive at or above max_exclusive")
            if raw.get("nws_event_names") not in (None, []):
                errors.append(f"{label} numeric rules must not set nws_event_names")
        elif group.get("condition_type") == "nws_alert_event":
            names = raw.get("nws_event_names")
            if not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() for n in names):
                errors.append(f"{label}.nws_event_names must be a non-empty array of event names")
            if lower is not None or upper is not None:
                errors.append(f"{label} event rules must not set numeric bounds")

        if start is not None:
            rules.append(
                {
                    "rule_id": rule_id,
                    "group_id": raw.get("group_id"),
                    "status": raw.get("status"),
                    "effective_from": start,
                    "effective_to": end,
                    "min_inclusive": lower if is_number(lower) else None,
                    "max_exclusive": upper if is_number(upper) else None,
                }
            )

    # Same rule_id versions must not be in force at the same time.
    for first_index, first in enumerate(rules):
        for second in rules[first_index + 1 :]:
            if first["rule_id"] == second["rule_id"] and windows_overlap(first, second):
                errors.append(f"Overlapping effective windows for rule_id {first['rule_id']}")

    # Threshold bands in one group must not overlap while in force.
    for group_id, group in groups.items():
        if group.get("condition_type") != "numeric_band":
            continue
        banded = [rule for rule in rules if rule["group_id"] == group_id and is_banded(rule)]
        for first_index, first in enumerate(banded):
            for second in banded[first_index + 1 :]:
                if windows_overlap(first, second) and bands_overlap(first, second):
                    errors.append(
                        f"Overlapping thresholds in {group_id}: {first['rule_id']} and {second['rule_id']}"
                    )

        # Contiguous groups must leave no gap between bands in force on each change date.
        if group.get("contiguous") is True:
            change_dates = sorted({rule["effective_from"] for rule in banded})
            for change_date in change_dates:
                active = [
                    rule
                    for rule in banded
                    if rule["status"] not in ("retired", "pending_source_verification")
                    and rule["effective_from"] <= change_date < effective_end(rule)
                ]
                active.sort(key=lambda rule: band_bounds(rule)[0])
                for lower_rule, upper_rule in zip(active, active[1:]):
                    if lower_rule["max_exclusive"] != upper_rule["min_inclusive"]:
                        errors.append(
                            f"Thresholds are not contiguous in {group_id} on {change_date.isoformat()}: "
                            f"{lower_rule['rule_id']} and {upper_rule['rule_id']}"
                        )
                if active and active[-1]["max_exclusive"] is not None:
                    errors.append(
                        f"The last band in contiguous group {group_id} must be open-ended on {change_date.isoformat()}"
                    )

    for path, value in iter_strings(matrix):
        if EMAIL_PATTERN.search(value):
            errors.append(f"Personal contact details are not allowed; use a role reference: {path}")
        if re.search(r"://[^/\s]*@", value):
            errors.append(f"Embedded URL credentials are not allowed: {path}")

    if not allow_draft:
        if matrix.get("status") != "approved":
            errors.append("Deployable rules matrices must have status approved")
        for key in ("approved_by",):
            if not isinstance(matrix.get(key), str) or not matrix[key].strip():
                errors.append(f"Deployable rules matrices require {key}")
        if parse_iso_date(matrix.get("verified_on")) is None:
            errors.append("Deployable rules matrices require verified_on as YYYY-MM-DD")
        for raw in raw_rules:
            if isinstance(raw, dict) and raw.get("status") not in DEPLOYABLE_RULE_STATUSES:
                errors.append(
                    f"Rule {raw.get('rule_id')} has status {raw.get('status')}; deployable matrices allow only active or retired rules"
                )
        for path, value in iter_strings(matrix):
            if is_placeholder(value):
                errors.append(f"Placeholder is not allowed in a deployable rules matrix: {path}")

    return sorted(set(errors))


def main() -> int:
    args = parse_args()
    try:
        matrix = json.loads(args.matrix.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Rules matrix not found: {args.matrix}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors = validate(matrix, allow_draft=args.allow_draft)
    if errors:
        print("Rules matrix is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    print(f"Rules matrix is valid ({state}): {args.matrix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
