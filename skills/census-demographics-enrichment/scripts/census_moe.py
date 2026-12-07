#!/usr/bin/env python3
"""Stdlib helpers for ACS margins of error, reliability flags, and sentinel values.

The formulas follow the Census ACS General Handbook, Chapter 8 (Accuracy of the
Data): sums use the square root of summed squared MOEs; proportions and ratios
use the approximations described there. Product MOEs are deliberately not
implemented here because the formula was not verified in the source text used
to build this skill. Use this module for planning and tests; the pipeline should
apply the same rules in SQL or PySpark and store the MOE alongside every estimate.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Iterable, Optional

Z_90 = 1.645

# Negative sentinel values returned by the Census Data API, per the ACS notes
# on estimate and annotation values. Keys are the raw API values.
SENTINELS: dict[int, dict[str, str]] = {
    -666666666: {"annotation": "-", "field": "estimate", "treatment": "null_estimate_and_moe"},
    -999999999: {"annotation": "N", "field": "estimate", "treatment": "null_estimate_and_moe"},
    -888888888: {"annotation": "(X)", "field": "estimate", "treatment": "null_estimate_and_moe"},
    -222222222: {"annotation": "**", "field": "moe", "treatment": "keep_estimate_null_moe_unknown"},
    -333333333: {"annotation": "***", "field": "moe", "treatment": "keep_estimate_null_moe_open_ended_median"},
    -555555555: {"annotation": "*****", "field": "moe", "treatment": "moe_zero_controlled_estimate"},
}


@dataclass(frozen=True)
class Cleaned:
    estimate: Optional[float]
    moe: Optional[float]
    flags: tuple[str, ...]


def clean_value(raw_estimate: object, raw_moe: object) -> Cleaned:
    """Map raw Census API values to numeric estimate, numeric MOE, and flags.

    Non-numeric strings such as 'Varies' are returned as None with a flag so
    callers cannot treat them as numbers.
    """
    flags: list[str] = []

    def to_number(raw: object, role: str) -> Optional[float]:
        if raw is None or raw == "":
            return None
        try:
            number = float(raw)
        except (TypeError, ValueError):
            flags.append(f"non_numeric_{role}")
            return None
        if number in SENTINELS:
            entry = SENTINELS[int(number)]
            flags.append(f"sentinel_{int(number)}_{role}")
            if entry["treatment"] == "moe_zero_controlled_estimate" and role == "moe":
                return 0.0
            return None
        return number

    estimate = to_number(raw_estimate, "estimate")
    moe = to_number(raw_moe, "moe")
    if estimate is None:
        # An unavailable estimate has no usable reliability measure.
        moe = None
    elif moe is None and not any(flag.endswith("_moe") for flag in flags):
        flags.append("moe_missing")
    return Cleaned(estimate=estimate, moe=moe, flags=tuple(flags))


def standard_error(moe: float, z: float = Z_90) -> float:
    return moe / z


def cv_percent(estimate: Optional[float], moe: Optional[float], z: float = Z_90) -> Optional[float]:
    """Coefficient of variation in percent: (SE / estimate) * 100."""
    if estimate is None or moe is None or estimate == 0:
        return None
    return abs(standard_error(moe, z) / estimate) * 100.0


def reliability_flag(
    cv: Optional[float],
    high_max: float = 12.0,
    medium_max: float = 40.0,
) -> str:
    """Label a CV. Cut-offs are parameters; the catalog marks them unverified."""
    if cv is None:
        return "unknown"
    if cv <= high_max:
        return "high"
    if cv <= medium_max:
        return "medium"
    return "low"


def moe_sum(moes: Iterable[Optional[float]]) -> Optional[float]:
    """MOE of an aggregate count: square root of the sum of squared MOEs."""
    values = list(moes)
    if not values or any(m is None for m in values):
        return None
    return math.sqrt(sum(m * m for m in values))


def moe_proportion(
    numerator: float,
    numerator_moe: float,
    denominator: float,
    denominator_moe: float,
) -> Optional[float]:
    """MOE of a proportion where the numerator is a subset of the denominator.

    Uses sqrt(MOE_num^2 - p^2 * MOE_den^2) / den, and the alternative
    sqrt(MOE_num^2 + p^2 * MOE_den^2) / den when the first radicand is negative.
    """
    if denominator == 0:
        return None
    p = numerator / denominator
    radicand = numerator_moe**2 - (p**2) * denominator_moe**2
    if radicand < 0:
        radicand = numerator_moe**2 + (p**2) * denominator_moe**2
    return math.sqrt(radicand) / denominator


def moe_ratio(
    numerator: float,
    numerator_moe: float,
    denominator: float,
    denominator_moe: float,
) -> Optional[float]:
    """MOE of a ratio where the numerator is not a subset of the denominator."""
    if denominator == 0:
        return None
    r = numerator / denominator
    return math.sqrt(numerator_moe**2 + (r**2) * denominator_moe**2) / denominator


def share_with_moe(
    numerator_parts: list[tuple[float, float]],
    denominator: tuple[float, float],
) -> tuple[Optional[float], Optional[float]]:
    """Share of a subset: sums numerator parts, then applies the proportion MOE."""
    num = sum(v for v, _ in numerator_parts)
    num_moe = moe_sum(m for _, m in numerator_parts)
    den, den_moe = denominator
    if num_moe is None or den == 0:
        return (None if den == 0 else num / den, None)
    return num / den, moe_proportion(num, num_moe, den, den_moe)


def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("sum", help="MOE of an aggregate from component MOEs")
    s.add_argument("--moe", type=float, nargs="+", required=True)

    p = sub.add_parser("proportion", help="MOE of a subset proportion")
    p.add_argument("--num", type=float, required=True)
    p.add_argument("--num-moe", type=float, required=True)
    p.add_argument("--den", type=float, required=True)
    p.add_argument("--den-moe", type=float, required=True)

    r = sub.add_parser("ratio", help="MOE of a ratio")
    r.add_argument("--num", type=float, required=True)
    r.add_argument("--num-moe", type=float, required=True)
    r.add_argument("--den", type=float, required=True)
    r.add_argument("--den-moe", type=float, required=True)

    c = sub.add_parser("clean", help="Interpret a raw estimate and MOE from the API")
    c.add_argument("--estimate", required=True)
    c.add_argument("--moe", required=True)

    args = parser.parse_args(argv)
    if args.command == "sum":
        result: object = moe_sum(args.moe)
    elif args.command == "proportion":
        result = moe_proportion(args.num, args.num_moe, args.den, args.den_moe)
    elif args.command == "ratio":
        result = moe_ratio(args.num, args.num_moe, args.den, args.den_moe)
    else:
        cleaned = clean_value(args.estimate, args.moe)
        result = {"estimate": cleaned.estimate, "moe": cleaned.moe, "flags": list(cleaned.flags)}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
