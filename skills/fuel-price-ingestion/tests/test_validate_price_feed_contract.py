from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_price_feed_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "price-feed-contract.template.json"


def approved_public_contract() -> dict:
    """A deployable contract for a public government API with no unit conversion."""
    contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    contract["contract_version"] = "1.0.0"
    for mapping in contract["canonical"]["grade_mappings"]:
        mapping.update({"mapping_basis": "source_documentation", "mapping_status": "approved"})
    contract["source"].update(
        {
            "source_slug": "public_weekly_benchmark",
            "display_name": "Public Weekly Benchmark Series",
            "source_type": "public_government_api",
            "owner": "market_analytics",
        }
    )
    contract["documentation"]["api_reference_uri"] = "https://www.eia.gov/opendata/"
    contract["rights"].update(
        {
            "data_rights_confirmed": True,
            "confirmed_by": "data_owner",
            "license_reference": "public agency data, attribution per source terms",
            "approved_purposes": ["market trend context"],
        }
    )
    contract["authorization"].update(
        {"credential_reference_type": "none_public", "credential_reference": "not_applicable_public"}
    )
    contract["collection"].update({"mode": "poll", "cadence": "PT6H", "pagination": "offset"})
    contract["feed"].update(
        {
            "observed_at_path": "period",
            "received_at_path": "_collected_at",
            "record_key_path": "series_period",
            "correction_semantics": "full_snapshot_replace",
            "decision_required": False,
        }
    )
    contract["canonical"]["decision_required"] = False
    contract["deduplication"].update(
        {
            "per_source_key": ["source_slug", "series", "period"],
            "cross_source_logical_key": ["padd", "grade", "price_type", "period"],
            "conflict_policy": "prefer_latest_snapshot",
            "superseded_copy_policy": "route_to_conflict",
            "decision_required": False,
        }
    )
    contract["privacy"].update({"raw_retention_days": 730, "normalized_retention_days": 1825})
    contract["operations"].update(
        {
            "freshness_target": "P8D",
            "stop_conditions": ["authentication_failure", "unexpected_schema_fingerprint"],
        }
    )
    return contract


def approved_licensed_contract() -> dict:
    """A deployable licensed survey feed that reports $/liter and needs a conversion."""
    contract = approved_public_contract()
    contract["source"].update(
        {
            "source_slug": "licensed_survey_feed",
            "display_name": "Licensed Retail Survey Feed",
            "source_type": "licensed_retail_survey_feed",
        }
    )
    contract["rights"]["license_reference"] = "contract reference held by the data owner"
    contract["rights"]["prohibited_uses"] = ["competitor-facing display"]
    contract["feed"]["source_unit"] = "usd_per_liter"
    contract["canonical"]["unit_conversions"] = [
        {
            "from_unit": "usd_per_liter",
            "to_unit": "usd_per_gallon",
            "factor": 3.785411784,
            "effective_from": "2026-01-01",
        }
    ]
    contract["feed"]["source_unit"] = "usd_per_liter"
    return contract


class ValidatePriceFeedContractTest(unittest.TestCase):
    def run_validator(self, contract: dict | Path, *args: str) -> subprocess.CompletedProcess[str]:
        if isinstance(contract, Path):
            path = contract
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(path), *args],
                check=False,
                capture_output=True,
                text=True,
            )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "contract.json"
            path.write_text(json.dumps(contract), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(path), *args],
                check=False,
                capture_output=True,
                text=True,
            )

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rights.data_rights_confirmed", result.stderr)
        self.assertIn("Placeholder value", result.stderr)
        self.assertIn("Unresolved decision", result.stderr)

    def test_secret_value_is_rejected(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["authorization"]["client_secret"] = "do-not-store-this"
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Secret value field is forbidden", result.stderr)

    def test_competitor_facing_output_is_rejected_even_in_draft(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["guardrails"]["competitor_facing_output"] = True
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("guardrails.competitor_facing_output must be false", result.stderr)

    def test_automated_price_action_is_rejected(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["guardrails"]["automated_price_action"] = True
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("automated_price_action", result.stderr)

    def test_price_in_logical_dedup_key_is_rejected(self) -> None:
        contract = approved_licensed_contract()
        contract["deduplication"]["cross_source_logical_key"].append("price_usd_per_gallon")
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("must not include a price field", result.stderr)

    def test_unconverted_source_unit_is_rejected(self) -> None:
        contract = approved_licensed_contract()
        contract["canonical"]["unit_conversions"] = []
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("needs a canonical.unit_conversions entry", result.stderr)

    def test_unknown_grade_is_rejected(self) -> None:
        contract = approved_public_contract()
        contract["canonical"]["grade_mappings"][0]["canonical_grade"] = "super_unleaded"
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("canonical_grade must be one of", result.stderr)

    def test_invalid_cadence_is_rejected(self) -> None:
        contract = approved_public_contract()
        contract["collection"]["cadence"] = "every hour"
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("ISO 8601 duration", result.stderr)

    def test_collection_time_without_semantics_is_rejected(self) -> None:
        contract = approved_public_contract()
        contract["feed"]["observed_at_semantics"] = "collected_at"
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("observed_at_semantics must be one of", result.stderr)

    def test_public_contract_is_deployable(self) -> None:
        result = self.run_validator(approved_public_contract())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("deployable", result.stdout)

    def test_licensed_contract_with_conversion_is_deployable(self) -> None:
        result = self.run_validator(approved_licensed_contract())
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_retention_blocks_deployment_only(self) -> None:
        contract = approved_public_contract()
        contract["privacy"]["raw_retention_days"] = None
        self.assertEqual(self.run_validator(contract, "--allow-draft").returncode, 0)
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("privacy.raw_retention_days must be a positive integer", result.stderr)

    def test_name_inferred_grade_mapping_is_proposed_in_a_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)
        mappings = json.loads(TEMPLATE.read_text(encoding="utf-8"))["canonical"]["grade_mappings"]
        self.assertTrue(all(m["mapping_status"] == "proposed" for m in mappings))

    def test_proposed_grade_mapping_blocks_deployment(self) -> None:
        contract = approved_public_contract()
        contract["canonical"]["grade_mappings"][0]["mapping_status"] = "proposed"
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("canonical.grade_mappings[0] must be approved", result.stderr)

    def test_approved_name_inferred_mapping_needs_an_approver(self) -> None:
        contract = approved_public_contract()
        contract["canonical"]["grade_mappings"][0].update(
            {"mapping_basis": "name_inferred", "mapping_status": "approved"}
        )
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("name_inferred and approved, so approved_by is required", result.stderr)

        contract["canonical"]["grade_mappings"][0]["approved_by"] = "grade_data_owner"
        self.assertEqual(self.run_validator(contract).returncode, 0)

    def test_unknown_grade_mapping_basis_is_rejected_in_draft(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["canonical"]["grade_mappings"][0]["mapping_basis"] = "looks_right"
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("mapping_basis must be one of", result.stderr)

    def test_superseded_copy_policy_must_be_approved_for_deployment(self) -> None:
        contract = approved_public_contract()
        self.assertEqual(self.run_validator(contract).returncode, 0)

        contract["deduplication"]["superseded_copy_policy"] = "unresolved"
        draft = self.run_validator(contract, "--allow-draft")
        self.assertEqual(draft.returncode, 0, draft.stderr)
        deployable = self.run_validator(contract)
        self.assertEqual(deployable.returncode, 1)
        self.assertIn("deduplication.superseded_copy_policy must be approved", deployable.stderr)

    def test_superseded_copy_policy_rejects_unknown_values_even_in_draft(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["deduplication"]["superseded_copy_policy"] = "keep_latest"
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("deduplication.superseded_copy_policy must be one of", result.stderr)

    def test_guardrails_object_is_required(self) -> None:
        contract = copy.deepcopy(approved_public_contract())
        del contract["guardrails"]
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("guardrails object is required", result.stderr)


if __name__ == "__main__":
    unittest.main()
