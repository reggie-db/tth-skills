#!/usr/bin/env python3
"""Generate deterministic, clearly labeled synthetic fuel price observations.

The output is not market data. It is not derived from any agency or vendor
series. Every row carries is_synthetic=true. Use the output for smoke tests,
pipeline fixtures, and evals only.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


BASE_WEEK = date(2026, 9, 7)  # A Monday. Fixed so output does not depend on today's date.
PADDS = {
    "1A": ["ME", "NH", "VT"],
    "1B": ["NY", "NJ", "PA"],
    "1C": ["FL", "GA", "NC"],
    "2": ["IL", "OH", "MN"],
    "3": ["TX", "LA", "AL"],
    "4": ["CO", "UT", "MT"],
    "5": ["CA", "WA", "AZ"],
}
GRADE_BASE = {"regular": 3.10, "midgrade": 3.40, "premium": 3.70, "diesel": 3.85}
PADD_OFFSET = {"1A": 0.12, "1B": 0.10, "1C": 0.02, "2": -0.08, "3": -0.12, "4": 0.05, "5": 0.45}
SOURCES = {
    "synthetic_survey_feed": {"source_type": "licensed_retail_survey_feed", "unit": "usd_per_gallon"},
    "synthetic_rack_feed": {"source_type": "licensed_rack_feed", "unit": "usd_per_liter"},
    "synthetic_survey_mirror": {"source_type": "licensed_retail_survey_feed", "unit": "usd_per_gallon"},
    "synthetic_pos_export": {"source_type": "retailer_pos_export", "unit": "usd_per_gallon"},
}
PRICE_TYPE_BY_SOURCE = {
    "synthetic_survey_feed": "retail_survey_average",
    "synthetic_survey_mirror": "retail_survey_average",
    "synthetic_rack_feed": "rack",
    "synthetic_pos_export": "street_posted",
}
# Source grade codes are deliberately inconsistent to exercise crosswalks.
GRADE_CODES = {
    "synthetic_survey_feed": {"regular": "REG", "midgrade": "MID", "premium": "PRM", "diesel": "DSL"},
    "synthetic_survey_mirror": {"regular": "R", "midgrade": "M", "premium": "P", "diesel": "D"},
    "synthetic_rack_feed": {"regular": "Unleaded", "midgrade": "Mid", "premium": "Super", "diesel": "ULSD"},
    "synthetic_pos_export": {"regular": "87", "midgrade": "89", "premium": "93", "diesel": "Diesel #2"},
}
LITERS_PER_GALLON = 3.785411784
SITES_PER_PADD = 3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory for generated JSONL files")
    parser.add_argument(
        "--rows",
        type=int,
        default=2000,
        help=(
            "Exact number of observation rows to write, including syndicated copies and corrections. "
            "Benchmark rows are one per PADD per generated week and are not counted in --rows."
        ),
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible output")
    return parser.parse_args()


def logical_key(site_id: str, grade: str, price_type: str, observed_at: str) -> str:
    return f"{site_id}|{grade}|{price_type}|{observed_at}"


def build_sites() -> list[dict[str, Any]]:
    sites: list[dict[str, Any]] = []
    number = 0
    for padd, states in PADDS.items():
        for index in range(SITES_PER_PADD):
            number += 1
            sites.append(
                {
                    "site_id": f"SYN-S{number:04d}",
                    "padd": padd,
                    "state": states[index % len(states)],
                }
            )
    return sites


def build_rows(rows: int, seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return exactly `rows` observations and one benchmark per PADD per generated week.

    Weeks are generated until at least `rows` observations exist (copies and
    corrections add rows on top of the base grid), then the sorted list is cut to
    `rows`. The sort key puts a correction after its target, so a cut never
    leaves a correction whose target is missing.
    """
    rng = random.Random(seed)
    sites = build_sites()
    observations: list[dict[str, Any]] = []
    counter = 0
    weeks = 0

    while len(observations) < rows:
        week = weeks
        weeks += 1
        observed_day = BASE_WEEK + timedelta(days=7 * week)
        for site in sites:
            for grade, base in GRADE_BASE.items():
                source = rng.choice(list(SOURCES))
                counter += 1
                observed_at = datetime.combine(observed_day, datetime.min.time(), tzinfo=timezone.utc)
                observed_at = observed_at + timedelta(hours=rng.randint(6, 20))
                lag_hours = rng.choice([1, 3, 6, 12, 30, 36, 96, 120]) if rng.random() < 0.3 else rng.randint(0, 5)
                received_at = observed_at + timedelta(hours=lag_hours)
                dollars = base + PADD_OFFSET[site["padd"]] + rng.uniform(-0.08, 0.08) + 0.01 * week
                observed_iso = observed_at.isoformat().replace("+00:00", "Z")
                record = {
                    "observation_id": f"syn-{counter:07d}",
                    "source_slug": source,
                    "source_type": SOURCES[source]["source_type"],
                    "source_record_id": f"{source}-{counter:07d}",
                    "site_id": site["site_id"],
                    "padd": site["padd"],
                    "state": site["state"],
                    "grade_source_code": GRADE_CODES[source][grade],
                    "price_type": PRICE_TYPE_BY_SOURCE[source],
                    "source_unit": SOURCES[source]["unit"],
                    "source_price": 0.0,
                    "observed_at_utc": observed_iso,
                    "received_at_utc": (received_at.isoformat().replace("+00:00", "Z")),
                    "logical_key": "",
                    "correction_of": None,
                    "is_synthetic": True,
                }
                if source == "synthetic_rack_feed":
                    # Rack prices are wholesale and quoted per liter in this fixture.
                    dollars = dollars - 1.10
                    record["source_price"] = round(dollars / LITERS_PER_GALLON, 4)
                else:
                    record["source_price"] = round(dollars, 4)
                record["logical_key"] = logical_key(
                    site["site_id"], grade, record["price_type"], observed_iso
                )
                observations.append(record)

                # Syndicated re-delivery of the same logical observation from a second feed.
                if source == "synthetic_survey_feed" and rng.random() < 0.05:
                    counter += 1
                    duplicate = dict(record)
                    duplicate["observation_id"] = f"syn-{counter:07d}"
                    duplicate["source_slug"] = "synthetic_survey_mirror"
                    duplicate["source_type"] = SOURCES["synthetic_survey_mirror"]["source_type"]
                    duplicate["source_record_id"] = f"synthetic_survey_mirror-{counter:07d}"
                    duplicate["grade_source_code"] = GRADE_CODES["synthetic_survey_mirror"][grade]
                    duplicate["source_unit"] = SOURCES["synthetic_survey_mirror"]["unit"]
                    duplicate["received_at_utc"] = (
                        received_at + timedelta(minutes=rng.randint(5, 90))
                    ).isoformat().replace("+00:00", "Z")
                    observations.append(duplicate)

                # Late correction that supersedes the original observation.
                if rng.random() < 0.03:
                    counter += 1
                    correction = dict(record)
                    correction["observation_id"] = f"syn-{counter:07d}"
                    correction["source_record_id"] = f"{source}-{counter:07d}-rev"
                    correction["source_price"] = round(record["source_price"] + 0.02, 4)
                    correction["received_at_utc"] = (
                        received_at + timedelta(days=rng.randint(1, 3))
                    ).isoformat().replace("+00:00", "Z")
                    correction["correction_of"] = record["observation_id"]
                    observations.append(correction)

    observations.sort(key=lambda row: (row["observed_at_utc"], row["observation_id"]))
    observations = observations[:rows]

    benchmarks: list[dict[str, Any]] = []
    for week in range(weeks):
        week_start = BASE_WEEK + timedelta(days=7 * week)
        for padd, offset in PADD_OFFSET.items():
            benchmarks.append(
                {
                    "benchmark_id": f"syn-bench-{padd}-{week_start.isoformat()}",
                    "benchmark_name": "synthetic_padd_regular_average",
                    "padd": padd,
                    "period_start": week_start.isoformat(),
                    "price_usd_per_gallon": round(GRADE_BASE["regular"] + offset + 0.01 * week, 4),
                    "is_synthetic": True,
                }
            )
    return observations, benchmarks


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")


def main() -> int:
    args = parse_args()
    if args.rows < 1:
        raise SystemExit("--rows must be positive")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    observations, benchmarks = build_rows(args.rows, args.seed)
    observations.sort(key=lambda row: (row["observed_at_utc"], row["observation_id"]))
    write_jsonl(args.output_dir / "synthetic_fuel_price_observations.jsonl", observations)
    write_jsonl(args.output_dir / "synthetic_padd_benchmark.jsonl", benchmarks)
    originals = [row for row in observations if not row["correction_of"]]
    per_key = Counter(row["logical_key"] for row in originals)
    summary = {
        "observations": len(observations),
        "requested_rows": args.rows,
        "corrections": sum(1 for row in observations if row["correction_of"]),
        "syndicated_copies": sum(count - 1 for count in per_key.values()),
        "benchmarks": len(benchmarks),
        "seed": args.seed,
        "label": "SYNTHETIC. Not market, agency, or vendor data.",
    }
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
