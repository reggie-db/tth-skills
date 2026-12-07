#!/usr/bin/env python3
"""Find k nearest peer stores with Gower distance, using only a feature contract's similarity features.

Gower similarity (Gower, 1971) averages per-feature similarities, weighted by the contract weights.
Numeric features use range-normalized absolute difference; ordinal features use normalized rank distance;
categorical and binary features match exactly. A feature missing for either store in a pair is left out
of that pair's average. The output reports the share of total weight actually compared (coverage) so that
thin comparisons remain visible. Intended for small extracts and reviews, not for full-fleet production runs.
"""

from __future__ import annotations

import argparse
import csv
import heapq
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


MISSING_LEVEL = "__missing__"
BINARY_TRUE = {"1", "true", "yes", "y"}
BINARY_FALSE = {"0", "false", "no", "n"}


@dataclass
class FeatureSpec:
    feature_id: str
    kind: str  # numeric, ordinal, categorical, binary
    weight: float
    missing_policy: str
    transform: str
    levels: list[str]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="CSV with one row per store")
    parser.add_argument("--contract", type=Path, required=True, help="Feature contract JSON")
    parser.add_argument("--id-column", default="location_id")
    parser.add_argument("--k", type=int, default=5, help="Peers per store")
    parser.add_argument("--output", type=Path, help="Output CSV path; defaults to stdout")
    parser.add_argument("--allow-draft", action="store_true", help="Permit a contract whose status is draft")
    return parser.parse_args()


def load_specs(contract: dict[str, Any]) -> list[FeatureSpec]:
    specs: list[FeatureSpec] = []
    for feature in contract.get("features", []):
        if feature.get("role") != "similarity":
            continue
        ftype = feature["type"]
        kind = {"categorical": "categorical", "ordinal": "ordinal", "binary": "binary", "numeric": "numeric"}[ftype]
        levels = list(feature.get("allowed_values") or [])
        if kind == "binary":
            levels = ["false", "true"]
        specs.append(
            FeatureSpec(
                feature_id=feature["feature_id"],
                kind=kind,
                weight=float(feature["weight"]),
                missing_policy=feature["missing_policy"],
                transform=feature.get("transform", "none"),
                levels=levels,
            )
        )
    return specs


def parse_value(spec: FeatureSpec, raw: str | None, store_id: str) -> Any:
    text = (raw or "").strip()
    if spec.kind == "numeric":
        if text == "":
            return None
        value = float(text)
        if spec.transform == "log1p":
            if value < 0:
                raise ValueError(f"{store_id}: {spec.feature_id} is negative and cannot use log1p")
            value = math.log1p(value)
        return value
    if spec.kind == "binary":
        lowered = text.lower()
        if lowered == "":
            value = None
        elif lowered in BINARY_TRUE:
            value = "true"
        elif lowered in BINARY_FALSE:
            value = "false"
        else:
            raise ValueError(f"{store_id}: {spec.feature_id} must be a binary value, got {raw!r}")
    else:
        value = text or None
        if value is not None and value not in spec.levels:
            raise ValueError(f"{store_id}: {spec.feature_id} value {value!r} is not an allowed value")

    if value is None:
        if spec.missing_policy == "require_value":
            raise ValueError(f"{store_id}: {spec.feature_id} is required but blank")
        if spec.missing_policy == "separate_missing_level" and spec.kind != "numeric":
            return MISSING_LEVEL
        return None
    if spec.kind == "ordinal":
        return float(spec.levels.index(value))
    return value


def feature_ranges(specs: list[FeatureSpec], rows: dict[str, list[Any]]) -> list[float]:
    ranges: list[float] = []
    for index, spec in enumerate(specs):
        if spec.kind == "numeric":
            observed = [row[index] for row in rows.values() if row[index] is not None]
            ranges.append(max(observed) - min(observed) if observed else 0.0)
        elif spec.kind == "ordinal":
            ranges.append(float(len(spec.levels) - 1))
        else:
            ranges.append(0.0)
    return ranges


def pair_similarity(spec: FeatureSpec, value_range: float, a: Any, b: Any) -> float:
    if spec.kind in {"numeric", "ordinal"}:
        if value_range <= 0:
            return 1.0
        return max(0.0, min(1.0, 1.0 - abs(a - b) / value_range))
    return 1.0 if a == b else 0.0


def display(spec: FeatureSpec, value: Any) -> str:
    if spec.kind == "ordinal":
        return spec.levels[int(value)]
    if spec.kind == "numeric":
        return f"{value:.4g}"
    return str(value)


def load_rows_from_records(
    records: list[dict[str, Any]], id_column: str, specs: list[FeatureSpec]
) -> tuple[dict[str, list[Any]], dict[str, list[str]]]:
    values: dict[str, list[Any]] = {}
    raw_display: dict[str, list[str]] = {}
    for line_number, record in enumerate(records, start=2):
        store_id = str(record.get(id_column) or "").strip()
        if not store_id:
            raise ValueError(f"record {line_number}: blank {id_column}")
        if store_id in values:
            raise ValueError(f"Duplicate {id_column}: {store_id}")
        values[store_id] = [parse_value(spec, record.get(spec.feature_id), store_id) for spec in specs]
        raw_display[store_id] = [str(record.get(spec.feature_id) or "") for spec in specs]
    return values, raw_display


def load_rows(path: Path, id_column: str, specs: list[FeatureSpec]) -> tuple[dict[str, list[Any]], dict[str, list[str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        required = [id_column] + [spec.feature_id for spec in specs]
        missing = [column for column in required if column not in header]
        if missing:
            raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}")
        records = list(reader)
    return load_rows_from_records(records, id_column, specs)


def explain(
    specs: list[FeatureSpec],
    ranges: list[float],
    raw: dict[str, list[str]],
    values: dict[str, list[Any]],
    store_id: str,
    peer_id: str,
) -> tuple[list[str], list[str]]:
    shared: list[str] = []
    differing: list[tuple[float, int, str]] = []
    for index, spec in enumerate(specs):
        a, b = values[store_id][index], values[peer_id][index]
        if a is None or b is None:
            continue
        similarity = pair_similarity(spec, ranges[index], a, b)
        if similarity == 1.0:
            shared.append(spec.feature_id)
        else:
            text = f"{spec.feature_id}: {raw[store_id][index] or 'blank'} vs {raw[peer_id][index] or 'blank'}"
            differing.append((similarity, index, text))
    differing.sort(key=lambda item: (item[0], item[1]))
    return shared, [text for _, _, text in differing[:3]]


def find_peers(
    specs: list[FeatureSpec],
    values: dict[str, list[Any]],
    raw: dict[str, list[str]],
    k: int,
) -> list[dict[str, Any]]:
    ranges = feature_ranges(specs, values)
    total_weight = sum(spec.weight for spec in specs)
    store_ids = sorted(values)
    output: list[dict[str, Any]] = []

    for store_id in store_ids:
        candidates: list[tuple[float, str, float, float]] = []
        for peer_id in store_ids:
            if peer_id == store_id:
                continue
            numerator = 0.0
            denominator = 0.0
            for index, spec in enumerate(specs):
                a, b = values[store_id][index], values[peer_id][index]
                if a is None or b is None:
                    continue
                numerator += spec.weight * pair_similarity(spec, ranges[index], a, b)
                denominator += spec.weight
            if denominator == 0:
                continue
            similarity = numerator / denominator
            candidates.append((1.0 - similarity, peer_id, similarity, denominator / total_weight))

        for rank, (distance, peer_id, similarity, coverage) in enumerate(
            heapq.nsmallest(k, candidates, key=lambda item: (item[0], item[1])), start=1
        ):
            shared, differing = explain(specs, ranges, raw, values, store_id, peer_id)
            output.append(
                {
                    "store_id": store_id,
                    "peer_rank": rank,
                    "peer_id": peer_id,
                    "similarity": round(similarity, 4),
                    "distance": round(distance, 4),
                    "weight_coverage": round(coverage, 3),
                    "shared_features": ";".join(shared),
                    "differing_features": " | ".join(differing),
                }
            )
    return output


def main() -> int:
    args = parse_args()
    if args.k < 1:
        raise SystemExit("--k must be at least 1")
    try:
        contract = json.loads(args.contract.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as error:
        print(f"Cannot read contract: {error}", file=sys.stderr)
        return 2
    if contract.get("status") == "draft" and not args.allow_draft:
        print("Contract status is draft; pass --allow-draft for exploratory runs.", file=sys.stderr)
        return 2
    if contract.get("synthetic_data") is True:
        print("NOTE: contract is marked synthetic_data; outputs are for pipeline testing only.", file=sys.stderr)

    specs = load_specs(contract)
    if not specs:
        print("Contract has no similarity features.", file=sys.stderr)
        return 2
    try:
        values, raw = load_rows(args.input, args.id_column, specs)
    except (ValueError, FileNotFoundError) as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 2
    if len(values) < 2:
        print("At least two stores are required.", file=sys.stderr)
        return 2

    rows = find_peers(specs, values, raw, args.k)
    fieldnames = [
        "store_id", "peer_rank", "peer_id", "similarity", "distance",
        "weight_coverage", "shared_features", "differing_features",
    ]
    handle = args.output.open("w", newline="", encoding="utf-8") if args.output else sys.stdout
    try:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    finally:
        if args.output:
            handle.close()

    short = len(values) - len({row["store_id"] for row in rows if row["peer_rank"] == args.k})
    print(
        f"Scored {len(values)} stores on {len(specs)} similarity features; wrote {len(rows)} peer rows; "
        f"{short} store(s) have fewer than {args.k} comparable peers.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
