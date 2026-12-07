from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCORER = SKILL_DIR / "scripts" / "score_candidates.py"
WEIGHTS = SKILL_DIR / "assets" / "scoring-weights.json"
EXAMPLE = SKILL_DIR / "assets" / "candidates.example.json"


class ScoreCandidatesTest(unittest.TestCase):
    def run_scorer(self, payload: object, weights: Path = WEIGHTS, *args: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "candidates.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCORER), str(path), "--weights", str(weights), *args],
                check=False,
                capture_output=True,
                text=True,
            )

    def example(self) -> dict:
        return json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_scores_and_orders_foundations_first(self) -> None:
        result = self.run_scorer(self.example(), WEIGHTS, "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        ranking = json.loads(result.stdout)["ranking"]
        ids = [row["id"] for row in ranking]
        self.assertEqual(ids[:2], ["source_ingestion_foundation", "canonical_pos_model"])
        self.assertEqual(ranking[0]["flags"], ["foundation"])
        self.assertEqual(ids[3], "menu_mix_margin_matrix")
        self.assertIn("needs canonical_pos_model", ranking[3]["flags"])
        self.assertIn("external menu_item_master", ranking[3]["flags"])

    def test_dependency_is_placed_before_dependent_even_when_lower_priority(self) -> None:
        payload = {
            "candidates": [
                {
                    "id": "high_value_case",
                    "title": "High value case",
                    "depends_on": ["base_layer"],
                    "scores": {"value": 5, "data_readiness": 5, "effort": 5, "time_to_first_result": 5, "risk": 5},
                },
                {
                    "id": "base_layer",
                    "title": "Base layer",
                    "is_foundation": False,
                    "scores": {"value": 1, "data_readiness": 1, "effort": 1, "time_to_first_result": 1, "risk": 1},
                },
            ]
        }
        result = self.run_scorer(payload, WEIGHTS, "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        ids = [row["id"] for row in json.loads(result.stdout)["ranking"]]
        self.assertLess(ids.index("base_layer"), ids.index("high_value_case"))

    def test_compliance_gate_flags_low_risk_scores(self) -> None:
        result = self.run_scorer(self.example(), WEIGHTS, "--format", "json")
        ranking = {row["id"]: row for row in json.loads(result.stdout)["ranking"]}
        self.assertIn("compliance review", ranking["labor_schedule_compliance"]["flags"])
        self.assertNotIn("compliance review", ranking["voice_of_guest_themes"]["flags"])

    def test_mermaid_quadrant_points_are_inside_unit_square(self) -> None:
        result = self.run_scorer(self.example())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("```mermaid", result.stdout)
        self.assertIn("quadrantChart", result.stdout)
        points = re.findall(r"^\s{4}\d+ .*: \[([0-9.]+), ([0-9.]+)\]$", result.stdout, re.MULTILINE)
        self.assertEqual(len(points), 7)
        for x, y in points:
            self.assertGreaterEqual(float(x), 0.0)
            self.assertLessEqual(float(x), 1.0)
            self.assertGreaterEqual(float(y), 0.0)
            self.assertLessEqual(float(y), 1.0)

    def test_mermaid_labels_strip_unsafe_characters(self) -> None:
        payload = {
            "candidates": [
                {
                    "id": "unsafe_label_case",
                    "title": "Fuel: margin [by grade], #1 %",
                    "scores": {"value": 3, "data_readiness": 3, "effort": 3, "time_to_first_result": 3, "risk": 4},
                }
            ]
        }
        result = self.run_scorer(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        label_line = [line for line in result.stdout.splitlines() if line.startswith("    1 ")][0]
        self.assertEqual(label_line.count(":"), 1)
        self.assertNotIn("[by", label_line)

    def test_dependency_cycle_is_rejected(self) -> None:
        payload = {
            "candidates": [
                {"id": "first_item", "title": "First", "depends_on": ["second_item"],
                 "scores": {"value": 3, "data_readiness": 3, "effort": 3, "time_to_first_result": 3, "risk": 4}},
                {"id": "second_item", "title": "Second", "depends_on": ["first_item"],
                 "scores": {"value": 3, "data_readiness": 3, "effort": 3, "time_to_first_result": 3, "risk": 4}},
            ]
        }
        result = self.run_scorer(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Dependency cycle", result.stderr)

    def test_out_of_range_score_is_rejected(self) -> None:
        payload = {
            "candidates": [
                {"id": "bad_score_case", "title": "Bad", "scores": {"value": 6, "data_readiness": 3, "effort": 3,
                                                                    "time_to_first_result": 3, "risk": 4}}
            ]
        }
        result = self.run_scorer(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("scores.value must be an integer from 1 to 5", result.stderr)

    def test_boolean_score_is_rejected(self) -> None:
        payload = {
            "candidates": [
                {"id": "bool_score_case", "title": "Bool", "scores": {"value": True, "data_readiness": 3, "effort": 3,
                                                                     "time_to_first_result": 3, "risk": 4}}
            ]
        }
        result = self.run_scorer(payload)
        self.assertEqual(result.returncode, 1)

    def test_missing_dimension_is_rejected(self) -> None:
        payload = {
            "candidates": [
                {"id": "missing_dim_case", "title": "Missing", "scores": {"value": 3, "data_readiness": 3,
                                                                         "effort": 3, "risk": 4}}
            ]
        }
        result = self.run_scorer(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("time_to_first_result", result.stderr)

    def test_duplicate_candidate_id_is_rejected(self) -> None:
        item = {"id": "same_id_here", "title": "One",
                "scores": {"value": 3, "data_readiness": 3, "effort": 3, "time_to_first_result": 3, "risk": 4}}
        result = self.run_scorer({"candidates": [item, dict(item, title="Two")]})
        self.assertEqual(result.returncode, 1)
        self.assertIn("Duplicate candidate id", result.stderr)

    def test_bad_blend_is_rejected(self) -> None:
        weights = json.loads(WEIGHTS.read_text(encoding="utf-8"))
        weights["priority_blend"] = {"value": 0.9, "feasibility": 0.4}
        with tempfile.TemporaryDirectory() as temp_dir:
            bad = Path(temp_dir) / "weights.json"
            bad.write_text(json.dumps(weights), encoding="utf-8")
            result = self.run_scorer(self.example(), bad)
        self.assertEqual(result.returncode, 1)
        self.assertIn("priority_blend must sum to 1", result.stderr)

    def test_missing_candidate_file_returns_two(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCORER), str(SKILL_DIR / "assets" / "missing.json")],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
