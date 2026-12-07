from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_rules_matrix.py"
TEMPLATE = SKILL_DIR / "assets" / "rules-matrix.template.json"


class ValidateRulesMatrixTest(unittest.TestCase):
    def run_validator(self, matrix: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(matrix), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def write_matrix(self, matrix: dict, root: Path) -> Path:
        path = root / "rules-matrix.json"
        path.write_text(json.dumps(matrix), encoding="utf-8")
        return path

    def template(self) -> dict:
        return json.loads(TEMPLATE.read_text(encoding="utf-8"))

    def rule(self, matrix: dict, rule_id: str) -> dict:
        return next(rule for rule in matrix["rules"] if rule["rule_id"] == rule_id)

    def approved_matrix(self) -> dict:
        matrix = self.template()
        matrix.update(
            {
                "matrix_id": "store_weather_actions_us",
                "matrix_version": "1.0.0",
                "status": "approved",
                "owner": "food_safety_and_store_operations",
                "approved_by": "rule_approver_role",
            }
        )
        matrix["rules"] = [rule for rule in matrix["rules"] if rule["status"] != "pending_source_verification"]
        for rule in matrix["rules"]:
            rule["status"] = "active"
        return matrix

    def assert_rejected(self, matrix: dict, message: str) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_matrix(matrix, Path(temp_dir))
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Deployable rules matrices must have status approved", result.stderr)
        self.assertIn("Placeholder", result.stderr)

    def test_approved_matrix_is_deployable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_matrix(self.approved_matrix(), Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_overlapping_heat_bands_are_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "heat_index_danger")["min_inclusive"] = 100
        self.assert_rejected(matrix, "Overlapping thresholds in heat_index_nws_categories")

    def test_gap_between_heat_bands_is_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "heat_index_danger")["min_inclusive"] = 104
        self.assert_rejected(matrix, "not contiguous in heat_index_nws_categories")

    def test_auto_close_is_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "heat_index_extreme_danger")["auto_close_allowed"] = True
        self.assert_rejected(matrix, "auto_close_allowed must be false")

    def test_close_or_discipline_action_is_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "heat_index_extreme_danger")["store_actions"] = ["close_store_for_heat"]
        self.assert_rejected(matrix, "must not close, discipline, terminate, suspend, or automate")

    def test_rule_without_source_url_is_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "wbgt_moderate_unacclimatized_action_limit")["source_urls"] = []
        self.assert_rejected(matrix, "wbgt_moderate_unacclimatized_action_limit")

    def test_plain_http_source_is_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "nws_heat_advisory")["source_urls"] = ["http://www.weather.gov/ilm/criteria"]
        self.assert_rejected(matrix, "HTTPS URLs without credentials")

    def test_invalid_effective_window_is_rejected(self) -> None:
        matrix = self.template()
        self.rule(matrix, "heat_index_caution")["effective_to"] = "2026-01-01"
        self.assert_rejected(matrix, "effective_to must be after effective_from")

    def test_missing_rule_owner_is_rejected(self) -> None:
        matrix = self.template()
        matrix["owner"] = ""
        self.assert_rejected(matrix, "Missing required value: owner")

    def test_personal_email_is_rejected(self) -> None:
        matrix = self.template()
        matrix["owner"] = "person@example.com"
        self.assert_rejected(matrix, "Personal contact details are not allowed")

    def test_pending_rule_blocks_deployment(self) -> None:
        matrix = self.approved_matrix()
        pending = copy.deepcopy(self.template()["rules"][-2])
        matrix["rules"].append(pending)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_matrix(matrix, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("deployable matrices allow only active or retired rules", result.stderr)

    def test_versioned_rule_with_non_overlapping_windows_is_accepted(self) -> None:
        matrix = self.approved_matrix()
        prior = self.rule(matrix, "heat_index_danger")
        prior["effective_to"] = "2027-06-01"
        successor = copy.deepcopy(prior)
        successor["effective_from"] = "2027-06-01"
        successor["effective_to"] = None
        successor["label"] = "Heat index 103 to 124 F (NWS Danger category, reviewed 2027)"
        matrix["rules"].append(successor)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_matrix(matrix, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_overlapping_versions_of_same_rule_are_rejected(self) -> None:
        matrix = self.approved_matrix()
        successor = copy.deepcopy(self.rule(matrix, "heat_index_danger"))
        successor["effective_from"] = "2027-01-01"
        matrix["rules"].append(successor)
        self.assert_rejected(matrix, "Overlapping effective windows for rule_id heat_index_danger")


if __name__ == "__main__":
    unittest.main()
