from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_traceability_contract.py"
TEMPLATE = SKILL_DIR / "assets" / "traceability-contract.template.json"


class ValidateTraceabilityContractTest(unittest.TestCase):
    def run_validator(self, contract: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(contract), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def write_contract(self, contract: dict, root: Path) -> Path:
        path = root / "traceability-contract.json"
        path.write_text(json.dumps(contract), encoding="utf-8")
        return path

    def approved_contract(self) -> dict:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        contract.update(
            {
                "contract_id": "fsma_traceability_us",
                "contract_version": "1.0.0",
                "status": "approved",
                "owner": "traceability_data_owner",
                "approved_by": "food_safety_and_legal_change_record_204",
            }
        )
        snapshot = contract["regulatory_snapshot"]
        snapshot.update(
            {
                "verified_on": "2026-11-11",
                "compliance_timing_summary": "official_sources_rechecked_and_recorded",
                "applicability_status": "in_scope",
                "applicability_basis_reference": "legal-review-204",
                "exemptions_reviewed": True,
                "legal_owner": "legal_food_regulatory",
                "food_safety_owner": "food_safety_traceability",
                "retention_policy_reference": "records-policy-204",
            }
        )
        contract["scope"].update(
            {
                "legal_entities": ["entity_1"],
                "facilities": ["facility_1"],
                "covered_activities": ["receiving", "shipping", "transformation"],
                "covered_products_reference": "approved-ftl-scope-204",
                "ftl_determination_owner": "food_safety_traceability",
                "source_systems": ["erp", "warehouse", "production"],
            }
        )
        contract["tlc_policy"].update(
            {
                "assignment_authority_reference": "tlc-policy-204",
                "receiving_from_exempt_policy_reference": "not-in-current-scope",
            }
        )
        for mapping in contract["event_mappings"]:
            mapping["source_name"] = f"{mapping['cte']}_source"
            mapping["source_object"] = f"silver_{mapping['cte']}"
            mapping["fields"] = {
                key: f"source.{key}" for key in mapping["fields"]
            }
            if mapping["cte"] == "transformation":
                mapping["genealogy"].update(
                    {
                        "edge_id": "source.edge_id",
                        "input_lot_key": "source.input_lot_key",
                        "output_lot_key": "source.output_lot_key",
                        "conversion_rule_reference": "uom-policy-v1",
                        "source_evidence_reference": "source.production_log_id",
                    }
                )
        contract["export"].update(
            {
                "owner": "regulatory_response_owner",
                "reviewer": "food_safety_reviewer",
                "approved_delivery_channel_reference": "secure-delivery-procedure-204",
            }
        )
        contract["operations"].update(
            {
                "quarantine_owner": "traceability_operations",
                "readiness_rehearsal_cadence": "quarterly",
                "deadline_alert_reference": "response-alert-204",
            }
        )
        return contract

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("resolved in-scope applicability", result.stderr)
        self.assertIn("Placeholder", result.stderr)

    def test_approved_contract_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(self.approved_contract(), Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unresolved_legal_scope_is_rejected(self) -> None:
        contract = self.approved_contract()
        contract["regulatory_snapshot"]["applicability_status"] = "unresolved"
        contract["regulatory_snapshot"]["exemptions_reviewed"] = False
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("resolved in-scope applicability", result.stderr)
        self.assertIn("exemptions_reviewed", result.stderr)

    def test_broken_transformation_genealogy_is_rejected(self) -> None:
        contract = self.approved_contract()
        transformation = next(
            mapping for mapping in contract["event_mappings"] if mapping["cte"] == "transformation"
        )
        del transformation["genealogy"]["output_lot_key"]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("transformation genealogy is missing: output_lot_key", result.stderr)

    def test_missing_24_hour_export_controls_are_rejected(self) -> None:
        contract = self.approved_contract()
        contract["export"]["owner"] = ""
        contract["export"]["response_sla_hours"] = 48
        contract["export"]["human_approval_required_before_delivery"] = False
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("export.owner", result.stderr)
        self.assertIn("1 through 24", result.stderr)
        self.assertIn("human_approval_required_before_delivery", result.stderr)

    def test_automatic_tlc_reassignment_is_rejected(self) -> None:
        contract = self.approved_contract()
        contract["tlc_policy"]["reassignment_policy"] = "automatic_on_receipt"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("reassignment_policy", result.stderr)

    def test_plaintext_secret_is_rejected(self) -> None:
        contract = self.approved_contract()
        contract["operations"]["api_token"] = "dapi" + "123456789012345678901234567890"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_contract(contract, Path(temp_dir))
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Plaintext", result.stderr)


if __name__ == "__main__":
    unittest.main()
