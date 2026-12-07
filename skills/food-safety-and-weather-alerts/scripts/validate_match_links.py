#!/usr/bin/env python3
"""Validate recall match-link rows without dependencies.

A link is a candidate until a named reviewer role confirms it. An AI-ranked
match (match_rule starting with ai_) can never be confirmed, whatever name is
attached to it. A confirmed link needs reviewed_by, decision_at, and reason.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


LINK_STATUSES = {"candidate", "confirmed", "rejected", "superseded"}
MATCH_RULES = {
    "lot_exact",
    "gtin_exact",
    "supplier_exact",
    "description_rule",
    "ai_similarity",
    "ai_search",
    "ai_extract",
}
SCOPE_BASES = {
    "lot_exact",
    "gtin_exact",
    "supplier_exact",
    "description_candidate",
    "ai_candidate",
    "state_only",
}
REQUIRED_FIELDS = ("link_key", "alert_key", "match_rule", "scope_basis", "status")
DECISION_AT = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?")
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("links", type=Path, help="JSON file: a list of link rows, or {\"links\": [...]}")
    return parser.parse_args()


def iter_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for child in value.values() for text in iter_strings(child)]
    if isinstance(value, list):
        return [text for child in value for text in iter_strings(child)]
    return []


def non_empty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_row(row: Any, index: int) -> list[str]:
    if not isinstance(row, dict):
        return [f"links[{index}] must be an object"]

    label = f"links[{index}] ({row.get('link_key')})"
    errors: list[str] = []
    for field in REQUIRED_FIELDS:
        if not non_empty(row.get(field)):
            errors.append(f"{label} is missing {field}")

    status = row.get("status")
    rule = row.get("match_rule")
    scope = row.get("scope_basis")
    if status is not None and status not in LINK_STATUSES:
        errors.append(f"{label} has unsupported status: {status}")
    if rule is not None and rule not in MATCH_RULES:
        errors.append(f"{label} has unsupported match_rule: {rule}")
    if scope is not None and scope not in SCOPE_BASES:
        errors.append(f"{label} has unsupported scope_basis: {scope}")

    is_ai = isinstance(rule, str) and rule.startswith("ai_")
    if is_ai and scope != "ai_candidate":
        errors.append(f"{label}: AI match rules must use scope_basis ai_candidate")
    if scope == "ai_candidate" and not is_ai:
        errors.append(f"{label}: scope_basis ai_candidate requires an ai_ match_rule")
    if is_ai and status == "confirmed":
        errors.append(
            f"{label}: {rule} output stays candidate until a named reviewer confirms; "
            "it cannot be confirmed automatically"
        )

    if status == "confirmed":
        if not non_empty(row.get("reviewed_by")):
            errors.append(f"{label}: confirmed links require reviewed_by (a reviewer role)")
        decision_at = row.get("decision_at")
        if not isinstance(decision_at, str) or not DECISION_AT.fullmatch(decision_at):
            errors.append(f"{label}: confirmed links require decision_at as an ISO date or timestamp")
        if not non_empty(row.get("reason")):
            errors.append(f"{label}: confirmed links require a reason")

    for text in iter_strings(row):
        if EMAIL_PATTERN.search(text):
            errors.append(f"{label}: personal contact details are not allowed; use a role reference")
            break
    return errors


def validate_links(payload: Any) -> list[str]:
    if isinstance(payload, dict) and "links" in payload:
        rows = payload["links"]
    elif isinstance(payload, list):
        rows = payload
    else:
        return ["Root must be a list of link rows or an object with a links array"]
    if not isinstance(rows, list):
        return ["links must be an array"]

    errors: list[str] = []
    for index, row in enumerate(rows):
        errors.extend(validate_row(row, index))
    return errors


def main() -> int:
    args = parse_args()
    try:
        payload = json.loads(args.links.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Match-link file not found: {args.links}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors = validate_links(payload)
    if errors:
        print("Match links are invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    count = len(payload["links"]) if isinstance(payload, dict) else len(payload)
    print(f"Match links are valid: {args.links} ({count} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
