from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_share_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "share-contract.template.json"


class ValidateShareContractTest(unittest.TestCase):
    def run_validator(self, contract: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(contract), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def write_contract(self, contract: dict, root: Path) -> Path:
        path = root / "share-contract.json"
        path.write_text(json.dumps(contract), encoding="utf-8")
        return path

    def approved_contract(self) -> dict:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract.update({"contract_version": "1.0.0", "status": "approved"})
        contract["agreement"].update(
            {
                "agreement_reference": "agreement-2026-104",
                "legal_owner": "franchise_legal",
                "data_owner": "partner_data_owner",
                "approved": True,
                "approved_purposes": ["store_performance_reporting"],
                "prohibited_uses": ["redistribution", "individual_competitor_pricing"],
                "redistribution_policy": "prohibited",
                "retention_days": 365,
                "termination_behavior": "revoke_access_and_stop_refresh",
            }
        )
        contract["recipient"].update(
            {
                "recipient_slug": "operator_104",
                "organization_name": "Synthetic Operator 104",
                "technical_owner": "partner_platform_owner",
                "recipient_properties": {"partner_id": "partner-104"},
            }
        )
        contract["assets"][0].update(
            {
                "grain": ["partner_id", "location_id", "business_date"],
                "allowed_columns": [
                    "location_id",
                    "business_date",
                    "net_sales",
                    "peer_median_net_sales",
                    "peer_count",
                    "benchmark_policy_version",
                ],
                "decision_required": False,
            }
        )
        contract["scoping"]["entitlement_reference"] = (
            "partner_governance.production.partner_entitlement"
        )
        contract["benchmark_policy"].update(
            {
                "policy_reference": "peer-benchmark-policy-v3",
                "k": 8,
                "approved_dimensions": ["market_tier", "location_format"],
                "approved_periods": ["fiscal_month", "fiscal_quarter"],
                "rounding_or_bucketing_policy": "round_currency_to_nearest_100",
                "dominant_contributor_policy": "suppress_above_35_percent",
            }
        )
        contract["operations"].update(
            {
                "audit_retention_days": 730,
                "support_owner": "partner_data_operations",
                "revocation_owner": "partner_access_owner",
                "incident_procedure_reference": "partner-sharing-incident-v2",
                "stop_conditions": [
                    "expired_agreement",
                    "cross_partner_scope_test_failure",
                    "benchmark_privacy_test_failure",
                ],
                "approvals": {
                    "recipient_creation": True,
                    "share_or_clean_room_creation": True,
                    "grants_and_credentials": True,
                    "schedule_enablement": True,
                },
            }
        )
        return contract

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("status must be approved", result.stderr)
        self.assertIn("Placeholder", result.stderr)

    def test_approved_contract_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(self.approved_contract(), Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_base_table_is_rejected(self) -> None:
        contract = self.approved_contract()
        contract["assets"][0]["asset_type"] = "base_table"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("shares a base_table", result.stderr)

    def test_benchmark_below_two_is_rejected(self) -> None:
        contract = self.approved_contract()
        contract["benchmark_policy"]["k"] = 1
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("at least 2", result.stderr)

    def test_incompatible_authentication_is_rejected(self) -> None:
        contract = self.approved_contract()
        contract["delivery"]["mode"] = "opensharing_open"
        contract["delivery"]["authentication"] = "databricks_identity"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("incompatible", result.stderr)

    def test_genie_clean_room_requires_privacy_controls(self) -> None:
        contract = self.approved_contract()
        contract["delivery"].update(
            {"mode": "genie_clean_room", "authentication": "databricks_identity"}
        )
        contract["genie"]["mode"] = "clean_room"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("beta_acknowledged", result.stderr)
        self.assertIn("daily_prompt_limit", result.stderr)
        self.assertIn("conversation_audit_gap_acknowledged", result.stderr)

    def test_complete_genie_clean_room_is_valid(self) -> None:
        contract = self.approved_contract()
        contract["delivery"].update(
            {"mode": "genie_clean_room", "authentication": "databricks_identity"}
        )
        contract["genie"].update(
            {
                "mode": "clean_room",
                "daily_prompt_limit": 100,
                "beta_acknowledged": True,
                "documentation_verified_on": "2026-11-11",
                "conversation_audit_gap_acknowledged": True,
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_genie_snapshot_rejects_metric_views(self) -> None:
        contract = self.approved_contract()
        contract["delivery"].update(
            {"mode": "genie_snapshot", "authentication": "databricks_identity"}
        )
        contract["genie"].update({"mode": "snapshot", "contains_metric_views": True})
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot contain Metric Views", result.stderr)

    def test_plaintext_secret_is_rejected(self) -> None:
        contract = copy.deepcopy(self.approved_contract())
        contract["delivery"]["access_token"] = "dapi" + "123456789012345678901234567890"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Secret-bearing field", result.stderr)
        self.assertIn("Plaintext credential-like", result.stderr)


if __name__ == "__main__":
    unittest.main()
