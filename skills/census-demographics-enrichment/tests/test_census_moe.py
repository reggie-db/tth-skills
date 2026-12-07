from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import census_moe as moe  # noqa: E402


class SumMarginTest(unittest.TestCase):
    def test_handbook_tri_county_example(self) -> None:
        # Census ACS General Handbook, Chapter 8, Example 1: three component MOEs.
        result = moe.moe_sum([3860, 2642, 1957])
        self.assertEqual(round(result), 5070)

    def test_missing_component_propagates_none(self) -> None:
        self.assertIsNone(moe.moe_sum([3860, None, 1957]))

    def test_empty_input_returns_none(self) -> None:
        self.assertIsNone(moe.moe_sum([]))


class ProportionAndRatioTest(unittest.TestCase):
    def test_subset_equal_to_total_has_zero_moe(self) -> None:
        self.assertAlmostEqual(moe.moe_proportion(500, 40, 500, 40), 0.0)

    def test_negative_radicand_uses_alternative_formula(self) -> None:
        # p = 0.5, so MOE_num^2 - p^2 * MOE_den^2 is negative; the alternative is used.
        result = moe.moe_proportion(10, 1, 20, 100)
        self.assertAlmostEqual(result, math.sqrt(1 + 0.25 * 10000) / 20)

    def test_positive_radicand_uses_subset_formula(self) -> None:
        result = moe.moe_proportion(50, 10, 100, 5)
        expected = math.sqrt(10**2 - 0.5**2 * 5**2) / 100
        self.assertAlmostEqual(result, expected)

    def test_ratio_formula(self) -> None:
        result = moe.moe_ratio(100, 10, 50, 5)
        self.assertAlmostEqual(result, math.sqrt(100 + 4 * 25) / 50)

    def test_zero_denominator_returns_none(self) -> None:
        self.assertIsNone(moe.moe_ratio(1, 1, 0, 1))
        self.assertIsNone(moe.moe_proportion(1, 1, 0, 1))

    def test_share_with_moe_combines_parts(self) -> None:
        share, share_moe = moe.share_with_moe([(20, 3), (30, 4)], (200, 10))
        self.assertAlmostEqual(share, 0.25)
        self.assertAlmostEqual(share_moe, moe.moe_proportion(50, 5, 200, 10))


class ReliabilityTest(unittest.TestCase):
    def test_cv_uses_standard_error_from_90_percent_moe(self) -> None:
        # SE = 1.645 / 1.645 = 1; CV = 1 / 100 * 100 = 1 percent.
        self.assertAlmostEqual(moe.cv_percent(100, 1.645), 1.0)

    def test_cv_none_for_zero_or_missing(self) -> None:
        self.assertIsNone(moe.cv_percent(0, 5))
        self.assertIsNone(moe.cv_percent(10, None))

    def test_reliability_flags_use_parameter_cut_offs(self) -> None:
        self.assertEqual(moe.reliability_flag(None), "unknown")
        self.assertEqual(moe.reliability_flag(5), "high")
        self.assertEqual(moe.reliability_flag(12), "high")
        self.assertEqual(moe.reliability_flag(20), "medium")
        self.assertEqual(moe.reliability_flag(41), "low")
        self.assertEqual(moe.reliability_flag(20, high_max=5, medium_max=15), "low")


class SentinelTest(unittest.TestCase):
    def test_sentinel_table_covers_all_documented_values(self) -> None:
        self.assertEqual(
            set(moe.SENTINELS),
            {-666666666, -999999999, -888888888, -222222222, -333333333, -555555555},
        )

    def test_plain_values_pass_through(self) -> None:
        cleaned = moe.clean_value("72500", "1200")
        self.assertEqual((cleaned.estimate, cleaned.moe, cleaned.flags), (72500.0, 1200.0, ()))

    def test_estimate_unavailable_nulls_moe(self) -> None:
        for raw in ("-666666666", "-999999999", "-888888888"):
            cleaned = moe.clean_value(raw, "-555555555")
            self.assertIsNone(cleaned.estimate, raw)
            self.assertIsNone(cleaned.moe, raw)
            self.assertTrue(any(flag.startswith("sentinel_") for flag in cleaned.flags), raw)

    def test_moe_insufficient_sample_keeps_estimate(self) -> None:
        cleaned = moe.clean_value("41000", "-222222222")
        self.assertEqual(cleaned.estimate, 41000.0)
        self.assertIsNone(cleaned.moe)
        self.assertIn("sentinel_-222222222_moe", cleaned.flags)

    def test_open_ended_median_moe_is_flagged(self) -> None:
        cleaned = moe.clean_value("55000", "-333333333")
        self.assertEqual(cleaned.estimate, 55000.0)
        self.assertIsNone(cleaned.moe)

    def test_controlled_estimate_moe_becomes_zero(self) -> None:
        cleaned = moe.clean_value("1000", "-555555555")
        self.assertEqual(cleaned.moe, 0.0)
        self.assertIn("sentinel_-555555555_moe", cleaned.flags)

    def test_non_numeric_varies_is_not_a_number(self) -> None:
        cleaned = moe.clean_value("Varies", "-333333333")
        self.assertIsNone(cleaned.estimate)
        self.assertIn("non_numeric_estimate", cleaned.flags)

    def test_missing_moe_is_flagged_when_estimate_exists(self) -> None:
        cleaned = moe.clean_value("10", None)
        self.assertEqual(cleaned.estimate, 10.0)
        self.assertIn("moe_missing", cleaned.flags)


if __name__ == "__main__":
    unittest.main()
