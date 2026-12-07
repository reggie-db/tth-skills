from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_source_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "source-contract.template.json"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_source_contract", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


VALIDATOR_MODULE = load_validator()


class ValidateSourceContractTest(unittest.TestCase):
    def run_validator(self, contract: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(contract), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def approved_contract(self) -> dict:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["contract_version"] = "1.0.0"
        contract["source"].update(
            {
                "source_slug": "market_price_feed",
                "display_name": "Licensed Market Price Feed",
                "owner": "data_platform",
            }
        )
        contract["documentation"]["docs_uri"] = "https://docs.example.invalid/market-prices"
        contract["rights"].update(
            {
                "data_rights_confirmed": True,
                "confirmed_by": "data_owner",
                "approved_purposes": ["market analysis"],
            }
        )
        contract["authorization"]["credential_reference"] = "external-ingestion/market-price-feed"
        contract["collection"].update(
            {
                "checkpoint_field": "updated_at",
                "checkpoint_semantics": "inclusive_with_id_tiebreaker",
                "deletion_semantics": "tombstone",
            }
        )
        contract["entities"][0].update(
            {
                "source_entity_id_path": "location.id",
                "crosswalk_keys": ["location.external_id"],
                "decision_required": False,
            }
        )
        contract["records"][0].update(
            {
                "endpoint_or_object": "/v1/prices",
                "source_record_key": ["id"],
                "observed_at_path": "observed_at",
                "updated_at_path": "updated_at",
                "field_mapping": [
                    {
                        "source_path": "price",
                        "canonical_field": "price_amount",
                        "type": "decimal",
                    }
                ],
                "decision_required": False,
            }
        )
        contract["deduplication"].update(
            {
                "per_source_key": ["source_slug", "source_record_id"],
                "cross_source_logical_key": [
                    "canonical_location_id",
                    "product_code",
                    "observed_at",
                ],
                "conflict_policy": "prefer_authoritative_latest_update",
                "decision_required": False,
            }
        )
        contract["privacy"].update(
            {
                "raw_retention_days": 365,
                "normalized_retention_days": 730,
            }
        )
        contract["operations"]["stop_conditions"] = [
            "authentication_failure",
            "unexpected_schema_fingerprint",
        ]
        return contract

    def write_contract(self, directory: str, contract: dict) -> Path:
        path = Path(directory) / "contract.json"
        path.write_text(json.dumps(contract), encoding="utf-8")
        return path

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_secret_value_is_rejected(self) -> None:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract["authorization"]["client_secret"] = "do-not-store-this"

        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path, "--allow-draft")

        self.assertEqual(result.returncode, 1)
        self.assertIn("Secret value field is forbidden", result.stderr)

    def test_unapproved_contract_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("data_rights_confirmed", result.stderr)
        self.assertIn("Unresolved", result.stderr)

    def test_approved_contract_is_deployable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, self.approved_contract())
            result = self.run_validator(path)

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_display_name_is_rejected_when_deployable(self) -> None:
        # The template value contains spaces, so the old prefix check let it through.
        contract = self.approved_contract()
        contract["source"]["display_name"] = "Replace with approved source name"

        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("Placeholder value: $.source.display_name", result.stderr)

    def test_placeholder_patterns_are_detected_anywhere_and_in_any_case(self) -> None:
        placeholders = [
            "replace_with_owner",
            "REPLACE_WITH_OWNER",
            "Replace with approved source name",
            "replace WITH owner",
            "bronze_replace_with_message",
            "replace.with.authorized.path",
            "<source name>",
            "Feed <owner>",
        ]
        for value in placeholders:
            with self.subTest(value=value):
                self.assertTrue(VALIDATOR_MODULE.is_placeholder(value))

    def test_real_values_are_not_flagged_as_placeholders(self) -> None:
        real_values = [
            "Licensed Market Price Feed",
            "replacement_cost_model",
            "Without replacement policy",
            "replace_without_review",
            "less than 5 and greater than 3",
            "",
        ]
        for value in real_values:
            with self.subTest(value=value):
                self.assertFalse(VALIDATOR_MODULE.is_placeholder(value))

    def test_mid_string_placeholder_fails_a_deployable_contract(self) -> None:
        contract = self.approved_contract()
        contract["records"][0]["record_type"] = "price_bronze_replace_with_record"

        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(temp_dir, contract)
            result = self.run_validator(path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("Placeholder value: $.records[0].record_type", result.stderr)

    def test_placeholders_do_not_block_a_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
