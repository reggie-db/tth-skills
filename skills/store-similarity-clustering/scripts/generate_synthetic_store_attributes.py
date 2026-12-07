#!/usr/bin/env python3
"""Generate deterministic, clearly labeled SYNTHETIC store attributes for pipeline tests and demonstrations.

The stores are fictional. Five planted archetypes (travel center, drive-thru full menu, compact inline,
fuel c-store, kiosk) give clustering and peer lookups a known structure to recover. Performance columns are
written to a separate file so that cohorts can be evaluated without being formed from sales.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from typing import Any


GENERATOR_VERSION = "0.1.0"
SYNTHETIC_LABEL = "SYNTHETIC - fictional stores generated for pipeline testing; not production data"
REGIONS = ["northeast", "midwest", "south", "west"]
CLIMATE_BY_REGION = {
    "northeast": [("cold", 0.6), ("mixed", 0.4)],
    "midwest": [("cold", 0.5), ("mixed", 0.5)],
    "south": [("hot_humid", 0.6), ("mixed", 0.4)],
    "west": [("hot_dry", 0.4), ("marine", 0.3), ("mixed", 0.3)],
}
ARCHETYPES = [
    ("travel_center", 0.10),
    ("drive_thru_full", 0.30),
    ("inline_compact", 0.25),
    ("fuel_c_store", 0.25),
    ("kiosk", 0.10),
]
DEMOGRAPHICS_BY_URBANICITY = {
    # median income, residents per square mile, share of workers commuting in
    "urban_core": (72000, 9000, 0.45),
    "suburban": (95000, 3500, 0.30),
    "exurban": (110000, 800, 0.20),
    "rural": (62000, 120, 0.12),
    "highway_corridor": (68000, 600, 0.25),
}
COLUMNS = [
    "location_id", "is_synthetic", "effective_from", "format_type", "has_drive_thru",
    "fuel_positions", "interior_sqft", "seating_seats", "parking_spaces", "ev_chargers", "car_wash",
    "foodservice_type", "census_region", "climate_zone", "urbanicity",
    "trade_area_median_household_income", "trade_area_population_density", "trade_area_commuter_share",
    "traffic_count_band", "channel_mix_dine_in_share", "channel_mix_digital_share",
    "daypart_breakfast_share", "daypart_late_night_share",
]
PERFORMANCE_COLUMNS = ["location_id", "is_synthetic", "avg_weekly_sales", "avg_service_seconds", "order_accuracy_rate"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--stores", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def weighted(rng: random.Random, options: list[tuple[str, float]]) -> str:
    threshold = rng.random() * sum(weight for _, weight in options)
    cumulative = 0.0
    for value, weight in options:
        cumulative += weight
        if threshold <= cumulative:
            return value
    return options[-1][0]


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def make_store(rng: random.Random, index: int, archetype: str) -> tuple[dict[str, Any], dict[str, Any]]:
    location_id = f"SYN-LOC-{index:04d}"
    region = rng.choice(REGIONS)
    climate = weighted(rng, CLIMATE_BY_REGION[region])
    store: dict[str, Any] = {
        "location_id": location_id,
        "is_synthetic": "true",
        "effective_from": "2026-01-01",
        "census_region": region,
        "climate_zone": climate,
    }

    if archetype == "travel_center":
        store.update(
            format_type="travel_center", has_drive_thru=0, fuel_positions=rng.randint(8, 20),
            interior_sqft=round(rng.uniform(4800, 7200)), seating_seats=rng.randint(30, 80),
            parking_spaces=rng.randint(80, 160), ev_chargers=rng.randint(2, 8), car_wash=1,
            foodservice_type=weighted(rng, [("made_to_order_kitchen", 0.6), ("full_menu", 0.4)]),
            urbanicity=weighted(rng, [("highway_corridor", 0.8), ("exurban", 0.2)]),
            traffic_count_band=weighted(rng, [("very_high", 0.6), ("high", 0.4)]),
            dine_in=0.35, digital=0.12, breakfast=0.20, late_night=0.10,
        )
    elif archetype == "drive_thru_full":
        store.update(
            format_type="freestanding", has_drive_thru=1, fuel_positions=0,
            interior_sqft=round(rng.uniform(2000, 3200)), seating_seats=rng.randint(30, 70),
            parking_spaces=rng.randint(20, 40), ev_chargers=rng.randint(0, 2), car_wash=0,
            foodservice_type=weighted(rng, [("made_to_order_kitchen", 0.7), ("full_menu", 0.3)]),
            urbanicity=weighted(rng, [("urban_core", 0.35), ("suburban", 0.65)]),
            traffic_count_band=weighted(rng, [("high", 0.5), ("very_high", 0.3), ("medium", 0.2)]),
            dine_in=0.25, digital=0.20, breakfast=0.22, late_night=0.04,
        )
    elif archetype == "inline_compact":
        store.update(
            format_type=weighted(rng, [("inline", 0.8), ("end_cap", 0.2)]), has_drive_thru=0, fuel_positions=0,
            interior_sqft=round(rng.uniform(900, 1600)), seating_seats=rng.randint(0, 24),
            parking_spaces=rng.randint(0, 12), ev_chargers=0, car_wash=0,
            foodservice_type=weighted(rng, [("grab_and_go", 0.5), ("limited_menu", 0.5)]),
            urbanicity=weighted(rng, [("urban_core", 0.5), ("suburban", 0.5)]),
            traffic_count_band=weighted(rng, [("medium", 0.5), ("high", 0.5)]),
            dine_in=0.60, digital=0.15, breakfast=0.12, late_night=0.02,
        )
    elif archetype == "fuel_c_store":
        store.update(
            format_type="freestanding", has_drive_thru=0, fuel_positions=rng.randint(6, 12),
            interior_sqft=round(rng.uniform(2400, 3600)), seating_seats=rng.randint(0, 12),
            parking_spaces=rng.randint(25, 50), ev_chargers=rng.randint(0, 4), car_wash=rng.randint(0, 1),
            foodservice_type="grab_and_go",
            urbanicity=weighted(rng, [("suburban", 0.4), ("exurban", 0.3), ("rural", 0.3)]),
            traffic_count_band=weighted(rng, [("medium", 0.5), ("high", 0.5)]),
            dine_in=0.30, digital=0.10, breakfast=0.18, late_night=0.12,
        )
    else:  # kiosk
        store.update(
            format_type="kiosk", has_drive_thru=0, fuel_positions=0,
            interior_sqft=round(rng.uniform(150, 450)), seating_seats=0,
            parking_spaces=0, ev_chargers=0, car_wash=0, foodservice_type="limited_menu",
            urbanicity=weighted(rng, [("urban_core", 0.6), ("suburban", 0.4)]),
            traffic_count_band=weighted(rng, [("very_high", 0.5), ("high", 0.5)]),
            dine_in=0.10, digital=0.25, breakfast=0.10, late_night=0.01,
        )

    income, density, commuter = DEMOGRAPHICS_BY_URBANICITY[store["urbanicity"]]
    store["trade_area_median_household_income"] = round(income * rng.uniform(0.85, 1.15))
    store["trade_area_population_density"] = round(density * rng.uniform(0.85, 1.15))
    store["trade_area_commuter_share"] = round(clamp(commuter * rng.uniform(0.85, 1.15), 0.0, 1.0), 3)
    store["channel_mix_dine_in_share"] = round(clamp(store.pop("dine_in") + rng.uniform(-0.03, 0.03), 0, 1), 3)
    store["channel_mix_digital_share"] = round(clamp(store.pop("digital") + rng.uniform(-0.03, 0.03), 0, 1), 3)
    store["daypart_breakfast_share"] = round(clamp(store.pop("breakfast") + rng.uniform(-0.02, 0.02), 0, 1), 3)
    store["daypart_late_night_share"] = round(clamp(store.pop("late_night") + rng.uniform(-0.01, 0.01), 0, 1), 3)
    store["has_drive_thru"] = int(store["has_drive_thru"])
    store["car_wash"] = int(store["car_wash"])
    if rng.random() < 0.02:
        store["seating_seats"] = ""  # deliberate gaps exercise the skip-feature-for-pair path

    base_sales = {"travel_center": 180000, "drive_thru_full": 95000, "inline_compact": 45000,
                  "fuel_c_store": 120000, "kiosk": 30000}[archetype]
    performance = {
        "location_id": location_id,
        "is_synthetic": "true",
        "avg_weekly_sales": round(base_sales * rng.uniform(0.85, 1.15), 2),
        "avg_service_seconds": round(rng.uniform(170, 240) if archetype == "drive_thru_full" else rng.uniform(120, 200), 1),
        "order_accuracy_rate": round(clamp(rng.uniform(0.93, 0.985), 0.0, 1.0), 4),
    }
    return store, performance


def write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()
    if not 8 <= args.stores <= 5000:
        raise SystemExit("--stores must be between 8 and 5000")

    rng = random.Random(args.seed)
    attributes: list[dict[str, Any]] = []
    performance: list[dict[str, Any]] = []
    for index in range(1, args.stores + 1):
        archetype = weighted(rng, ARCHETYPES)
        store, metrics = make_store(rng, index, archetype)
        store["_archetype"] = archetype
        attributes.append(store)
        performance.append(metrics)

    # The planted archetype is kept out of the feature file so it can serve only as a test oracle.
    oracle = {row["location_id"]: row.pop("_archetype") for row in attributes}

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "store_attributes.csv", COLUMNS, attributes)
    write_csv(args.output_dir / "store_performance.csv", PERFORMANCE_COLUMNS, performance)
    manifest = {
        "label": SYNTHETIC_LABEL,
        "generator": "generate_synthetic_store_attributes.py",
        "generator_version": GENERATOR_VERSION,
        "seed": args.seed,
        "store_count": args.stores,
        "files": ["store_attributes.csv", "store_performance.csv"],
        "similarity_columns_note": "Columns in store_attributes.csv other than location_id, is_synthetic, and effective_from are candidate similarity inputs.",
        "performance_separation": "Performance columns are only in store_performance.csv and must not be used to form cohorts.",
    }
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (args.output_dir / "archetype_oracle.json").write_text(json.dumps(oracle, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Generated {args.stores} SYNTHETIC stores: {args.output_dir / 'store_attributes.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
