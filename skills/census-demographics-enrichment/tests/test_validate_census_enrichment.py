from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_census_enrichment.py"
CATALOG = SKILL_DIR / "assets" / "variable-catalog.json"
TEMPLATE = SKILL_DIR / "assets" / "enrichment-request.template.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class ValidateCensusEnrichmentTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write(self, name: str, document: dict) -> Path:
        path = self.tmp / name
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def run_validator(self, path: Path, *args: str, catalog: Path | None = None) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, str(VALIDATOR), str(path), *args]
        if catalog is not None:
            command += ["--catalog", str(catalog)]
        return subprocess.run(command, check=False, capture_output=True, text=True)

    # Catalog checks

    def test_catalog_is_valid_draft(self) -> None:
        result = self.run_validator(CATALOG, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_draft_catalog_is_not_deployable(self) -> None:
        result = self.run_validator(CATALOG)
        self.assertEqual(result.returncode, 1)
        self.assertIn("catalog_status must be approved", result.stderr)

    def test_unlisted_sentinel_is_rejected(self) -> None:
        catalog = load(CATALOG)
        catalog["sentinel_values"] = [s for s in catalog["sentinel_values"] if s["value"] != -555555555]
        path = self.write("catalog.json", catalog)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("sentinel_values is missing", result.stderr)

    def test_malformed_variable_id_is_rejected(self) -> None:
        catalog = load(CATALOG)
        catalog["metrics"][0]["variables"] = ["B01003_1E"]
        path = self.write("catalog.json", catalog)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid ACS estimate ID", result.stderr)

    def test_sum_metric_must_use_root_sum_squares(self) -> None:
        catalog = load(CATALOG)
        target = next(m for m in catalog["metrics"] if m["metric_id"] == "population_under_18")
        target["moe_method"] = "direct"
        path = self.write("catalog.json", catalog)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("root_sum_squares", result.stderr)

    def test_median_cannot_be_summed(self) -> None:
        catalog = load(CATALOG)
        target = next(m for m in catalog["metrics"] if m["metric_id"] == "median_household_income")
        target["aggregation"] = "additive"
        path = self.write("catalog.json", catalog)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("must be not_additive", result.stderr)

    def test_unlabelled_variable_is_rejected(self) -> None:
        catalog = load(CATALOG)
        target = next(m for m in catalog["metrics"] if m["metric_id"] == "total_population")
        target["variable_labels_2024"] = {}
        path = self.write("catalog.json", catalog)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("has no 2024 label recorded", result.stderr)

    # Contract checks

    def test_template_is_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_deployable(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("terms_acknowledged", result.stderr)
        self.assertIn("workspace_writes_approved", result.stderr)
        self.assertIn("Placeholder value", result.stderr)

    def test_inline_api_key_is_rejected(self) -> None:
        contract = load(TEMPLATE)
        contract["rights_and_terms"]["census_api_key"] = "do-not-store-this"
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Secret value field is forbidden", result.stderr)

    def test_secret_shaped_string_is_rejected(self) -> None:
        contract = load(TEMPLATE)
        contract["source_governance"]["notes"] = "url key=" + "a1b2c3d4e5" * 4
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Secret-shaped value", result.stderr)

    def test_unknown_metric_is_rejected(self) -> None:
        contract = load(TEMPLATE)
        contract["variables"]["metric_ids"] = ["invented_metric"]
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown metric", result.stderr)

    def test_h3_resolution_out_of_range_is_rejected(self) -> None:
        contract = load(TEMPLATE)
        contract["location_join"]["h3_resolution"] = 16
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("h3_resolution", result.stderr)

    def test_individual_inference_must_be_prohibited(self) -> None:
        contract = load(TEMPLATE)
        contract["rights_and_terms"]["individual_inference_prohibited"] = False
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("individual_inference_prohibited", result.stderr)

    def test_usps_zip_requires_approved_crosswalk(self) -> None:
        contract = load(TEMPLATE)
        contract["geography"]["zip_definition"] = "usps_zip"
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("usps_zip requires", result.stderr)

    def acs1_contract(self, levels: list[str], checked: bool = True, evidence: str = "synthetic-pop-check-2026-12-04") -> Path:
        contract = load(TEMPLATE)
        contract["vintage_policy"]["dataset"] = "acs1"
        contract["vintage_policy"]["population_threshold_checked"] = checked
        contract["vintage_policy"]["population_threshold_evidence"] = evidence
        contract["geography"]["levels"] = levels
        return self.write("contract.json", contract)

    def test_one_year_requires_population_check(self) -> None:
        contract = load(TEMPLATE)
        contract["vintage_policy"]["dataset"] = "acs1"
        contract["geography"]["levels"] = ["county"]
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("65,000", result.stderr)

    def test_one_year_county_with_checked_population_and_evidence_is_valid_draft(self) -> None:
        path = self.acs1_contract(["county"])
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_one_year_tract_is_rejected_even_when_population_is_checked(self) -> None:
        path = self.acs1_contract(["tract"], checked=True)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("acs1 is not published for tract", result.stderr)

    def test_one_year_block_group_is_rejected_even_when_population_is_checked(self) -> None:
        path = self.acs1_contract(["block_group"], checked=True)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("acs1 is not published for block_group", result.stderr)

    def test_one_year_zcta_is_rejected_even_when_population_is_checked(self) -> None:
        path = self.acs1_contract(["zcta"], checked=True)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("acs1 is not published for zcta", result.stderr)

    def test_one_year_mixed_levels_are_rejected_when_any_small_level_present(self) -> None:
        path = self.acs1_contract(["county", "tract"], checked=True)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("acs1 is not published for tract", result.stderr)

    def test_one_year_county_requires_population_evidence_not_just_a_flag(self) -> None:
        path = self.acs1_contract(["county"], checked=True, evidence="")
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("population_threshold_evidence", result.stderr)

    def test_one_year_county_without_checked_population_is_rejected(self) -> None:
        path = self.acs1_contract(["county"], checked=False)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("65,000", result.stderr)

    def test_unknown_geography_level_is_rejected(self) -> None:
        contract = load(TEMPLATE)
        contract["geography"]["levels"] = ["county", "place"]
        path = self.write("contract.json", contract)
        result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("geography.levels must be among", result.stderr)

    def test_fully_approved_contract_and_catalog_are_deployable(self) -> None:
        catalog = load(CATALOG)
        catalog["catalog_status"] = "approved"
        catalog["decision_required"] = []
        catalog["reliability_policy"]["status"] = "approved"
        for metric in catalog["metrics"]:
            if metric["dataset"] != "acs5":
                metric["universe_status"] = "verified_2024_table_shell"
        catalog_path = self.write("catalog.json", catalog)

        contract = load(TEMPLATE)
        contract = copy.deepcopy(contract)
        contract["request"]["owner"] = "data_platform"
        contract["request"]["request_id"] = "synthetic-request-001"
        contract["rights_and_terms"]["census_api_key_reference"]["reference"] = "census/api-key-reference"
        contract["rights_and_terms"]["terms_acknowledged"] = True
        contract["geography"]["zcta_vintage"] = "2020"
        contract["source_governance"]["external_ingestion_contract_ref"] = "synthetic-contract-ref-001"
        contract["location_join"].update({
            "input_table": "synthetic.sites.candidate_locations",
            "latitude_column": "lat",
            "longitude_column": "lon",
            "approximation_disclosed": True,
        })
        contract["outputs"].update({
            "bronze_table": "synthetic.census.acs_raw",
            "silver_table": "synthetic.census.acs_metric_geography",
            "gold_table": "synthetic.census.trade_area_demographics",
        })
        contract["variables"]["reliability_cv_max_percent"] = 12
        contract["variables"]["reliability_thresholds_approved"] = True
        contract["privacy"]["min_group_size_policy"] = "approved_minimum_sample_rule"
        contract["approvals"]["workspace_writes_approved"] = True
        contract["approvals"]["approval_owner"] = "data_platform"
        contract_path = self.write("contract.json", contract)

        result = self.run_validator(contract_path, catalog=catalog_path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("deployable", result.stdout)


if __name__ == "__main__":
    unittest.main()
