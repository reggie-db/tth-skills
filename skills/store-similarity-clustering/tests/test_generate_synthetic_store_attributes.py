from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
GENERATOR = SKILL_DIR / "scripts" / "generate_synthetic_store_attributes.py"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class GenerateSyntheticStoreAttributesTest(unittest.TestCase):
    def generate(self, output_dir: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(GENERATOR), "--output-dir", str(output_dir), "--stores", "60", "--seed", "42", *extra],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_output_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first = self.generate(Path(first_dir))
            second = self.generate(Path(second_dir))
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            for name in ["store_attributes.csv", "store_performance.csv", "manifest.json", "archetype_oracle.json"]:
                self.assertEqual((Path(first_dir) / name).read_bytes(), (Path(second_dir) / name).read_bytes(), name)

    def test_rows_are_labeled_synthetic_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output).returncode, 0)
            attributes = read_csv(output / "store_attributes.csv")
            performance = read_csv(output / "store_performance.csv")
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))

        self.assertEqual(len(attributes), 60)
        self.assertEqual(len(performance), 60)
        self.assertTrue(all(row["is_synthetic"] == "true" for row in attributes))
        self.assertTrue(all(row["is_synthetic"] == "true" for row in performance))
        self.assertIn("SYNTHETIC", manifest["label"])
        self.assertEqual(manifest["store_count"], 60)

    def test_performance_is_kept_out_of_the_feature_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output).returncode, 0)
            header = read_csv(output / "store_attributes.csv")[0].keys()

        for column in ["avg_weekly_sales", "avg_service_seconds", "order_accuracy_rate", "_archetype"]:
            self.assertNotIn(column, header)

    def test_values_stay_in_documented_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output).returncode, 0)
            attributes = read_csv(output / "store_attributes.csv")

        formats = {row["format_type"] for row in attributes}
        self.assertTrue(formats <= {"freestanding", "inline", "end_cap", "travel_center", "kiosk", "drive_thru_only"})
        for row in attributes:
            self.assertIn(row["has_drive_thru"], {"0", "1"})
            self.assertIn(row["urbanicity"], {"urban_core", "suburban", "exurban", "rural", "highway_corridor"})
            self.assertGreaterEqual(float(row["channel_mix_dine_in_share"]), 0.0)
            self.assertLessEqual(float(row["channel_mix_dine_in_share"]), 1.0)
        # Fuel and travel-center signals should co-occur only in the planted fuel-bearing archetypes.
        for row in attributes:
            if row["format_type"] == "travel_center":
                self.assertGreaterEqual(int(row["fuel_positions"]), 8)

    def test_store_count_is_bounded(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = subprocess.run(
                [sys.executable, str(GENERATOR), "--output-dir", temp_dir, "--stores", "3"],
                check=False, capture_output=True, text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("between 8 and 5000", result.stderr)


if __name__ == "__main__":
    unittest.main()
