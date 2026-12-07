#!/usr/bin/env python3
"""Generate small, deterministic, synthetic Voice of Guest and store-day operations samples.

Every text template is a generic invented example. None names a person, brand, store, or
real guest. Every row carries is_synthetic = true.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any


SOURCES = ["review_platform", "guest_survey", "care_ticket", "social_post"]
CHANNELS = ["in_store", "drive_thru", "pickup", "delivery", "fuel_and_store"]
POSITIVE_TEMPLATES = [
    "The order was ready quickly and everything was correct.",
    "The team was helpful and the pickup area was clean.",
    "Good value and the food was fresh today.",
    "The visit was smooth and the staff communicated clearly.",
    "The pump was easy to use and the card reader worked the first time.",
]

# Keys match assets/taxonomy.template.json exactly (topic_id -> subtopic -> templates).
TOPIC_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "food_quality": {
        "taste": [
            "The flavor was off compared with the last visit.",
            "The sauce tasted bland and the seasoning was uneven.",
        ],
        "freshness": [
            "The item tasted stale and the bread was dry.",
            "The salad looked wilted when it was handed over.",
        ],
        "preparation": [
            "The item was prepared unevenly, with some pieces overdone.",
            "The sandwich was assembled loosely and fell apart when I opened it.",
        ],
        "portion": [
            "The portion seemed smaller than usual for the price.",
            "The cup was only partly filled.",
        ],
        "temperature": [
            "The food was not at the expected temperature when it arrived.",
            "The drink was lukewarm and the fries were cold.",
        ],
    },
    "order_accuracy": {
        "missing_item": [
            "One item was missing from the bag when I got home.",
            "The drink I paid for was not in the order.",
        ],
        "wrong_item": [
            "The bag contained the wrong item and the requested change was missed.",
            "I received a different sandwich than the one I ordered.",
        ],
        "modifier_error": [
            "One item was missing and a modifier was incorrect.",
            "I asked for no onions and they were on the sandwich anyway.",
        ],
        "duplicate_item": [
            "The same side was added to the bag twice.",
            "Two identical drinks were packed, and only one was on my receipt.",
        ],
    },
    "speed_of_service": {
        "queue": [
            "The line moved slowly and the order took much longer than expected.",
            "Only one register was open and the queue reached the door.",
        ],
        "preparation_delay": [
            "The order took much longer to prepare than the time I was given.",
            "Everything was ready later than the estimate in the app.",
        ],
        "handoff_delay": [
            "Pickup was delayed and there was no update about the wait.",
            "The order sat on the counter for a long time before anyone called it out.",
        ],
    },
    "cleanliness": {
        "dining_area": [
            "The dining area and tables needed cleaning.",
            "Crumbs and spills were still on the seats when I sat down.",
        ],
        "restroom": [
            "The restroom condition should be reviewed.",
            "The restroom floor was wet and the trash was overflowing.",
            "Toilet paper and soap were out in the restroom.",
            "The restroom sink was dirty when I walked in.",
            "The restroom smelled strongly and did not look recently cleaned.",
        ],
        "counter": [
            "The counter was sticky and the condiment station was messy.",
            "The counter needed wiping during the visit.",
        ],
        "pickup_area": [
            "The pickup area was dirty and littered with wrappers.",
            "The pickup shelf was dusty and crowded with old cups.",
        ],
        "forecourt": [
            "The fuel island and pump handles were grimy.",
            "Trash and debris were left around the forecourt bins.",
            "The air and water area was dirty and wet underfoot.",
        ],
    },
    "staff_interaction": {
        "courtesy": [
            "The staff seemed impatient when I asked a question.",
            "The cashier did not greet me when I approached the counter.",
        ],
        "communication": [
            "The interaction felt rushed and the issue was not explained.",
            "No one explained the next step or the reason for the delay.",
        ],
        "helpfulness": [
            "Nobody offered help finding the item I needed.",
            "The team member pointed at the menu and did not answer my question.",
        ],
        "professionalism": [
            "The team member was on a personal phone call while serving the line.",
            "The concern was dismissed and no one followed up.",
        ],
    },
    "digital_ordering": {
        "app": [
            "The app showed the order as ready before it reached the pickup area.",
            "The app crashed after I placed the order.",
        ],
        "website": [
            "The website checkout page would not load my saved address.",
            "The online order form reset after every change I made.",
        ],
        "kiosk": [
            "The kiosk payment step failed and the order had to be entered again.",
            "The kiosk screen froze halfway through the order.",
        ],
        "loyalty": [
            "My loyalty points did not post after the purchase.",
            "The loyalty offer in the app would not apply at the register.",
        ],
        "payment": [
            "The card reader at the counter declined a card that worked elsewhere.",
            "The card reader at pump four declined my card twice before it accepted it.",
            "The contactless payment at the pump timed out before I could finish.",
        ],
    },
    "value_and_price": {
        "price": [
            "The item price on the menu board did not match the app.",
            "The price on the forecourt sign was lower than the amount I was charged at the pump.",
            "The price sign showed one fuel price and the pump displayed another.",
        ],
        "value": [
            "The portion was small for what I paid and the value was disappointing.",
            "The meal did not seem worth the price this time.",
        ],
        "promotion": [
            "The promotion did not apply and the value was disappointing.",
            "The coupon was rejected at pickup even though it was valid.",
        ],
        "fee": [
            "An unexpected service fee was added to the total.",
            "A small fee appeared on the receipt without an explanation.",
        ],
        "charge": [
            "The final charge was higher than the displayed price.",
            "The receipt showed a charge I did not expect.",
        ],
    },
    "product_availability": {
        "out_of_stock": [
            "The product I came for was out of stock again.",
            "The premium fuel grade was out of service at the pump when I arrived.",
        ],
        "substitution": [
            "I was given a substitute item without being asked.",
            "The drink was swapped for another flavor and no one told me.",
        ],
        "menu_availability": [
            "Several listed items were unavailable and no substitute was offered.",
            "The breakfast item was not offered after the posted time.",
        ],
    },
    "facilities": {
        "parking": [
            "The parking area was hard to get into and the spaces were full.",
            "Parking was limited near the entrance.",
        ],
        "lighting": [
            "The parking area lighting was poor during the visit.",
            "The forecourt lights were out and the pump area felt unsafe after dark.",
        ],
        "equipment": [
            "The pump stopped mid-fill and the display froze.",
            "The pump would not start and I had to move to another island.",
            "The air machine was out of order.",
            "The water fill station was not working.",
        ],
        "seating": [
            "Several seats were unavailable because equipment was being stored nearby.",
            "The booths were blocked by stored boxes.",
        ],
        "access": [
            "The restroom door was locked and I had to find someone with the key.",
            "The entrance ramp was blocked by a delivery pallet.",
        ],
    },
    "food_safety": {
        "illness": [
            "I am reporting feeling unwell after eating here and need a manager to review it.",
            "I got sick after the meal and I want someone to look into it.",
        ],
        "allergen": [
            "I am reporting a possible allergen exposure and need a manager to review it.",
            "The item had an ingredient I asked to avoid, and I am worried about a reaction.",
        ],
        "contamination": [
            "I found what looked like mold on the food and need someone to review it.",
            "There was a stray hair in the food that may have come from the prep area.",
        ],
        "foreign_object": [
            "There was a foreign object in the food and it needs review.",
            "I bit into something hard in the sandwich that did not belong there.",
        ],
        "unsafe_handling": [
            "There may have been unsafe handling and this requires prompt follow-up.",
            "The food looked like it had been left out too long before it was served.",
        ],
    },
}

# Relative weights for a normal (non-incident) store-day. Positive feedback is the remainder.
NORMAL_TOPIC_WEIGHTS: list[tuple[str, float]] = [
    ("positive", 0.55),
    ("speed_of_service", 0.10),
    ("order_accuracy", 0.08),
    ("food_quality", 0.07),
    ("cleanliness", 0.08),
    ("product_availability", 0.05),
    ("digital_ordering", 0.05),
    ("value_and_price", 0.04),
    ("staff_interaction", 0.03),
    ("facilities", 0.06),
    ("food_safety", 0.02),
]
INCIDENT_TOPIC_WEIGHTS: list[tuple[str, float]] = [
    ("speed_of_service", 0.42),
    ("order_accuracy", 0.25),
    ("food_quality", 0.12),
    ("product_availability", 0.1),
    ("staff_interaction", 0.06),
    ("food_safety", 0.01),
    ("positive", 0.04),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--rows", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--locations", type=int, default=12)
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 1, 1))
    return parser.parse_args()


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def build_operations(args: argparse.Namespace, rng: random.Random) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    incident_location = "LOC-003"
    incident_start = args.start_date + timedelta(days=max(5, args.days // 2 - 3))
    incident_end = incident_start + timedelta(days=6)

    for location_index in range(1, args.locations + 1):
        location_id = f"LOC-{location_index:03d}"
        baseline_service = rng.uniform(150, 235)
        baseline_accuracy = rng.uniform(0.94, 0.985)
        baseline_sales = rng.uniform(9000, 21000)
        for day_offset in range(args.days):
            business_date = args.start_date + timedelta(days=day_offset)
            incident = location_id == incident_location and incident_start <= business_date <= incident_end
            weekend = business_date.weekday() >= 5
            transactions = int(rng.gauss(720 if weekend else 610, 55))
            service_seconds = baseline_service * rng.uniform(0.92, 1.08)
            accuracy = baseline_accuracy + rng.uniform(-0.008, 0.008)
            out_of_stock_rate = rng.uniform(0.008, 0.03)
            sales_amount = baseline_sales * (1.12 if weekend else 1.0) * rng.uniform(0.94, 1.06)
            if incident:
                service_seconds *= rng.uniform(1.65, 2.05)
                accuracy -= rng.uniform(0.055, 0.09)
                out_of_stock_rate += rng.uniform(0.04, 0.08)
                sales_amount *= rng.uniform(0.82, 0.9)
            rows.append(
                {
                    "location_id": location_id,
                    "business_date": business_date.isoformat(),
                    "transactions": max(100, transactions),
                    "sales_amount": round(max(1000, sales_amount), 2),
                    "avg_service_seconds": round(service_seconds, 1),
                    "order_accuracy_rate": round(clamp(accuracy, 0.0, 1.0), 4),
                    "out_of_stock_rate": round(clamp(out_of_stock_rate, 0.0, 1.0), 4),
                    "incident_flag": incident,
                    "incident_type": "kitchen_capacity" if incident else None,
                    "is_synthetic": True,
                }
            )
    return rows


def weighted_choice(rng: random.Random, values: list[tuple[str, float]]) -> str:
    threshold = rng.random() * sum(weight for _, weight in values)
    cumulative = 0.0
    for value, weight in values:
        cumulative += weight
        if threshold <= cumulative:
            return value
    return values[-1][0]


def choose_topic(rng: random.Random, operation: dict[str, Any]) -> str:
    weights = INCIDENT_TOPIC_WEIGHTS if operation["incident_flag"] else NORMAL_TOPIC_WEIGHTS
    return weighted_choice(rng, weights)


def pick_negative(rng: random.Random, topic: str) -> tuple[str, str]:
    """Return (subtopic_id, text) for an issue in the given taxonomy topic."""
    subtopics = TOPIC_TEMPLATES[topic]
    subtopic = rng.choice(list(subtopics))
    return subtopic, rng.choice(subtopics[subtopic])


def build_feedback(args: argparse.Namespace, operations: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    operation_weights = [1.8 if row["incident_flag"] else 1.0 for row in operations]
    for index in range(args.rows):
        operation = rng.choices(operations, weights=operation_weights, k=1)[0]
        topic = choose_topic(rng, operation)
        if topic == "positive":
            topics = ["staff_interaction"] if rng.random() < 0.45 else ["food_quality"]
            subtopics: list[str] = []
            sentiment = "positive"
            severity = "low"
            text = rng.choice(POSITIVE_TEMPLATES)
            rating = rng.choice([4, 5, 5, 5])
        else:
            subtopic, text = pick_negative(rng, topic)
            topics = [topic]
            subtopics = [subtopic]
            if operation["incident_flag"] and topic in {"speed_of_service", "order_accuracy"} and rng.random() < 0.3:
                extra_subtopic, extra_text = pick_negative(rng, "food_quality")
                topics.append("food_quality")
                subtopics.append(extra_subtopic)
                text = f"{text} {extra_text}"
            sentiment = "negative" if rng.random() < 0.88 else "mixed"
            severity = "critical" if topic == "food_safety" else ("high" if operation["incident_flag"] and rng.random() < 0.28 else "medium")
            rating = 1 if severity in {"high", "critical"} else rng.choice([1, 2, 2, 3])

        business_date = date.fromisoformat(operation["business_date"])
        occurred_at = datetime.combine(
            business_date,
            time(hour=rng.randint(6, 22), minute=rng.randint(0, 59), second=rng.randint(0, 59)),
            tzinfo=timezone.utc,
        )
        received_at = occurred_at + timedelta(minutes=rng.randint(2, 1440))
        source = rng.choices(SOURCES, weights=[0.38, 0.34, 0.18, 0.1], k=1)[0]
        rows.append(
            {
                "feedback_id": f"SYN-FB-{index + 1:07d}",
                "source_slug": source,
                "source_record_id": f"{source}-{index + 1:07d}",
                "source_type": source,
                "channel": rng.choice(CHANNELS),
                "canonical_location_id": operation["location_id"],
                "occurred_at": occurred_at.isoformat(),
                "received_at": received_at.isoformat(),
                "business_date": operation["business_date"],
                "rating_value": rating,
                "rating_scale_min": 1,
                "rating_scale_max": 5,
                "language": "en",
                "feedback_text": text,
                "sentiment_expected": sentiment,
                "topic_ids_expected": topics,
                "subtopic_ids_expected": subtopics,
                "severity_expected": severity,
                "service_recovery_expected": severity in {"high", "critical"},
                "incident_id": "SYN-INCIDENT-KITCHEN-CAPACITY" if operation["incident_flag"] else None,
                "is_synthetic": True,
            }
        )
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")


def main() -> int:
    args = parse_args()
    if not 1 <= args.rows <= 10000:
        raise SystemExit("--rows must be between 1 and 10000; use databricks-synthetic-data-gen for larger data")
    if not 4 <= args.locations <= 100:
        raise SystemExit("--locations must be between 4 and 100")
    if not 14 <= args.days <= 366:
        raise SystemExit("--days must be between 14 and 366")

    rng = random.Random(args.seed)
    operations = build_operations(args, rng)
    feedback = build_feedback(args, operations, rng)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    feedback_path = args.output_dir / "guest_feedback.jsonl"
    operations_path = args.output_dir / "store_day_operations.jsonl"
    write_jsonl(feedback_path, feedback)
    write_jsonl(operations_path, operations)
    print(f"Generated {len(feedback)} feedback rows: {feedback_path}")
    print(f"Generated {len(operations)} operations rows: {operations_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
