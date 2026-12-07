#!/usr/bin/env python3
"""Generate deterministic, clearly labeled synthetic basket lines for c-store or QSR analysis.

Every row has synthetic_flag = true. Locations, transactions, items and prices are invented.
Loyalty appears only as an aggregate status, never as an identifier. The c-store output includes
split fuel and inside tickets that share a visit key, so visit-window baskets can be tested.
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any


DAYPARTS = [("morning", 0.30), ("midday", 0.30), ("evening", 0.25), ("overnight", 0.15)]
LOYALTY = [("member", 0.35), ("non_member", 0.65)]

# item_id, line_type, item_name, category, menu_family, unit_price, weight
C_STORE_FUEL = [
    ("FUEL-REG-87", "fuel", "Regular 87 fuel gallon", "fuel", "fuel", 3.19, 0.55),
    ("FUEL-PRM-93", "fuel", "Premium 93 fuel gallon", "fuel", "fuel", 3.89, 0.20),
    ("FUEL-DSL", "fuel", "Diesel gallon", "fuel", "fuel", 3.79, 0.25),
]
C_STORE_INSIDE = [
    ("COF-MED", "beverage", "Medium coffee", "hot_beverage", "coffee", 2.19, 0.18),
    ("RG-DOG", "food", "Roller grill hot dog", "hot_food", "roller_grill", 2.49, 0.08),
    ("ENG-DRK", "beverage", "Energy drink", "cold_beverage", "energy", 3.29, 0.10),
    ("SNK-CHIPS", "merchandise", "Chips", "snacks", "chips", 2.29, 0.12),
    ("SNK-CANDY", "merchandise", "Candy bar", "snacks", "candy", 1.79, 0.10),
    ("WTR-BTL", "beverage", "Bottled water", "cold_beverage", "water", 1.99, 0.10),
    ("SND-PRE", "food", "Prepared sandwich", "hot_food", "sandwich", 5.49, 0.06),
]
QSR_MENU = [
    ("BRG-CLS", "food", "Classic burger", "burgers", "burgers", 5.49, 0.30),
    ("BRG-SPC", "food", "Spicy chicken sandwich", "chicken", "chicken", 5.99, 0.18),
    ("NUG-6", "food", "Six piece nuggets", "chicken", "chicken", 4.79, 0.12),
    ("FRY-MED", "food", "Medium fries", "sides", "sides", 2.79, 0.20),
    ("DRK-MED", "beverage", "Medium soda", "beverages", "beverages", 2.39, 0.12),
    ("SHK-VAN", "beverage", "Vanilla shake", "beverages", "beverages", 3.99, 0.08),
]
# A la carte sides and drinks are rare on purpose: most of their volume sits inside combos.
QSR_A_LA_CARTE = [
    ("BRG-CLS", "food", "Classic burger", "burgers", "burgers", 5.49, 0.30),
    ("BRG-SPC", "food", "Spicy chicken sandwich", "chicken", "chicken", 5.99, 0.20),
    ("NUG-6", "food", "Six piece nuggets", "chicken", "chicken", 4.79, 0.25),
    ("SHK-VAN", "beverage", "Vanilla shake", "beverages", "beverages", 3.99, 0.15),
    ("FRY-MED", "food", "Medium fries", "sides", "sides", 2.79, 0.05),
    ("DRK-MED", "beverage", "Medium soda", "beverages", "beverages", 2.39, 0.05),
]
COMBO_HEADER = ("CMB-1", "combo", "Classic combo header", "combos", "combos", 8.49)
MODIFIER = ("MOD-XCHS", "modifier", "Extra cheese", "modifiers", "modifiers", 0.79)
FEE = ("BAG-FEE", "fee", "Bag fee", "fees", "fees", 0.10)
ANALYSIS_TYPES = {"beverage", "food", "merchandise", "modifier"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--segment", choices=["c-store", "qsr"], default="c-store")
    parser.add_argument("--baskets", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--locations", type=int, default=8)
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 1, 1))
    return parser.parse_args()


def weighted_choice(rng: random.Random, options: list[tuple[Any, ...]]) -> tuple[Any, ...]:
    total = sum(option[-1] for option in options)
    threshold = rng.random() * total
    cumulative = 0.0
    for option in options:
        cumulative += option[-1]
        if threshold <= cumulative:
            return option
    return options[-1]


def weighted_pair(rng: random.Random, options: list[tuple[str, float]]) -> str:
    return weighted_choice(rng, [(value, weight) for value, weight in options])[0]


def line(item: tuple[Any, ...], *, quantity: int = 1, combo_id: str = "", analysis: bool | None = None) -> dict[str, Any]:
    item_id, line_type, name, category, family, price = item[:6]
    if analysis is None:
        analysis = line_type in ANALYSIS_TYPES
    return {
        "item_id": item_id,
        "line_type": line_type,
        "item_name": name,
        "category": category,
        "menu_family": family,
        "quantity": quantity,
        "line_amount": round(price * quantity, 2),
        "combo_id": combo_id,
        "is_valid_sale": True,
        "is_analysis_line": analysis,
    }


def c_store_inside_items(rng: random.Random, daypart: str, count: int) -> list[dict[str, Any]]:
    """Pick inside items with daypart effects and a coffee-to-roller-grill cross-attach."""
    weights = []
    for item in C_STORE_INSIDE:
        weight = item[-1]
        if item[0] == "COF-MED" and daypart == "morning":
            weight *= 2.2
        if item[0] == "ENG-DRK" and daypart == "evening":
            weight *= 1.8
        weights.append(item[:-1] + (weight,))
    chosen = {weighted_choice(rng, weights)[0] for _ in range(count)}
    if "COF-MED" in chosen and rng.random() < 0.35:
        chosen.add("RG-DOG")
    items_by_id = {item[0]: item for item in C_STORE_INSIDE}
    inside = [line(items_by_id[item_id]) for item_id in sorted(chosen)]
    if rng.random() < 0.02:
        inside.append(line(FEE))
    return inside


def c_store_lines(rng: random.Random, daypart: str) -> list[list[dict[str, Any]]]:
    """Return ticket line groups. Fuel visits may split into a pump ticket and an inside ticket."""
    fuel_line = line(weighted_choice(rng, C_STORE_FUEL), quantity=rng.randint(6, 16))
    if rng.random() < 0.35:
        return [[fuel_line]]
    inside = c_store_inside_items(rng, daypart, rng.choice([1, 2]))
    if rng.random() < 0.15:
        return [[fuel_line], inside]
    return [[fuel_line, *inside]]


def c_store_store_only(rng: random.Random, daypart: str) -> list[list[dict[str, Any]]]:
    return [c_store_inside_items(rng, daypart, rng.choice([1, 2, 3]))]


def qsr_lines(rng: random.Random, combo_id: str) -> list[list[dict[str, Any]]]:
    if rng.random() < 0.30:
        main = "BRG-CLS" if rng.random() < 0.6 else "BRG-SPC"
        by_id = {item[0]: item for item in QSR_MENU}
        group = [
            line(COMBO_HEADER, combo_id=combo_id, analysis=False),
            line(by_id[main], combo_id=combo_id),
            line(by_id["FRY-MED"], combo_id=combo_id),
            line(by_id["DRK-MED"], combo_id=combo_id),
        ]
        if main == "BRG-CLS" and rng.random() < 0.12:
            group.append(line(MODIFIER))
        return [group]
    picks = {weighted_choice(rng, QSR_A_LA_CARTE)[0] for _ in range(rng.choice([1, 2, 3]))}
    by_id = {item[0]: item for item in QSR_MENU}
    group = [line(by_id[item_id]) for item_id in sorted(picks)]
    if "BRG-CLS" in picks and rng.random() < 0.12:
        group.append(line(MODIFIER))
    return [group]


def build_rows(args: argparse.Namespace, rng: random.Random) -> list[dict[str, Any]]:
    locations = [f"SYN-LOC-{index:02d}" for index in range(1, args.locations + 1)]
    rows: list[dict[str, Any]] = []
    transaction_number = 0
    for basket_number in range(1, args.baskets + 1):
        location_id = rng.choice(locations)
        business_date = args.start_date + timedelta(days=rng.randrange(args.days))
        daypart = weighted_pair(rng, DAYPARTS)
        loyalty = weighted_pair(rng, LOYALTY)
        visit_key = f"SYN-VIS-{basket_number:07d}"
        refund = rng.random() < 0.005

        if args.segment == "c-store":
            channel = "fuel_visit" if rng.random() < 0.4 else "store_only"
            ticket_groups = c_store_lines(rng, daypart) if channel == "fuel_visit" else c_store_store_only(rng, daypart)
        else:
            channel = weighted_pair(rng, [("in_store", 0.5), ("drive_thru", 0.4), ("delivery", 0.1)])
            ticket_groups = qsr_lines(rng, combo_id=f"SYN-CMB-{basket_number:07d}")

        for group in ticket_groups:
            transaction_number += 1
            transaction_id = f"SYN-TXN-{transaction_number:07d}"
            for index, item in enumerate(group, start=1):
                void = rng.random() < 0.01
                valid = not (void or refund)
                item_line = dict(item)
                item_line["is_valid_sale"] = valid
                item_line["is_analysis_line"] = bool(item["is_analysis_line"]) and valid
                rows.append(
                    {
                        "synthetic_flag": True,
                        # basket_id is the contract's basket key: the visit for c-store (visit_window), the ticket for QSR (transaction).
                        "basket_id": visit_key if args.segment == "c-store" else transaction_id,
                        "transaction_id": transaction_id,
                        "visit_group_key": visit_key,
                        "location_id": location_id,
                        "business_date": business_date.isoformat(),
                        "daypart": daypart,
                        "channel": channel,
                        "loyalty_status": loyalty,
                        "line_id": f"{transaction_id}-L{index:02d}",
                        "is_void": void,
                        "is_refund": refund,
                        **item_line,
                    }
                )
    return rows


FIELDNAMES = [
    "synthetic_flag",
    "basket_id",
    "transaction_id",
    "visit_group_key",
    "location_id",
    "business_date",
    "daypart",
    "channel",
    "loyalty_status",
    "line_id",
    "line_type",
    "item_id",
    "item_name",
    "category",
    "menu_family",
    "combo_id",
    "quantity",
    "line_amount",
    "is_void",
    "is_refund",
    "is_valid_sale",
    "is_analysis_line",
]


def main() -> int:
    args = parse_args()
    if not 1 <= args.baskets <= 50000:
        raise SystemExit("--baskets must be between 1 and 50000")
    if not 2 <= args.locations <= 100:
        raise SystemExit("--locations must be between 2 and 100")
    if not 14 <= args.days <= 366:
        raise SystemExit("--days must be between 14 and 366")

    rng = random.Random(args.seed)
    rows = build_rows(args, rng)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "synthetic_basket_lines.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(f"Generated {len(rows)} synthetic {args.segment} basket lines: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
