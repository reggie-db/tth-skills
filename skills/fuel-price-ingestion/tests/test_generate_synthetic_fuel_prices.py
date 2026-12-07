from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
GENERATOR = SKILL_DIR / "scripts" / "generate_synthetic_fuel_prices.py"
OBSERVATIONS = "synthetic_fuel_price_observations.jsonl"
BENCHMARKS = "synthetic_padd_benchmark.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class GenerateSyntheticFuelPricesTest(unittest.TestCase):
    def generate(self, output_dir: Path, seed: int = 11, rows: int = 600) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(GENERATOR),
                "--output-dir",
                str(output_dir),
                "--rows",
                str(rows),
                "--seed",
                str(seed),
            ],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_rows_is_the_exact_observation_count(self) -> None:
        for rows in (37, 600, 2000):
            with self.subTest(rows=rows), tempfile.TemporaryDirectory() as temp_dir:
                output = Path(temp_dir)
                result = self.generate(output, rows=rows)
                self.assertEqual(result.returncode, 0, result.stderr)
                summary = json.loads(result.stdout)
                observations = read_jsonl(output / OBSERVATIONS)
                self.assertEqual(len(observations), rows)
                self.assertEqual(summary["observations"], rows)
                self.assertEqual(summary["requested_rows"], rows)
                self.assertEqual(summary["corrections"], sum(1 for r in observations if r["correction_of"]))
                self.assertGreater(summary["benchmarks"], 0)

    def test_every_correction_points_at_an_observation_in_the_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output, rows=2000).returncode, 0)
            observations = read_jsonl(output / OBSERVATIONS)

        ids = {row["observation_id"] for row in observations}
        corrections = [row for row in observations if row["correction_of"]]
        self.assertTrue(corrections)
        for row in corrections:
            self.assertIn(row["correction_of"], ids, row["observation_id"])

    def test_output_is_deterministic_for_a_seed(self) -> None:
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first, second = Path(first_dir), Path(second_dir)
            self.assertEqual(self.generate(first).returncode, 0)
            self.assertEqual(self.generate(second).returncode, 0)
            self.assertEqual((first / OBSERVATIONS).read_bytes(), (second / OBSERVATIONS).read_bytes())
            self.assertEqual((first / BENCHMARKS).read_bytes(), (second / BENCHMARKS).read_bytes())

    def test_different_seed_changes_output(self) -> None:
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first, second = Path(first_dir), Path(second_dir)
            self.assertEqual(self.generate(first, seed=11).returncode, 0)
            self.assertEqual(self.generate(second, seed=12).returncode, 0)
            self.assertNotEqual((first / OBSERVATIONS).read_bytes(), (second / OBSERVATIONS).read_bytes())

    def test_every_row_is_labeled_synthetic(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output).returncode, 0)
            observations = read_jsonl(output / OBSERVATIONS)
            benchmarks = read_jsonl(output / BENCHMARKS)

        self.assertTrue(observations)
        self.assertTrue(benchmarks)
        self.assertTrue(all(row["is_synthetic"] is True for row in observations))
        self.assertTrue(all(row["is_synthetic"] is True for row in benchmarks))
        self.assertTrue(all(row["site_id"].startswith("SYN-") for row in observations))

    def test_contains_duplicates_corrections_and_unit_variants(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output).returncode, 0)
            observations = read_jsonl(output / OBSERVATIONS)

        keys = [row["logical_key"] for row in observations]
        self.assertGreater(len(keys), len(set(keys)), "expected syndicated duplicate logical keys")
        self.assertTrue(any(row["correction_of"] for row in observations))
        self.assertIn("usd_per_liter", {row["source_unit"] for row in observations})
        self.assertIn("usd_per_gallon", {row["source_unit"] for row in observations})

    def test_received_time_is_never_before_observed_time(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            self.assertEqual(self.generate(output).returncode, 0)
            observations = read_jsonl(output / OBSERVATIONS)

        for row in observations:
            self.assertGreaterEqual(row["received_at_utc"], row["observed_at_utc"], row["observation_id"])


if __name__ == "__main__":
    unittest.main()
