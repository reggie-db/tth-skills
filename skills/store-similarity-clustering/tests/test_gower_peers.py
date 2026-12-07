from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_DIR / "scripts"
PEERS = SCRIPTS / "gower_peers.py"
GENERATOR = SCRIPTS / "generate_synthetic_store_attributes.py"
TEMPLATE = SKILL_DIR / "assets" / "feature-contract.template.json"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


peers = load_module("gower_peers", PEERS)

# Hand-computed fixture. Fuel range is 8 (values 0, 4, 8).
# Weights: format 2.0, fuel 1.0, urbanicity 1.0.
#   A-B: (2*1 + 1*0.5 + 1*0) / 4 = 0.625
#   A-C: (2*0 + 1*0.5 + 1*1) / 4 = 0.375
#   B-C: (2*0 + 1*0   + 1*0) / 4 = 0.0
MINI_CONTRACT = {
    "contract_version": "test",
    "status": "draft",
    "features": [
        {
            "feature_id": "format_type", "family": "format_building", "type": "categorical",
            "allowed_values": ["freestanding", "inline"], "missing_policy": "require_value",
            "weight": 2.0, "role": "similarity",
        },
        {
            "feature_id": "fuel_positions", "family": "site_attributes", "type": "numeric",
            "transform": "none", "missing_policy": "skip_feature_for_pair", "weight": 1.0, "role": "similarity",
        },
        {
            "feature_id": "urbanicity", "family": "region_urbanicity", "type": "categorical",
            "allowed_values": ["urban_core", "suburban"], "missing_policy": "require_value",
            "weight": 1.0, "role": "similarity",
        },
        {
            "feature_id": "avg_weekly_sales", "family": "performance_evaluation", "type": "numeric",
            "transform": "none", "missing_policy": "skip_feature_for_pair", "role": "evaluation_only",
        },
    ],
}


def write_csv(path: Path, rows: list[dict[str, str]], columns: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


class GowerMathTest(unittest.TestCase):
    def run_mini(self, rows: list[dict[str, str]], k: int = 2) -> list[dict]:
        specs = peers.load_specs(MINI_CONTRACT)
        values, raw = peers.load_rows_from_records(rows, "location_id", specs)
        return peers.find_peers(specs, values, raw, k)

    def test_hand_computed_similarity_and_order(self) -> None:
        rows = [
            {"location_id": "A", "format_type": "freestanding", "fuel_positions": "4", "urbanicity": "urban_core"},
            {"location_id": "B", "format_type": "freestanding", "fuel_positions": "8", "urbanicity": "suburban"},
            {"location_id": "C", "format_type": "inline", "fuel_positions": "0", "urbanicity": "urban_core"},
        ]
        output = self.run_mini(rows)
        a_peers = [row for row in output if row["store_id"] == "A"]
        self.assertEqual([row["peer_id"] for row in a_peers], ["B", "C"])
        self.assertAlmostEqual(float(a_peers[0]["similarity"]), 0.625, places=4)
        self.assertAlmostEqual(float(a_peers[1]["similarity"]), 0.375, places=4)
        self.assertAlmostEqual(float(a_peers[0]["weight_coverage"]), 1.0, places=3)
        self.assertIn("format_type", a_peers[0]["shared_features"])

    def test_missing_numeric_is_skipped_for_the_pair(self) -> None:
        rows = [
            {"location_id": "A", "format_type": "freestanding", "fuel_positions": "4", "urbanicity": "urban_core"},
            {"location_id": "B", "format_type": "freestanding", "fuel_positions": "", "urbanicity": "suburban"},
            {"location_id": "C", "format_type": "inline", "fuel_positions": "0", "urbanicity": "urban_core"},
        ]
        output = self.run_mini(rows)
        a_to_b = next(row for row in output if row["store_id"] == "A" and row["peer_id"] == "B")
        # Format matches (weight 2) and urbanicity differs (weight 1); fuel is skipped, so 2 / 3.
        self.assertAlmostEqual(float(a_to_b["similarity"]), 2 / 3, places=4)
        self.assertAlmostEqual(float(a_to_b["weight_coverage"]), 0.75, places=3)

    def test_required_value_blank_is_an_error(self) -> None:
        rows = [
            {"location_id": "A", "format_type": "", "fuel_positions": "4", "urbanicity": "urban_core"},
            {"location_id": "B", "format_type": "inline", "fuel_positions": "0", "urbanicity": "urban_core"},
        ]
        specs = peers.load_specs(MINI_CONTRACT)
        with self.assertRaisesRegex(ValueError, "format_type is required"):
            peers.load_rows_from_records(rows, "location_id", specs)

    def test_unknown_categorical_value_is_an_error(self) -> None:
        rows = [
            {"location_id": "A", "format_type": "castle", "fuel_positions": "4", "urbanicity": "urban_core"},
        ]
        specs = peers.load_specs(MINI_CONTRACT)
        with self.assertRaisesRegex(ValueError, "not an allowed value"):
            peers.load_rows_from_records(rows, "location_id", specs)

    def test_performance_features_are_not_compared(self) -> None:
        specs = peers.load_specs(MINI_CONTRACT)
        self.assertNotIn("avg_weekly_sales", [spec.feature_id for spec in specs])


class GowerCliTest(unittest.TestCase):
    def test_cli_refuses_draft_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "stores.csv"
            csv_path.write_text("location_id\nA\nB\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(PEERS), "--input", str(csv_path), "--contract", str(TEMPLATE)],
                check=False, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("--allow-draft", result.stderr)

    def test_end_to_end_on_synthetic_extract(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            out_dir = Path(temp_dir) / "synthetic"
            gen = subprocess.run(
                [sys.executable, str(GENERATOR), "--output-dir", str(out_dir), "--stores", "60", "--seed", "42"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(gen.returncode, 0, gen.stderr)
            result = subprocess.run(
                [
                    sys.executable, str(PEERS),
                    "--input", str(out_dir / "store_attributes.csv"),
                    "--contract", str(TEMPLATE),
                    "--allow-draft", "--k", "5",
                    "--output", str(out_dir / "peers.csv"),
                ],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with (out_dir / "peers.csv").open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            oracle = json.loads((out_dir / "archetype_oracle.json").read_text(encoding="utf-8"))

        stores = {row["store_id"] for row in rows}
        self.assertEqual(len(stores), 60)
        self.assertTrue(all(1 <= int(row["peer_rank"]) <= 5 for row in rows))
        self.assertTrue(all(float(row["similarity"]) <= 1.0 for row in rows))
        # Travel centers are the only format_type travel_center stores, so their nearest peer should be one too.
        travel = [store for store, archetype in oracle.items() if archetype == "travel_center"]
        self.assertGreaterEqual(len(travel), 2, "seed 42 should plant at least two travel centers")
        for store in travel:
            top = next(row for row in rows if row["store_id"] == store and row["peer_rank"] == "1")
            self.assertEqual(oracle[top["peer_id"]], "travel_center", f"{store} nearest peer was {top['peer_id']}")
            self.assertIn("format_type", top["shared_features"].split(";"))


if __name__ == "__main__":
    unittest.main()
