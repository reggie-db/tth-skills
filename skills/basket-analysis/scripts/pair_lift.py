#!/usr/bin/env python3
"""Pair co-occurrence, support, confidence, lift, leverage, and segment checks for a small basket-line CSV.

Standard library only. Intended for samples, reviews, and contract checks. For production scale,
use Spark FP-Growth or the SQL pair-count path in scripts/pair_counts.sql.

Input: one row per basket line with a basket_id column (the contract's basket key) and an item column.
Optional columns:
- is_valid_sale: rows whose value is not true, 1, or yes are dropped before anything is counted.
- is_analysis_line: only rows whose value is true, 1, or yes contribute items.

Denominator (shared with pair_counts.sql and basket_metrics.sql): N is the number of valid-sale
baskets, including baskets with no analysis items such as fuel-only visits. Pair support, lift,
and leverage use N. Confidence uses the count of baskets that contain the antecedent item.

Thresholds below 20 baskets are rejected because pair lift is unstable at small counts. Pairs below
the pair floor are not printed. Their count is reported on stderr as pairs_suppressed.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


MIN_BASKET_FLOOR = 20
MIN_SEGMENT_FLOOR = 10
TRUE_VALUES = {"true", "1", "yes"}
OUTPUT_FIELDS = [
    "item_a",
    "item_b",
    "baskets_a",
    "baskets_b",
    "baskets_ab",
    "support_ab",
    "confidence_a_to_b",
    "confidence_b_to_a",
    "lift",
    "leverage",
    "conviction_a_to_b",
    "lift_stable",
    "segment_lifts",
    "simpson_flag",
]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lines", type=Path, help="CSV of basket lines")
    parser.add_argument("--basket-col", default="basket_id", help="Basket key from the contract: transaction_id for transaction baskets, or the visit key for visit_window baskets.")
    parser.add_argument("--item-col", default="item_id", help="Item key used for pairs")
    parser.add_argument("--segment-col", help="Optional cut, such as daypart or location_cohort, for the Simpson check")
    parser.add_argument("--min-item-baskets", type=int, default=MIN_BASKET_FLOOR)
    parser.add_argument("--min-pair-baskets", type=int, default=MIN_BASKET_FLOOR)
    parser.add_argument("--min-segment-pair-baskets", type=int, default=MIN_SEGMENT_FLOOR)
    parser.add_argument("--stability-baskets", type=int, default=30, help="Pairs below this count are marked lift_stable=no")
    parser.add_argument("--top", type=int, default=25)
    parser.add_argument("--output", type=Path, help="Write CSV here instead of stdout")
    return parser.parse_args(argv)


def read_baskets(path: Path, basket_col: str, item_col: str, segment_col: str | None) -> dict[str, tuple[str, set[str]]]:
    """Return every valid-sale basket in the file, mapped to (segment, analysis items).

    A basket whose lines are all excluded from analysis (for example a fuel-only visit) is still
    returned with an empty item set, so it counts toward N.
    """
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        required = {basket_col, item_col} | ({segment_col} if segment_col else set())
        missing = sorted(required - fields)
        if missing:
            raise SystemExit(f"Missing columns in {path}: {', '.join(missing)}")
        has_valid_flag = "is_valid_sale" in fields
        has_analysis_flag = "is_analysis_line" in fields
        baskets: dict[str, tuple[str, set[str]]] = {}
        for row in reader:
            if has_valid_flag and row["is_valid_sale"].strip().lower() not in TRUE_VALUES:
                continue
            basket = row[basket_col].strip()
            if not basket:
                continue
            segment = row[segment_col].strip() if segment_col else "all"
            if basket in baskets and baskets[basket][0] != segment:
                raise SystemExit(f"Basket {basket} spans more than one {segment_col} value; choose a basket key at visit level")
            items = baskets.setdefault(basket, (segment, set()))[1]
            item = row[item_col].strip()
            if not item:
                continue
            if has_analysis_flag and row["is_analysis_line"].strip().lower() not in TRUE_VALUES:
                continue
            items.add(item)
    return baskets


def measures(n: int, count_a: int, count_b: int, count_ab: int) -> dict[str, float]:
    support_a = count_a / n
    support_b = count_b / n
    support_ab = count_ab / n
    expected = support_a * support_b
    confidence_ab = count_ab / count_a
    conviction = (1 - support_b) / (1 - confidence_ab) if confidence_ab < 1 else float("inf")
    return {
        "support_ab": support_ab,
        "confidence_a_to_b": confidence_ab,
        "confidence_b_to_a": count_ab / count_b,
        "lift": support_ab / expected,
        "leverage": support_ab - expected,
        "conviction_a_to_b": conviction,
    }


def simpson_flag(overall_lift: float, segment_lifts: list[float]) -> bool:
    """True when an eligible segment lift falls on the other side of 1.0 from the overall lift."""
    if not segment_lifts:
        return False
    overall_above = overall_lift >= 1.0
    return any((lift >= 1.0) != overall_above for lift in segment_lifts)


def build_rows(baskets: dict[str, tuple[str, set[str]]], args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, int]]:
    n = len(baskets)
    item_counts: Counter[str] = Counter()
    for _, items in baskets.values():
        item_counts.update(items)
    frequent = {item for item, count in item_counts.items() if count >= args.min_item_baskets}

    pair_counts: Counter[tuple[str, str]] = Counter()
    segment_totals: dict[str, list[Any]] = {}
    for segment, items in baskets.values():
        kept = sorted(items & frequent)
        pair_counts.update(itertools.combinations(kept, 2))
        total = segment_totals.setdefault(segment, [0, Counter(), Counter()])
        total[0] += 1
        total[1].update(kept)
        total[2].update(itertools.combinations(kept, 2))

    scored: list[tuple[tuple[float, int, str, str], dict[str, Any]]] = []
    retained = 0
    suppressed = 0
    for (item_a, item_b), count_ab in pair_counts.items():
        if count_ab < args.min_pair_baskets:
            suppressed += 1
            continue
        retained += 1
        overall = measures(n, item_counts[item_a], item_counts[item_b], count_ab)
        seg_lifts: dict[str, float] = {}
        if args.segment_col:
            for segment, (seg_n, seg_items, seg_pairs) in segment_totals.items():
                seg_ab = seg_pairs.get((item_a, item_b), 0)
                if seg_ab >= args.min_segment_pair_baskets and seg_items[item_a] and seg_items[item_b]:
                    seg_lifts[segment] = measures(seg_n, seg_items[item_a], seg_items[item_b], seg_ab)["lift"]
        conviction = overall["conviction_a_to_b"]
        row = {
            "item_a": item_a,
            "item_b": item_b,
            "baskets_a": item_counts[item_a],
            "baskets_b": item_counts[item_b],
            "baskets_ab": count_ab,
            "support_ab": f"{overall['support_ab']:.4f}",
            "confidence_a_to_b": f"{overall['confidence_a_to_b']:.4f}",
            "confidence_b_to_a": f"{overall['confidence_b_to_a']:.4f}",
            "lift": f"{overall['lift']:.4f}",
            "leverage": f"{overall['leverage']:.4f}",
            "conviction_a_to_b": "inf" if conviction == float("inf") else f"{conviction:.4f}",
            "lift_stable": "yes" if count_ab >= args.stability_baskets else "no",
            "segment_lifts": ";".join(f"{name}={value:.4f}" for name, value in sorted(seg_lifts.items())),
            "simpson_flag": "yes" if simpson_flag(overall["lift"], list(seg_lifts.values())) else "no",
        }
        scored.append(((-overall["lift"], -count_ab, item_a, item_b), row))

    scored.sort(key=lambda entry: entry[0])
    rows = [row for _, row in scored[: args.top]]
    stats = {"baskets": n, "frequent_items": len(frequent), "pairs_retained": retained, "pairs_suppressed": suppressed}
    return rows, stats


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.min_item_baskets < MIN_BASKET_FLOOR or args.min_pair_baskets < MIN_BASKET_FLOOR:
        print(f"Item and pair thresholds must be at least {MIN_BASKET_FLOOR} baskets", file=sys.stderr)
        return 2
    if args.min_segment_pair_baskets < MIN_SEGMENT_FLOOR:
        print(f"Segment pair threshold must be at least {MIN_SEGMENT_FLOOR} baskets", file=sys.stderr)
        return 2
    baskets = read_baskets(args.lines, args.basket_col, args.item_col, args.segment_col)
    if not baskets:
        print("No usable basket lines after filtering", file=sys.stderr)
        return 1

    rows, stats = build_rows(baskets, args)
    handle = args.output.open("w", newline="", encoding="utf-8") if args.output else sys.stdout
    try:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    finally:
        if args.output:
            handle.close()
    print(
        f"baskets={stats['baskets']} frequent_items={stats['frequent_items']} "
        f"pairs_retained={stats['pairs_retained']} pairs_suppressed={stats['pairs_suppressed']} rows_written={len(rows)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
