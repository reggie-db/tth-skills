from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_alert_source_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "alert-source-contract.template.json"


class ValidateAlertSourceContractTest(unittest.TestCase):
    def run_validator(self, contract: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(contract), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def write_contract(self, contract: dict, root: Path) -> Path:
        path = root / "alert-source-contract.json"
        path.write_text(json.dumps(contract), encoding="utf-8")
        return path

    def template(self) -> dict:
        return json.loads(TEMPLATE.read_text(encoding="utf-8"))

    def approved_contract(self) -> dict:
        contract = self.template()
        contract.update({"contract_version": "1.0.0", "status": "approved", "approved_by": "data_owner_role"})
        contract["source"]["owner"] = "food_safety_data_owner"
        contract["client_identity"]["user_agent"] = "tth-food-safety-alerts/1.0.0 (role-alias-approved)"
        contract["client_identity"]["contact_reference"] = "food-safety-alerts-alias-approved"
        contract["rights"].update(
            {
                "terms_uri": "https://www.weather.gov/disclaimer",
                "terms_reviewed_on": "2026-12-04",
                "use_confirmed_by": "legal_review_role",
                "approved_purposes": ["store safety decision support"],
            }
        )
        contract["landing"]["raw_table"] = "food_safety_raw.nws_alerts"
        contract["scope"]["store_coordinates_source"] = "store-master-approved-view"
        contract["normalization"]["units_declared"] = "degC_converted_to_degF_with_versioned_rule"
        contract["operations"].update(
            {
                "acknowledgment_target_minutes": 120,
                "monitoring_reference": "food-safety-alert-health-view",
            }
        )
        return contract

    def assert_rejected(self, contract: dict, message: str) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Deployable contracts must have status approved", result.stderr)
        self.assertIn("terms_reviewed_on", result.stderr)
        self.assertIn("Placeholder", result.stderr)

    def test_approved_contract_is_deployable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(self.approved_contract(), Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_placeholder_inside_user_agent_blocks_deployment(self) -> None:
        contract = self.approved_contract()
        contract["client_identity"]["user_agent"] = "tth-food-safety-alerts/1.0.0 (replace_with_role_contact_alias)"
        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.run_validator(self.write_contract(contract, Path(temp_dir)))
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("$.client_identity.user_agent", result.stderr)

    def test_personal_email_in_user_agent_is_rejected(self) -> None:
        contract = self.template()
        contract["client_identity"]["user_agent"] = "tth-food-safety-alerts/0.1.0 (person@example.com)"
        self.assert_rejected(contract, "must not contain an email address")

    def test_personal_email_anywhere_is_rejected(self) -> None:
        contract = self.template()
        contract["rights"]["use_confirmed_by"] = "reviewer@example.com"
        self.assert_rejected(contract, "Personal contact details are not allowed")

    def test_nws_without_user_agent_is_rejected(self) -> None:
        contract = self.template()
        contract["client_identity"]["user_agent"] = ""
        self.assert_rejected(contract, "NWS requests require client_identity.user_agent")

    def test_html_listing_cannot_be_fetched_automatically(self) -> None:
        contract = self.template()
        contract["source"]["source_type"] = "html_listing"
        contract["source"]["agency"] = "FDA"
        contract["endpoint"]["base_url"] = "https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts"
        contract["endpoint"]["fetch_method"] = "api_get"
        self.assert_rejected(contract, "must use endpoint.fetch_method manual_review")

    def test_plain_http_endpoint_is_rejected(self) -> None:
        contract = self.template()
        contract["endpoint"]["base_url"] = "http://api.weather.gov"
        self.assert_rejected(contract, "endpoint.base_url must be an HTTPS URL")

    def test_invalid_cadence_is_rejected(self) -> None:
        contract = self.template()
        contract["collection"]["cadence"] = "every 15 minutes"
        self.assert_rejected(contract, "collection.cadence must be an ISO 8601 duration")

    def test_raw_payload_must_be_preserved(self) -> None:
        contract = self.template()
        contract["normalization"]["preserve_raw_payload"] = False
        self.assert_rejected(contract, "normalization.preserve_raw_payload must be true")

    def test_plaintext_secret_is_rejected(self) -> None:
        contract = self.template()
        contract["authorization"]["client_secret"] = "do-not-store-this"
        self.assert_rejected(contract, "Secret value field is forbidden")

    def test_api_key_source_requires_secret_reference(self) -> None:
        contract = self.template()
        contract["source"].update({"agency": "AIRNOW", "source_slug": "airnow_aqi_feed"})
        contract["authorization"]["method"] = "api_key"
        self.assert_rejected(contract, "authorization.credential_reference_type must be secret_scope or uc_connection")


if __name__ == "__main__":
    unittest.main()
