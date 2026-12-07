#!/usr/bin/env python3
"""Rank retail use-case candidates on value and feasibility without external dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_WEIGHTS = SKILL_DIR / "assets" / "scoring-weights.json"
ID_PATTERN = re.compile(r"[a-z][a-z0-9_]{2,62}")
SEGMENTS = {"qsr", "c-store", "both"}
SCORE_BASES = {"interview", "evidence", "mixed"}
GROUPS = {"value", "feasibility"}
MERMAID_UNSAFE = re.compile(r"[:\[\],;#%\"]")
LABEL_LIMIT = 40


class InputError(Exception):
    """Raised when candidate data cannot be ordered safely."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path, help="Candidates JSON, see assets/candidates.example.json")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    return parser.parse_args()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_weights(weights: Any) -> list[str]:
    if not isinstance(weights, dict):
        return ["weights root must be an object"]
    errors: list[str] = []

    scale = weights.get("scale")
    if not isinstance(scale, dict) or not all(isinstance(scale.get(k), int) and not isinstance(scale.get(k), bool) for k in ("min", "max")) or scale["min"] >= scale["max"]:
        errors.append("scale.min and scale.max must be integers with min < max")

    blend = weights.get("priority_blend")
    if not isinstance(blend, dict) or set(blend) != {"value", "feasibility"} or not all(is_number(v) and v >= 0 for v in blend.values()):
        errors.append("priority_blend must contain non-negative value and feasibility numbers")
    elif abs(sum(blend.values()) - 1.0) > 1e-9:
        errors.append("priority_blend must sum to 1")

    dimensions = weights.get("dimensions")
    if not isinstance(dimensions, dict) or not dimensions:
        return errors + ["dimensions must be a non-empty object"]
    groups_seen: set[str] = set()
    for name, dimension in dimensions.items():
        if not isinstance(dimension, dict):
            errors.append(f"dimensions.{name} must be an object")
            continue
        if dimension.get("group") not in GROUPS:
            errors.append(f"dimensions.{name}.group must be value or feasibility")
        else:
            groups_seen.add(dimension["group"])
        if not is_number(dimension.get("weight")) or dimension["weight"] <= 0:
            errors.append(f"dimensions.{name}.weight must be a positive number")
    for group in sorted(GROUPS - groups_seen):
        errors.append(f"at least one dimension must belong to group {group}")
    if "risk" not in dimensions:
        errors.append("dimensions.risk is required for the compliance review gate")

    gates = weights.get("gates")
    if not isinstance(gates, dict) or not isinstance(gates.get("risk_review_at_or_below"), int):
        errors.append("gates.risk_review_at_or_below must be an integer")
    return errors


def validate_candidates(document: Any, weights: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(document, dict):
        return [], ["candidate file root must be an object"]
    raw = document.get("candidates")
    if not isinstance(raw, list) or not raw:
        return [], ["candidates must be a non-empty array"]

    low, high = weights["scale"]["min"], weights["scale"]["max"]
    dimensions = weights["dimensions"]
    errors: list[str] = []
    seen: set[str] = set()
    output: list[dict[str, Any]] = []

    for index, item in enumerate(raw):
        path = f"candidates[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{path} must be an object")
            continue
        candidate_id = item.get("id")
        if not isinstance(candidate_id, str) or not ID_PATTERN.fullmatch(candidate_id):
            errors.append(f"{path}.id must be lowercase snake_case, 3-63 characters")
            continue
        if candidate_id in seen:
            errors.append(f"Duplicate candidate id: {candidate_id}")
            continue
        seen.add(candidate_id)
        path = f"candidates[{candidate_id}]"

        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append(f"{path}.title is required")
        is_foundation = item.get("is_foundation", False)
        if not isinstance(is_foundation, bool):
            errors.append(f"{path}.is_foundation must be true or false")
        segment = item.get("segment", "both")
        if segment not in SEGMENTS:
            errors.append(f"{path}.segment must be one of {sorted(SEGMENTS)}")
        basis = item.get("score_basis", "interview")
        if basis not in SCORE_BASES:
            errors.append(f"{path}.score_basis must be one of {sorted(SCORE_BASES)}")
        depends_on = item.get("depends_on", [])
        if not isinstance(depends_on, list) or not all(isinstance(v, str) for v in depends_on):
            errors.append(f"{path}.depends_on must be an array of candidate ids")
            depends_on = []

        scores = item.get("scores")
        if not isinstance(scores, dict):
            errors.append(f"{path}.scores is required")
            continue
        unknown = sorted(set(scores) - set(dimensions))
        if unknown:
            errors.append(f"{path}.scores has unknown dimensions: {', '.join(unknown)}")
        score_ok = True
        for name in dimensions:
            value = scores.get(name)
            if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                errors.append(f"{path}.scores.{name} must be an integer from {low} to {high}")
                score_ok = False
        if not score_ok:
            continue

        output.append(
            {
                "id": candidate_id,
                "title": title.strip() if isinstance(title, str) else candidate_id,
                "is_foundation": bool(is_foundation),
                "segment": segment,
                "score_basis": basis,
                "depends_on": depends_on,
                "scores": {name: scores[name] for name in dimensions},
            }
        )
    return output, errors


def group_index(scores: dict[str, int], dimensions: dict[str, Any], group: str) -> float:
    members = [(name, dim) for name, dim in dimensions.items() if dim["group"] == group]
    total = sum(dim["weight"] for _, dim in members)
    return sum(dim["weight"] * scores[name] for name, dim in members) / total


def score_candidates(candidates: list[dict[str, Any]], weights: dict[str, Any]) -> None:
    dimensions = weights["dimensions"]
    blend = weights["priority_blend"]
    low, high = weights["scale"]["min"], weights["scale"]["max"]
    for candidate in candidates:
        value = group_index(candidate["scores"], dimensions, "value")
        feasibility = group_index(candidate["scores"], dimensions, "feasibility")
        candidate["value"] = round(value, 2)
        candidate["feasibility"] = round(feasibility, 2)
        candidate["priority"] = blend["value"] * value + blend["feasibility"] * feasibility
        candidate["x"] = min(1.0, max(0.0, (feasibility - low) / (high - low)))
        candidate["y"] = min(1.0, max(0.0, (value - low) / (high - low)))


def order_candidates(candidates: list[dict[str, Any]], foundation_first: bool) -> list[dict[str, Any]]:
    by_id = {candidate["id"]: candidate for candidate in candidates}
    def sort_key(candidate: dict[str, Any]) -> tuple[Any, ...]:
        tier = (0 if candidate["is_foundation"] else 1) if foundation_first else 0
        return (tier, -candidate["priority"], candidate["id"])

    ordered: list[dict[str, Any]] = []
    placed: set[str] = set()
    visiting: list[str] = []

    def place(candidate: dict[str, Any]) -> None:
        if candidate["id"] in placed:
            return
        if candidate["id"] in visiting:
            raise InputError("Dependency cycle: " + " -> ".join(visiting + [candidate["id"]]))
        visiting.append(candidate["id"])
        for dependency in candidate["depends_on"]:
            if dependency in by_id:
                place(by_id[dependency])
        visiting.pop()
        placed.add(candidate["id"])
        ordered.append(candidate)

    for candidate in sorted(candidates, key=sort_key):
        place(candidate)
    return ordered


def build_rows(ordered: list[dict[str, Any]], weights: dict[str, Any]) -> list[dict[str, Any]]:
    by_id = {candidate["id"] for candidate in ordered}
    gate = weights["gates"]["risk_review_at_or_below"]
    rows: list[dict[str, Any]] = []
    for rank, candidate in enumerate(ordered, start=1):
        flags: list[str] = []
        if candidate["is_foundation"]:
            flags.append("foundation")
        in_set = [d for d in candidate["depends_on"] if d in by_id]
        external = [d for d in candidate["depends_on"] if d not in by_id]
        if in_set:
            flags.append("needs " + ", ".join(in_set))
        if external:
            flags.append("external " + ", ".join(external))
        if candidate["scores"]["risk"] <= gate:
            flags.append("compliance review")
        rows.append(
            {
                "rank": rank,
                "id": candidate["id"],
                "title": candidate["title"],
                "type": "foundation" if candidate["is_foundation"] else "use case",
                "segment": candidate["segment"],
                "score_basis": candidate["score_basis"],
                "value": candidate["value"],
                "feasibility": candidate["feasibility"],
                "priority": round(candidate["priority"], 2),
                "flags": flags,
                "x": candidate["x"],
                "y": candidate["y"],
            }
        )
    return rows


def mermaid_label(rank: int, title: str) -> str:
    cleaned = MERMAID_UNSAFE.sub(" ", title)
    cleaned = " ".join(cleaned.split())[:LABEL_LIMIT].rstrip()
    return f"{rank} {cleaned}"


def quadrant_source(rows: list[dict[str, Any]]) -> str:
    lines = [
        "quadrantChart",
        "    title Value by feasibility",
        "    x-axis Harder --> Easier",
        "    y-axis Lower value --> Higher value",
        "    quadrant-1 Do next",
        "    quadrant-2 Build foundations then pursue",
        "    quadrant-3 Deprioritize",
        "    quadrant-4 Fill-ins",
    ]
    for row in rows:
        lines.append(f"    {mermaid_label(row['rank'], row['title'])}: [{row['x']:.2f}, {row['y']:.2f}]")
    return "\n".join(lines)


def markdown_report(rows: list[dict[str, Any]], weights: dict[str, Any]) -> str:
    lines = [
        "| Rank | Candidate | Type | Segment | Value | Feasibility | Priority | Score basis | Flags |",
        "|---:|---|---|---|---:|---:|---:|---|---|",
    ]
    for row in rows:
        title = row["title"].replace("|", "/")
        flags = "; ".join(row["flags"]) or "-"
        lines.append(
            f"| {row['rank']} | {title} | {row['type']} | {row['segment']} | {row['value']:.2f} | "
            f"{row['feasibility']:.2f} | {row['priority']:.2f} | {row['score_basis']} | {flags} |"
        )
    lines.extend(
        [
            "",
            f"Weights version {weights['weights_version']}. Priority = {weights['priority_blend']['value']} x value "
            f"+ {weights['priority_blend']['feasibility']} x feasibility. Foundations are ordered first and every "
            "in-set dependency is placed before its dependents.",
            "",
            "```mermaid",
            quadrant_source(rows),
            "```",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    try:
        weights = load_json(args.weights)
        document = load_json(args.candidates)
    except FileNotFoundError as error:
        print(f"File not found: {error.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    weight_errors = validate_weights(weights)
    if weight_errors:
        print("Scoring weights are invalid:", file=sys.stderr)
        for error in weight_errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    candidates, errors = validate_candidates(document, weights)
    if errors:
        print("Candidates are invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    score_candidates(candidates, weights)
    try:
        ordered = order_candidates(candidates, weights["ordering"]["foundation_first"])
    except InputError as error:
        print(f"Candidates are invalid: {error}", file=sys.stderr)
        return 1

    rows = build_rows(ordered, weights)
    if args.format == "json":
        payload = {
            "weights_version": weights["weights_version"],
            "candidate_count": len(rows),
            "ranking": [{k: v for k, v in row.items() if k not in {"x", "y"}} for row in rows],
            "quadrant_mermaid": quadrant_source(rows),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(markdown_report(rows, weights))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
