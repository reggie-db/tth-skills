from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_message_mapping.py"
TEMPLATE = SKILL_DIR / "assets" / "message-mapping.template.json"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_message_mapping", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


VALIDATOR_MODULE = load_validator()


def bundle_sha(files: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for path, sha256 in sorted(files):
        digest.update(path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


class ValidateMessageMappingTest(unittest.TestCase):
    def run_validator(self, contract: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(contract), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def approved_contract(self, xsd_bytes: bytes) -> dict:
        contract = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        xsd_sha = hashlib.sha256(xsd_bytes).hexdigest()
        contract.update(
            {
                "contract_id": "site_report_v1",
                "mapping_version": "1.0.0",
                "status": "approved",
                "owner": "data_platform",
                "approved_by": "data_owner",
            }
        )
        contract["rights"].update(
            {
                "schema_use_confirmed": True,
                "confirmation_reference": "approved-license-record",
                "allowed_purposes": ["operational reporting"],
            }
        )
        contract["source"].update(
            {
                "source_slug": "store_system",
                "trading_partner_profile": "approved_profile",
                "landing_path": "/Volumes/catalog/schema/inbound/site-report",
                "routing_discriminator": "namespace_and_root",
            }
        )
        contract["message"].update(
            {
                "standard_version": "authorized-v1",
                "message_type": "site_report",
                "grain": "one row per source report record",
            }
        )
        contract["xsd"]["files"] = [{"path": "schemas/message.xsd", "sha256": xsd_sha}]
        contract["xsd"]["bundle_sha256"] = bundle_sha([("schemas/message.xsd", xsd_sha)])
        contract["xml"]["row_tag"] = "ReportRecord"
        contract["target"].update(
            {
                "bronze_table": "bronze_site_report",
                "quarantine_table": "quarantine_site_report",
                "silver_table": "silver_site_report",
                "primary_key": ["record_id"],
                "source_document_id_column": "document_id",
                "source_record_id_column": "record_id",
                "event_time_column": "reported_at",
            }
        )
        contract["mappings"] = [
            {
                "source_path": "DocumentId",
                "target_column": "document_id",
                "target_type": "STRING",
                "required": True,
                "preserve_source": True,
                "transform": "identity",
                "timezone": "",
                "unit": "",
                "currency": "",
                "code_map": {},
            },
            {
                "source_path": "RecordId",
                "target_column": "record_id",
                "target_type": "STRING",
                "required": True,
                "preserve_source": True,
                "transform": "identity",
                "timezone": "",
                "unit": "",
                "currency": "",
                "code_map": {},
            },
            {
                "source_path": "ReportedAt",
                "target_column": "reported_at",
                "target_type": "TIMESTAMP",
                "required": True,
                "preserve_source": True,
                "transform": "to_timestamp",
                "timezone": "UTC",
                "unit": "",
                "currency": "",
                "code_map": {},
            },
        ]
        contract["business_rules"]["required_columns"] = ["document_id", "record_id", "reported_at"]
        contract["privacy"].update({"raw_retention_days": 365, "silver_retention_days": 730})
        return contract

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("schema_use_confirmed", result.stderr)
        self.assertIn("Placeholder", result.stderr)

    def test_approved_contract_and_xsd_bundle_are_valid(self) -> None:
        xsd_bytes = b'<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>'
        contract = self.approved_contract(xsd_bytes)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            xsd_path = root / "xsd" / "schemas" / "message.xsd"
            xsd_path.parent.mkdir(parents=True)
            xsd_path.write_bytes(xsd_bytes)
            contract_path = root / "contract.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            result = self.run_validator(contract_path, "--xsd-root", str(root / "xsd"))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("verified XSD bundle", result.stdout)

    def test_xsd_fingerprint_mismatch_is_rejected(self) -> None:
        xsd_bytes = b'<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>'
        contract = self.approved_contract(xsd_bytes)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            xsd_path = root / "xsd" / "schemas" / "message.xsd"
            xsd_path.parent.mkdir(parents=True)
            xsd_path.write_bytes(b"changed")
            contract_path = root / "contract.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            result = self.run_validator(contract_path, "--xsd-root", str(root / "xsd"))

        self.assertEqual(result.returncode, 1)
        self.assertIn("fingerprint mismatch", result.stderr)

    def test_transform_requires_preserved_source_value(self) -> None:
        contract = self.approved_contract(b"xsd")
        contract["mappings"][2]["preserve_source"] = False

        with tempfile.TemporaryDirectory() as temp_dir:
            contract_path = Path(temp_dir) / "contract.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            result = self.run_validator(contract_path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("must preserve the source value", result.stderr)

    def test_unknown_primary_key_column_is_rejected(self) -> None:
        contract = self.approved_contract(b"xsd")
        contract["target"]["primary_key"] = ["missing_column"]

        with tempfile.TemporaryDirectory() as temp_dir:
            contract_path = Path(temp_dir) / "contract.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            result = self.run_validator(contract_path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("unmapped target column", result.stderr)

    def test_placeholder_detection_covers_template_styles(self) -> None:
        placeholders = [
            "replace_with_owner",
            "REPLACE_WITH_CONTRACT_ID",
            "replace with authorized version",
            "bronze_replace_with_message",
            "quarantine_replace_with_message",
            "replace.with.authorized.path",
            "replace.file",
            "unresolved",
            "<record element>",
        ]
        for value in placeholders:
            with self.subTest(value=value):
                self.assertTrue(VALIDATOR_MODULE.is_placeholder(value))

    def test_real_values_are_not_placeholders(self) -> None:
        real_values = [
            "ReportRecord",
            "bronze_site_report",
            "replace_file",
            "replacement_policy",
            "Without replacement",
            "append",
        ]
        for value in real_values:
            with self.subTest(value=value):
                self.assertFalse(VALIDATOR_MODULE.is_placeholder(value))

    def test_mid_string_placeholder_in_approved_contract_is_rejected(self) -> None:
        xsd_bytes = b'<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>'
        contract = self.approved_contract(xsd_bytes)
        contract["target"]["silver_table"] = "silver_replace_with_message"

        with tempfile.TemporaryDirectory() as temp_dir:
            contract_path = Path(temp_dir) / "contract.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            result = self.run_validator(contract_path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("Placeholder or unresolved value: $.target.silver_table", result.stderr)

    def test_ignored_namespaces_require_collision_review(self) -> None:
        contract = self.approved_contract(b"xsd")
        contract["xml"]["namespace_policy"] = "ignore"

        with tempfile.TemporaryDirectory() as temp_dir:
            contract_path = Path(temp_dir) / "contract.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            result = self.run_validator(contract_path)

        self.assertEqual(result.returncode, 1)
        self.assertIn("namespace_collision_reviewed", result.stderr)


if __name__ == "__main__":
    unittest.main()
