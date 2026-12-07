from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_analysis_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "analysis-contract.template.json"


def approved_copy() -> dict:
    contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    contract.update(
        {
            "contract_version": "1.0.0",
            "owner": "store_analytics_owner",
            "approved_by": "category_owner",
            "approved_at": "2026-02-01T00:00:00Z",
            "source": {
                "catalog": "retail_demo",
                "schema": "basket",
                "line_table": "retail_demo.basket.basket_lines",
                "item_hierarchy_table": "retail_demo.basket.item_master",
            },
            "date_window": {"start": "2026-01-01", "end": "2026-03-31", "timezone": "America/Chicago"},
            "outputs": {"gold_schema": "retail_demo.basket_gold", "metric_view": True, "dashboard": True, "genie_trusted_assets": True},
        }
    )
    contract["segment_cuts"][0]["values"] = ["urban", "highway"]
    return contract


class ValidateAnalysisContractTest(unittest.TestCase):
    def run_validator(self, path: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(path), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def write_contract(self, temp_dir: str, contract: dict) -> Path:
        path = Path(temp_dir) / "analysis-contract.json"
        path.write_text(json.dumps(contract), encoding="utf-8")
        return path

    def test_template_is_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_approved(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("approved_by", result.stderr)
        self.assertIn("placeholder", result.stderr)

    def test_every_open_placeholder_is_listed(self) -> None:
        template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        def strings(value):
            if isinstance(value, dict):
                for item in value.values():
                    yield from strings(item)
            elif isinstance(value, list):
                for item in value:
                    yield from strings(item)
            elif isinstance(value, str):
                yield value
        expected = {text for text in strings(template) if "<" in text or ">" in text}
        self.assertGreater(len(expected), 5)
        result = self.run_validator(TEMPLATE)
        for placeholder in expected:
            self.assertIn(placeholder, result.stderr)

    def test_approved_contract_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, approved_copy())
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_loyalty_identifier_in_visit_key_is_rejected(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["basket"]["visit_key"].append("loyalty_id")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("loyalty, contact, or account identifier", result.stderr)

    def test_member_level_output_is_rejected(self) -> None:
        contract = approved_copy()
        contract["privacy"]["member_level_output"] = True
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("member_level_output", result.stderr)

    def test_automated_pricing_is_rejected(self) -> None:
        contract = approved_copy()
        contract["recommendation_policy"]["automated_pricing"] = True
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("automated_pricing", result.stderr)

    def test_low_pair_threshold_is_rejected(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["thresholds"]["min_pair_baskets"] = 5
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("min_pair_baskets must be at least 20", result.stderr)

    def test_voids_must_be_excluded(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["exclusions"]["voids"] = False
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("exclusions.voids must be true", result.stderr)

    def test_combo_headers_must_be_excluded_from_pairs(self) -> None:
        # A combo header counted as an item double-counts the combo, so the contract must say it is excluded.
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["exclusions"]["combo_headers"] = "include"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("exclusions.combo_headers must be exclude_from_pairs", result.stderr)

    def test_simpsons_check_is_required(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["statistics"]["simpsons_check"] = False
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("simpsons_check", result.stderr)

    def test_loyalty_cut_must_be_aggregate(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["segment_cuts"][3]["grain"] = "member"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("aggregate_segment", result.stderr)


if __name__ == "__main__":
    unittest.main()
