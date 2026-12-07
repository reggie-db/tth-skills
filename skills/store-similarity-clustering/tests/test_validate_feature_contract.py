from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_feature_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "feature-contract.template.json"


def load_template() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


class ValidateFeatureContractTest(unittest.TestCase):
    def run_validator(self, path: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(path), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def validate_contract(self, contract: dict, *args: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "contract.json"
            path.write_text(json.dumps(contract), encoding="utf-8")
            return self.run_validator(path, *args)

    def approved_variant(self, contract: dict) -> dict:
        contract = copy.deepcopy(contract)
        contract.update(
            {
                "contract_version": "1.0.0",
                "status": "approved",
                "approved_by": "cohort_owner",
                "approved_at": "2026-01-15T00:00:00Z",
            }
        )
        contract["cohorting"]["minimum_cohort_size"] = 5
        return contract

    def test_template_is_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_approvable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("approved_by", result.stderr)
        self.assertIn("status must be approved", result.stderr)

    def test_approved_variant_is_valid(self) -> None:
        result = self.validate_contract(self.approved_variant(load_template()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_performance_feature_cannot_be_similarity(self) -> None:
        contract = load_template()
        for feature in contract["features"]:
            if feature["feature_id"] == "avg_weekly_sales":
                feature["role"] = "similarity"
                feature["weight"] = 1.0
        result = self.validate_contract(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("clusters must not become sales tiers", result.stderr)

    def test_rule_tier_cannot_use_performance(self) -> None:
        contract = load_template()
        contract["rule_tiers"].insert(
            0, {"tier_id": "bad_tier", "description": "x", "conditions": [{"feature_id": "avg_weekly_sales", "operator": "gte", "value": 100000}]}
        )
        result = self.validate_contract(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("uses performance feature avg_weekly_sales", result.stderr)

    def test_protected_term_in_demographic_feature_is_rejected(self) -> None:
        contract = load_template()
        contract["features"].append(
            {
                "feature_id": "trade_area_hispanic_share",
                "family": "trade_area_demographics",
                "type": "numeric",
                "transform": "none",
                "aggregation_level": "trade_area_aggregate",
                "individual_level": False,
                "missing_policy": "skip_feature_for_pair",
                "weight": 0.5,
                "role": "similarity",
            }
        )
        result = self.validate_contract(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("protected-characteristic term", result.stderr)

    def test_individual_level_demographics_are_rejected(self) -> None:
        contract = load_template()
        for feature in contract["features"]:
            if feature["feature_id"] == "trade_area_population_density":
                feature["individual_level"] = True
        result = self.validate_contract(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("individual_level", result.stderr)

    def test_last_tier_must_be_catch_all(self) -> None:
        contract = load_template()
        contract["rule_tiers"][-1]["conditions"] = [{"feature_id": "format_type", "operator": "eq", "value": "kiosk"}]
        result = self.validate_contract(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("catch-all", result.stderr)

    def test_unknown_feature_in_tier_is_rejected(self) -> None:
        contract = load_template()
        contract["rule_tiers"][0]["conditions"][0]["feature_id"] = "not_a_feature"
        result = self.validate_contract(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown feature", result.stderr)

    def test_benchmark_sharing_requires_policy_reference(self) -> None:
        contract = self.approved_variant(load_template())
        contract["benchmark_sharing"]["enabled"] = True
        contract["benchmark_sharing"]["min_distinct_contributors"] = 7
        result = self.validate_contract(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("policy_reference is required", result.stderr)

    def test_benchmark_threshold_must_be_set_before_approval(self) -> None:
        contract = self.approved_variant(load_template())
        contract["benchmark_sharing"]["enabled"] = True
        contract["benchmark_sharing"]["policy_reference"] = "approved-policy-v1"
        result = self.validate_contract(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("policy owner chooses it", result.stderr)

    def test_synthetic_contract_cannot_be_approved(self) -> None:
        contract = self.approved_variant(load_template())
        contract["synthetic_data"] = True
        result = self.validate_contract(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("synthetic-data contract", result.stderr)

    def test_invalid_json_returns_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "broken.json"
            path.write_text("{", encoding="utf-8")
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid JSON", result.stderr)

    def test_census_sources_are_not_labelled_planned(self) -> None:
        # The census skill exists at v0.1.0, so its inputs must not say "planned".
        census_features = [
            feature
            for feature in load_template()["features"]
            if "census-demographics-enrichment" in str(feature.get("source", ""))
            or feature["feature_id"].startswith("trade_area_")
        ]
        self.assertTrue(census_features)
        for feature in census_features:
            self.assertNotIn("planned", feature.get("source", "").lower(), feature["feature_id"])
            self.assertNotIn("planned", feature.get("description", "").lower(), feature["feature_id"])
        self.assertTrue((SKILL_DIR.parent / "census-demographics-enrichment" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
