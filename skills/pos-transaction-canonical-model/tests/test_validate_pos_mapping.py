from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_pos_mapping.py"
TEMPLATE = SKILL_DIR / "assets" / "pos-mapping.template.json"
MODEL = SKILL_DIR / "assets" / "canonical-model.json"


def resolve_placeholders(value: Any) -> Any:
    """Replace every replace_with placeholder with a synthetic resolved value."""
    if isinstance(value, dict):
        return {resolve_placeholders(k): resolve_placeholders(v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_placeholders(item) for item in value]
    if isinstance(value, str) and value.startswith("replace_with"):
        return "resolved" + value[len("replace_with") :]
    return value


def build_approved_contract() -> dict:
    """Fill every required canonical field for every source with an approved, synthetic mapping."""
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    contract = resolve_placeholders(json.loads(TEMPLATE.read_text(encoding="utf-8")))
    contract.update({"status": "approved", "approved_by": "data_owner"})
    contract["rights"].update(
        {"schema_use_confirmed": True, "confirmation_reference": "synthetic-test", "allowed_purposes": ["reporting"]}
    )
    for source in contract["sources"]:
        mappings = []
        for entity in source["supported_entities"]:
            for name, spec in model["entities"][entity]["fields"].items():
                canonical = f"{entity}.{name}"
                if spec["required"] and not spec.get("derived"):
                    if name == "business_date" and source["keys"]["business_date_policy"] == "derived_from_cutover":
                        continue
                    mappings.append(_approved(canonical, f"src_{entity}_{name}"))
        mappings.append(_approved("check.source_revision", "src_check_revision"))
        for mapping in mappings:
            if mapping["canonical_field"] == "check.source_system":
                mapping.update({"transform": "constant", "args": {"value": source["source_id"]}, "source_path": "constant"})
        source["mappings"] = mappings
        source["inventory"] = [mapping["source_path"] for mapping in mappings]
        source["keys"]["revision_policy"] = "monotonic_revision"
        source["keys"]["correction_mode"] = "auto_cdc_type_1"
    return contract


def _approved(canonical: str, source_path: str) -> dict:
    return {
        "canonical_field": canonical,
        "source_path": source_path,
        "transform": "identity",
        "args": {},
        "evidence": "sample",
        "confidence": "high",
        "review_status": "approved",
        "reviewed_by": "data_owner",
        "notes": "",
    }


class ValidatePosMappingTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.temp_dir = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write(self, name: str, payload: Any) -> Path:
        path = self.temp_dir / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def run_validator(self, contract: Any, *args: str, model: Path = MODEL) -> subprocess.CompletedProcess[str]:
        path = contract if isinstance(contract, Path) else self.write("contract.json", contract)
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(path), "--canonical-model", str(model), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_template_is_a_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("valid (draft)", result.stdout)
        self.assertIn("Coverage report", result.stdout)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("must be approved", result.stderr)
        self.assertIn("Placeholder or unresolved value", result.stderr)

    def test_resolved_approved_contract_is_deployable(self) -> None:
        result = self.run_validator(build_approved_contract())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("valid (deployable)", result.stdout)

    def test_matrix_flag_prints_markdown(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft", "--matrix")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("| canonical field | naxml_site_silver | vendor_a_v1 |", result.stdout)
        self.assertIn("| check.total_amount |", result.stdout)

    def test_unknown_canonical_field_is_rejected(self) -> None:
        contract = build_approved_contract()
        contract["sources"][0]["mappings"][0]["canonical_field"] = "check.not_a_field"
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown canonical field", result.stderr)

    def test_secret_value_is_rejected(self) -> None:
        contract = build_approved_contract()
        contract["sources"][0]["client_secret"] = "do-not-store-this"
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Secret value field is forbidden", result.stderr)

    def test_card_number_source_path_is_rejected(self) -> None:
        contract = build_approved_contract()
        contract["sources"][0]["mappings"][0]["source_path"] = "card_number"
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("card or account data", result.stderr)

    def test_ai_suggested_mapping_needs_a_named_reviewer(self) -> None:
        contract = build_approved_contract()
        mapping = contract["sources"][0]["mappings"][0]
        mapping.update({"evidence": "ai_suggested", "reviewed_by": ""})
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires reviewed_by", result.stderr)

    def test_auto_cdc_requires_a_sequence(self) -> None:
        contract = build_approved_contract()
        contract["sources"][0]["keys"]["revision_policy"] = "append_only"
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("auto_cdc correction modes need", result.stderr)

    def test_missing_required_mapping_blocks_deployable_only(self) -> None:
        contract = build_approved_contract()
        contract["sources"][0]["mappings"] = [m for m in contract["sources"][0]["mappings"] if m["canonical_field"] != "check.total_amount"]
        contract["sources"][0]["inventory"] = [m["source_path"] for m in contract["sources"][0]["mappings"]]
        deployable = self.run_validator(contract)
        self.assertEqual(deployable.returncode, 1)
        self.assertIn("no mapping for required check.total_amount", deployable.stderr)
        draft = self.run_validator(contract, "--allow-draft")
        self.assertEqual(draft.returncode, 0, draft.stderr)
        self.assertIn("no mapping for required check.total_amount", draft.stderr)

    def test_unmapped_inventory_blocks_deployable(self) -> None:
        contract = build_approved_contract()
        contract["sources"][0]["inventory"].append("extra_column")
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unmapped source column", result.stderr)

    def test_shared_field_needs_policy_when_duplicates_are_possible(self) -> None:
        contract = build_approved_contract()
        contract["source_overlap"] = "possible_duplicate_checks"
        deployable = self.run_validator(contract)
        self.assertEqual(deployable.returncode, 1)
        self.assertIn("add a unified_view_policies entry", deployable.stderr)
        draft = self.run_validator(contract, "--allow-draft")
        self.assertEqual(draft.returncode, 0, draft.stderr)

    def test_precedence_policy_must_list_every_source(self) -> None:
        contract = build_approved_contract()
        contract["source_overlap"] = "possible_duplicate_checks"
        contract["unified_view_policies"] = [
            {"canonical_field": name, "strategy": "source_precedence", "precedence": ["vendor_a_v1"]}
            for name in ("check.total_amount", "check.source_check_id", "check.location_id", "check.business_date",
                         "check.check_status", "check.check_type", "check.currency_code", "check.event_ts_utc",
                         "check.channel_code", "check.source_revision", "check.source_system")
        ]
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("precedence must list every mapping source", result.stderr)

    def test_overlapping_location_scopes_are_rejected(self) -> None:
        contract = build_approved_contract()
        contract["sources"][1]["location_scope"] = list(contract["sources"][0]["location_scope"])
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("location_scope overlaps", result.stderr)

    def channel_map_contract(self, args: dict, review: str = "approved") -> dict:
        contract = build_approved_contract()
        mappings = contract["sources"][0]["mappings"]
        mappings[:] = [m for m in mappings if m["canonical_field"] != "check.channel_code"]
        mappings.append(
            {
                "canonical_field": "check.channel_code",
                "source_path": "orders.order_type",
                "transform": "map_code",
                "args": args,
                "evidence": "sample",
                "confidence": "medium",
                "review_status": review,
                "reviewed_by": "data_owner" if review == "approved" else "",
            }
        )
        contract["sources"][0]["inventory"] = [m["source_path"] for m in mappings]
        return contract

    def test_map_code_requires_an_explicit_unmapped_bucket(self) -> None:
        # Regression: the Genie run had a channel CASE with no PU branch, so 100 of 180 checks had NULL channel.
        contract = self.channel_map_contract({"code_map": {"DT": "drive_thru", "PU": "pickup"}})
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires args.unmapped_value", result.stderr)

    def test_unmapped_bucket_must_be_an_allowed_channel(self) -> None:
        contract = self.channel_map_contract({"code_map": {"PU": "pickup"}, "unmapped_value": "unknown_code"})
        result = self.run_validator(contract, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unmapped bucket", result.stderr)

    def test_pickup_and_unmapped_bucket_make_a_deployable_channel_map(self) -> None:
        contract = self.channel_map_contract({"code_map": {"DT": "drive_thru", "PU": "pickup"}, "unmapped_value": "unmapped"})
        result = self.run_validator(contract)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_code_map_target_outside_allowed_values_blocks_deployment(self) -> None:
        contract = self.channel_map_contract({"code_map": {"PU": "curbside"}, "unmapped_value": "unmapped"})
        draft = self.run_validator(contract, "--allow-draft")
        self.assertEqual(draft.returncode, 0, draft.stderr)
        self.assertIn("is not an allowed check.channel_code value", draft.stderr)
        deployable = self.run_validator(contract)
        self.assertEqual(deployable.returncode, 1)

    def test_template_channel_map_declares_the_unmapped_bucket(self) -> None:
        template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        channel = next(m for s in template["sources"] for m in s["mappings"] if m["canonical_field"] == "check.channel_code")
        self.assertEqual(channel["args"]["unmapped_value"], "unmapped")

    def test_model_primary_key_must_reference_a_field(self) -> None:
        model = copy.deepcopy(json.loads(MODEL.read_text(encoding="utf-8")))
        model["entities"]["channel"]["primary_key"] = ["missing_code"]
        model_path = self.write("model.json", model)
        result = self.run_validator(TEMPLATE, "--allow-draft", model=model_path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("primary key column missing_code is not a field", result.stderr)


if __name__ == "__main__":
    unittest.main()
