from __future__ import annotations

import csv
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
PAIR_LIFT = SKILL_DIR / "scripts" / "pair_lift.py"
GENERATOR = SKILL_DIR / "scripts" / "generate_synthetic_transactions.py"

_spec = importlib.util.spec_from_file_location("pair_lift", PAIR_LIFT)
pair_lift = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(pair_lift)


def write_lines(path: Path, baskets: list[tuple[str, list[str]]], extra: dict[str, str] | None = None) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        fields = ["basket_id", "item_id", "daypart"] + (["is_analysis_line"] if extra is not None else [])
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for basket, items in baskets:
            for item in items:
                row = {"basket_id": basket, "item_id": item, "daypart": "morning"}
                if extra is not None:
                    row["is_analysis_line"] = extra.get(item, "true")
                writer.writerow(row)


class PairLiftTest(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(PAIR_LIFT), *args], check=False, capture_output=True, text=True)

    def rows_from(self, result: subprocess.CompletedProcess[str]) -> list[dict[str, str]]:
        self.assertEqual(result.returncode, 0, result.stderr)
        return list(csv.DictReader(io.StringIO(result.stdout)))

    def test_measures_match_hand_calculation(self) -> None:
        # 40 baskets: A in 20, B in 20, A and B together in 12.
        # lift = (12 / 40) / ((20 / 40) * (20 / 40)) = 1.2; leverage = 0.3 - 0.25 = 0.05
        values = pair_lift.measures(40, 20, 20, 12)
        self.assertAlmostEqual(values["lift"], 1.2)
        self.assertAlmostEqual(values["leverage"], 0.05)
        self.assertAlmostEqual(values["support_ab"], 0.3)
        self.assertAlmostEqual(values["confidence_a_to_b"], 0.6)
        self.assertAlmostEqual(values["conviction_a_to_b"], (1 - 0.5) / (1 - 0.6))

    def test_conviction_is_infinite_when_confidence_is_one(self) -> None:
        values = pair_lift.measures(40, 20, 20, 20)
        self.assertEqual(values["conviction_a_to_b"], float("inf"))

    def test_cli_reports_expected_lift_row(self) -> None:
        # N = 70 baskets. A in 30, B in 30, A and B together in 20, C in 30 (no pair with C).
        # lift = (20 / 70) / ((30 / 70) * (30 / 70)) = 20 * 70 / 900 = 1.5556
        baskets = [(f"T{i:03d}", ["A", "B"]) for i in range(20)]
        baskets += [(f"U{i:03d}", ["A"]) for i in range(10)]
        baskets += [(f"V{i:03d}", ["B"]) for i in range(10)]
        baskets += [(f"W{i:03d}", ["C"]) for i in range(30)]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            write_lines(path, baskets)
            rows = self.rows_from(self.run_cli(str(path), "--item-col", "item_id"))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["item_a"], rows[0]["item_b"]), ("A", "B"))
        self.assertEqual(rows[0]["baskets_ab"], "20")
        self.assertEqual(rows[0]["lift"], "1.5556")
        self.assertEqual(rows[0]["lift_stable"], "no")

    def test_thresholds_below_floor_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            write_lines(path, [("T1", ["A", "B"])])
            result = self.run_cli(str(path), "--min-pair-baskets", "5")
        self.assertEqual(result.returncode, 2)
        self.assertIn("at least 20", result.stderr)

    def test_analysis_filter_drops_excluded_lines(self) -> None:
        baskets = [(f"T{i:03d}", ["A", "B"]) for i in range(25)]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            write_lines(path, baskets, extra={"B": "false"})
            result = self.run_cli(str(path))
        # Only A survives the filter, so no pair can be reported.
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(csv.DictReader(io.StringIO(result.stdout))), [])

    def test_default_basket_column_is_basket_id(self) -> None:
        baskets = [(f"T{i:03d}", ["A", "B"]) for i in range(25)]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            write_lines(path, baskets)
            rows = self.rows_from(self.run_cli(str(path)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["baskets_ab"], "25")

    def test_baskets_that_span_transactions_count_once_at_basket_level(self) -> None:
        # Each basket is a visit with two tickets: A on the first ticket, B on the second.
        # At basket level the pair co-occurs in all 25 baskets. At transaction level no ticket holds both items.
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["basket_id", "transaction_id", "item_id"])
                writer.writeheader()
                for index in range(25):
                    writer.writerow({"basket_id": f"VIS{index:03d}", "transaction_id": f"TX{index:03d}a", "item_id": "A"})
                    writer.writerow({"basket_id": f"VIS{index:03d}", "transaction_id": f"TX{index:03d}b", "item_id": "B"})
            basket_rows = self.rows_from(self.run_cli(str(path)))
            ticket_rows = self.rows_from(self.run_cli(str(path), "--basket-col", "transaction_id"))
        self.assertEqual(len(basket_rows), 1)
        self.assertEqual((basket_rows[0]["item_a"], basket_rows[0]["item_b"]), ("A", "B"))
        self.assertEqual(basket_rows[0]["baskets_ab"], "25")
        self.assertEqual(ticket_rows, [])

    def test_fuel_only_and_void_baskets_are_counted_in_the_shared_denominator(self) -> None:
        # 20 baskets with A and B. 20 fuel-only visits (valid sales, no analysis items). 5 void-only baskets.
        # N = 40 valid-sale baskets, so support = 20/40 = 0.5 and lift = 0.5 / (0.5 * 0.5) = 2.0.
        # If fuel-only visits were dropped from N, lift would be 1.0. If voids were counted, lift would be 2.25.
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                fields = ["basket_id", "item_id", "is_valid_sale", "is_analysis_line"]
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                for index in range(20):
                    writer.writerow({"basket_id": f"AB{index:03d}", "item_id": "A", "is_valid_sale": "True", "is_analysis_line": "True"})
                    writer.writerow({"basket_id": f"AB{index:03d}", "item_id": "B", "is_valid_sale": "True", "is_analysis_line": "True"})
                for index in range(20):
                    writer.writerow({"basket_id": f"FU{index:03d}", "item_id": "FUEL", "is_valid_sale": "True", "is_analysis_line": "False"})
                for index in range(5):
                    writer.writerow({"basket_id": f"VD{index:03d}", "item_id": "A", "is_valid_sale": "False", "is_analysis_line": "False"})
                    writer.writerow({"basket_id": f"VD{index:03d}", "item_id": "B", "is_valid_sale": "False", "is_analysis_line": "False"})
            rows = self.rows_from(self.run_cli(str(path)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["baskets_a"], "20")
        self.assertEqual(rows[0]["support_ab"], "0.5000")
        self.assertEqual(rows[0]["lift"], "2.0000")

    def test_pairs_below_the_floor_are_counted_not_printed(self) -> None:
        # C and E are both frequent items (20 baskets each) that co-occur in only 5 baskets, below the pair floor.
        baskets = [(f"T{i:03d}", ["A", "B"]) for i in range(25)] + [(f"X{i:03d}", ["C", "E"]) for i in range(5)]
        baskets += [(f"Z{i:03d}", ["C"]) for i in range(15)] + [(f"Q{i:03d}", ["E"]) for i in range(15)]
        baskets += [(f"Y{i:03d}", ["A"]) for i in range(20)]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            write_lines(path, baskets)
            result = self.run_cli(str(path))
        rows = self.rows_from(result)
        self.assertEqual([(row["item_a"], row["item_b"]) for row in rows], [("A", "B")])
        self.assertIn("pairs_suppressed=1", result.stderr)

    def test_simpson_flag_detects_side_of_one_reversal(self) -> None:
        self.assertTrue(pair_lift.simpson_flag(1.3, [0.8, 1.1]))
        self.assertTrue(pair_lift.simpson_flag(0.7, [1.2]))
        self.assertFalse(pair_lift.simpson_flag(1.3, [1.1, 1.5]))
        self.assertFalse(pair_lift.simpson_flag(1.3, []))

    def test_segment_cut_reports_per_segment_lift(self) -> None:
        # Morning: A and B co-occur strongly. Evening: they do not.
        morning = [(f"M{i:03d}", ["A", "B"]) for i in range(20)] + [(f"M{i:03d}x", ["A"]) for i in range(5)]
        morning += [(f"M{i:03d}y", ["B"]) for i in range(5)] + [(f"M{i:03d}z", ["C"]) for i in range(10)]
        evening = [(f"E{i:03d}", ["A"]) for i in range(20)] + [(f"E{i:03d}b", ["B"]) for i in range(20)]
        evening += [(f"E{i:03d}c", ["C"]) for i in range(10)]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "lines.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["basket_id", "item_id", "daypart"])
                writer.writeheader()
                for basket, items in morning:
                    for item in items:
                        writer.writerow({"basket_id": basket, "item_id": item, "daypart": "morning"})
                for basket, items in evening:
                    for item in items:
                        writer.writerow({"basket_id": basket, "item_id": item, "daypart": "evening"})
            result = self.run_cli(str(path), "--segment-col", "daypart", "--min-pair-baskets", "20")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = {(row["item_a"], row["item_b"]): row for row in csv.DictReader(io.StringIO(result.stdout))}
        ab = rows[("A", "B")]
        # Overall lift is below 1 (about 0.89); morning lift is above 1 (about 1.28).
        # Evening has no A and B co-occurrence, so it is below the segment threshold and is not reported.
        self.assertIn("morning=", ab["segment_lifts"])
        self.assertNotIn("evening=", ab["segment_lifts"])
        self.assertEqual(ab["simpson_flag"], "yes")

    def test_generated_c_store_sample_shows_planted_attach(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            generated = subprocess.run(
                [sys.executable, str(GENERATOR), "--output-dir", temp_dir, "--segment", "c-store", "--baskets", "3000", "--seed", "42"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(generated.returncode, 0, generated.stderr)
            rows = self.rows_from(self.run_cli(str(Path(temp_dir) / "synthetic_basket_lines.csv"), "--top", "50"))
        by_pair = {(row["item_a"], row["item_b"]): row for row in rows}
        self.assertIn(("COF-MED", "RG-DOG"), by_pair)
        self.assertGreater(float(by_pair[("COF-MED", "RG-DOG")]["lift"]), 1.2)


if __name__ == "__main__":
    unittest.main()
