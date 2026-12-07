#!/usr/bin/env python3
"""Validate a Census enrichment variable catalog or request contract without dependencies.

Usage:
  validate_census_enrichment.py PATH [--allow-draft] [--catalog CATALOG]

PATH may be a variable catalog (top-level "metrics") or a request contract
(top-level "request"). A contract is checked against the catalog it references.
Without --allow-draft, the file must be deployable: approved catalog, no open
decisions, acknowledged Census terms, and approved workspace writes.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = SKILL_DIR / "assets" / "variable-catalog.json"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from census_moe import SENTINELS  # noqa: E402

KINDS = {"count", "share", "median", "mean", "index"}
METHODS = {"direct", "sum", "proportion", "ratio"}
MOE_METHODS = {"direct", "root_sum_squares", "proportion", "ratio", "none"}
AGGREGATIONS = {"additive", "weighted_ratio_not_recomputed", "not_additive"}
PURPOSES = {"trade_area_scoring", "site_selection", "store_similarity", "franchise_benchmark", "context_only"}
DATASETS = {"acs5", "acs1"}
ZIP_DEFINITIONS = {"zcta", "usps_zip"}
ALLOCATIONS = {"area_weighted", "population_weighted", "none"}
GEOGRAPHY_LEVELS = {"zcta", "tract", "block_group", "county"}
# ACS 1-year is not published for these levels (sources-and-geography.md), whatever the population check says.
ACS1_UNPUBLISHED_LEVELS = {"zcta", "tract", "block_group"}
REFERENCE_TYPES = {"secret_scope", "uc_connection", "external_secret_manager"}
ACS_ID = re.compile(r"^[A-Z][0-9]{5}_[0-9]{3}E$")
DECENNIAL_ID = re.compile(r"^[A-Z][0-9]+_[0-9]{3}N$")
METRIC_ID = re.compile(r"^[a-z][a-z0-9_]{2,62}$")
CENSUS_KEY_SHAPE = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")
FORBIDDEN_SECRET_KEYS = {"api_key", "census_api_key", "key", "api_secret", "client_secret",
                         "password", "access_token", "refresh_token", "private_key", "secret_value"}
REQUIRED_SENTINELS = {-666666666, -999999999, -888888888, -222222222, -333333333, -555555555}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="Variable catalog or request contract JSON")
    parser.add_argument("--allow-draft", action="store_true",
                        help="Allow unresolved decisions, draft catalog status, and unacknowledged terms")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG,
                        help="Catalog used to resolve metric IDs in a contract")
    return parser.parse_args()


def walk(value: Any, path: str = "$") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            items.append((child_path, child))
            items.extend(walk(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(walk(child, f"{path}[{index}]"))
    return items


def get_path(value: Any, dotted: str) -> Any:
    current = value
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def validate_sentinels(catalog: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    seen = {entry.get("value") for entry in catalog.get("sentinel_values", []) if isinstance(entry, dict)}
    missing = REQUIRED_SENTINELS - seen
    if missing:
        errors.append(f"sentinel_values is missing: {sorted(missing)}")
    for entry in catalog.get("sentinel_values", []):
        if not isinstance(entry, dict) or not entry.get("treatment") or not entry.get("meaning"):
            errors.append("each sentinel_values entry needs meaning and treatment")
        elif entry.get("value") in SENTINELS and entry.get("annotation") != SENTINELS[entry["value"]]["annotation"]:
            errors.append(f"sentinel {entry.get('value')} annotation disagrees with census_moe.SENTINELS")
    return errors


def validate_metric(metric: dict[str, Any], index: int) -> list[str]:
    errors: list[str] = []
    where = f"metrics[{index}]"
    metric_id = metric.get("metric_id", "")
    if not isinstance(metric_id, str) or not METRIC_ID.match(metric_id):
        errors.append(f"{where}.metric_id must be lowercase snake_case")
        return errors
    where = f"metric {metric_id}"

    kind = metric.get("kind")
    method = metric.get("method")
    moe_method = metric.get("moe_method")
    aggregation = metric.get("aggregation")
    if kind not in KINDS:
        errors.append(f"{where}: kind must be one of {sorted(KINDS)}")
    if method not in METHODS:
        errors.append(f"{where}: method must be one of {sorted(METHODS)}")
    if moe_method not in MOE_METHODS:
        errors.append(f"{where}: moe_method must be one of {sorted(MOE_METHODS)}")
    if aggregation not in AGGREGATIONS:
        errors.append(f"{where}: aggregation must be one of {sorted(AGGREGATIONS)}")
    if not metric.get("universe") or "UNKNOWN" in str(metric.get("universe")):
        errors.append(f"{where}: universe is required")
    if not metric.get("use_cases"):
        errors.append(f"{where}: use_cases is required")

    variables = metric.get("variables") or []
    numerator = metric.get("numerator") or []
    denominator = metric.get("denominator") or []
    if method == "direct" and len(variables) != 1:
        errors.append(f"{where}: direct method needs exactly one variable")
    if method == "sum" and len(variables) < 2:
        errors.append(f"{where}: sum method needs at least two variables")
    if method in {"proportion", "ratio"} and (not numerator or not denominator):
        errors.append(f"{where}: {method} method needs numerator and denominator")

    if method == "proportion" and moe_method != "proportion":
        errors.append(f"{where}: proportion method must use moe_method proportion")
    if method == "ratio" and moe_method != "ratio":
        errors.append(f"{where}: ratio method must use moe_method ratio")
    if method == "sum" and moe_method != "root_sum_squares":
        errors.append(f"{where}: sum method must use moe_method root_sum_squares")
    if kind in {"median", "mean", "index"} and aggregation != "not_additive":
        errors.append(f"{where}: {kind} metrics must be not_additive")
    if kind in {"median", "index"} and moe_method not in {"direct", "none"}:
        errors.append(f"{where}: {kind} MOE must be the published direct MOE, not derived")

    dataset = metric.get("dataset")
    if dataset == "acs5":
        for vid in variables + numerator + denominator:
            if not isinstance(vid, str) or not ACS_ID.match(vid):
                errors.append(f"{where}: invalid ACS estimate ID {vid!r}")
        labels = metric.get("variable_labels_2024", {})
        for vid in variables + numerator + denominator:
            if vid not in labels:
                errors.append(f"{where}: {vid} has no 2024 label recorded")
        if not metric.get("verified_vintages"):
            errors.append(f"{where}: verified_vintages is required")
    elif dataset == "decennial_2020_pl":
        for vid in variables:
            if not DECENNIAL_ID.match(vid):
                errors.append(f"{where}: invalid decennial ID {vid!r}")
        if moe_method != "none":
            errors.append(f"{where}: decennial counts have no sample MOE; moe_method must be none")
    else:
        errors.append(f"{where}: dataset must be one of acs5 or decennial_2020_pl")

    description = str(metric.get("description", "")).lower()
    if "dollar" in description and not metric.get("dollar_basis"):
        errors.append(f"{where}: dollar metric needs dollar_basis")
    if not metric.get("geographies"):
        errors.append(f"{where}: geographies is required")
    return errors


def validate_catalog(catalog: Any, allow_draft: bool) -> list[str]:
    if not isinstance(catalog, dict):
        return ["Catalog root must be a JSON object"]
    errors: list[str] = []
    if not catalog.get("catalog_version"):
        errors.append("catalog_version is required")
    ref = catalog.get("reference_vintage") or {}
    if not isinstance(ref.get("year"), int) or ref.get("year") < 2009:
        errors.append("reference_vintage.year must be an integer year of 2009 or later")

    metrics = catalog.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        return errors + ["metrics must be a non-empty array"]
    ids = [m.get("metric_id") for m in metrics if isinstance(m, dict)]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        errors.append(f"duplicate metric_id values: {duplicates}")
    for index, metric in enumerate(metrics):
        if not isinstance(metric, dict):
            errors.append(f"metrics[{index}] must be an object")
            continue
        errors.extend(validate_metric(metric, index))
    errors.extend(validate_sentinels(catalog))

    policy = catalog.get("reliability_policy") or {}
    if not policy.get("cv_formula"):
        errors.append("reliability_policy.cv_formula is required")

    if not allow_draft:
        if catalog.get("catalog_status") != "approved":
            errors.append("catalog_status must be approved for a deployable catalog")
        if catalog.get("decision_required"):
            errors.append("decision_required must be empty for a deployable catalog")
        if policy.get("status") != "approved":
            errors.append("reliability_policy.status must be approved for a deployable catalog")
        for m in metrics:
            if isinstance(m, dict) and m.get("universe_status") not in (None, "verified_2024_table_shell"):
                errors.append(f"metric {m.get('metric_id')}: universe must be verified before deployment")
    return errors


def validate_contract(contract: Any, catalog: dict[str, Any], allow_draft: bool) -> list[str]:
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]
    errors: list[str] = []

    for path, value in walk(contract):
        key = path.rsplit(".", 1)[-1]
        if key in FORBIDDEN_SECRET_KEYS and value not in (None, "", [], {}):
            errors.append(f"Secret value field is forbidden: {path}")
        if isinstance(value, str) and CENSUS_KEY_SHAPE.search(value):
            errors.append(f"Secret-shaped value (40 hex characters) found at {path}")

    required = ["contract_version", "request.purpose", "request.owner", "rights_and_terms.census_api_key_reference.reference_type",
                "rights_and_terms.census_api_key_reference.reference", "vintage_policy.dataset", "vintage_policy.vintage_year",
                "geography.levels", "geography.zip_definition", "variables.metric_ids", "location_join.h3_resolution",
                "location_join.allocation", "privacy.classification"]
    for dotted in required:
        value = get_path(contract, dotted)
        if value is None or value == "" or value == []:
            errors.append(f"Missing required value: {dotted}")

    if get_path(contract, "request.purpose") not in PURPOSES:
        errors.append(f"request.purpose must be one of {sorted(PURPOSES)}")
    if get_path(contract, "rights_and_terms.census_api_key_reference.reference_type") not in REFERENCE_TYPES:
        errors.append(f"rights_and_terms.census_api_key_reference.reference_type must be one of {sorted(REFERENCE_TYPES)}")
    if get_path(contract, "vintage_policy.dataset") not in DATASETS:
        errors.append("vintage_policy.dataset must be acs5 or acs1")
    if get_path(contract, "geography.zip_definition") not in ZIP_DEFINITIONS:
        errors.append("geography.zip_definition must be zcta or usps_zip")
    if get_path(contract, "location_join.allocation") not in ALLOCATIONS:
        errors.append(f"location_join.allocation must be one of {sorted(ALLOCATIONS)}")

    year = get_path(contract, "vintage_policy.vintage_year")
    if year is not None and (not isinstance(year, int) or isinstance(year, bool) or year < 2009):
        errors.append("vintage_policy.vintage_year must be an integer of 2009 or later")
    levels = get_path(contract, "geography.levels")
    if isinstance(levels, list):
        bad_levels = [level for level in levels if level not in GEOGRAPHY_LEVELS]
        if bad_levels:
            errors.append(f"geography.levels must be among {sorted(GEOGRAPHY_LEVELS)}; got {bad_levels}")
    if get_path(contract, "vintage_policy.dataset") == "acs1":
        if isinstance(levels, list):
            unpublished = sorted(set(levels) & ACS1_UNPUBLISHED_LEVELS)
            if unpublished:
                errors.append(
                    f"acs1 is not published for {', '.join(unpublished)}; use acs5 for those levels. "
                    "The population threshold does not override this"
                )
        if get_path(contract, "vintage_policy.population_threshold_checked") is not True:
            errors.append("acs1 requires vintage_policy.population_threshold_checked (areas of 65,000+ population)")
        evidence = get_path(contract, "vintage_policy.population_threshold_evidence")
        if not isinstance(evidence, str) or not evidence.strip() or evidence.strip().lower().startswith("replace_with"):
            errors.append("acs1 requires vintage_policy.population_threshold_evidence: the table and date of the population figure checked")

    h3 = get_path(contract, "location_join.h3_resolution")
    if h3 is not None and (not isinstance(h3, int) or isinstance(h3, bool) or not 0 <= h3 <= 15):
        errors.append("location_join.h3_resolution must be an integer from 0 to 15")
    k_ring = get_path(contract, "location_join.k_ring")
    if k_ring is not None and (not isinstance(k_ring, int) or isinstance(k_ring, bool) or not 0 <= k_ring <= 10):
        errors.append("location_join.k_ring must be an integer from 0 to 10")

    # Metric IDs must exist in the catalog.
    known = {m.get("metric_id") for m in catalog.get("metrics", []) if isinstance(m, dict)}
    for metric_id in get_path(contract, "variables.metric_ids") or []:
        if metric_id not in known:
            errors.append(f"variables.metric_ids references unknown metric: {metric_id}")

    # Census terms and use restrictions.
    if get_path(contract, "rights_and_terms.individual_inference_prohibited") is not True:
        errors.append("rights_and_terms.individual_inference_prohibited must be true")
    if get_path(contract, "rights_and_terms.decision_use_scope") != "aggregate_area_only":
        errors.append("rights_and_terms.decision_use_scope must be aggregate_area_only")
    crosswalk = get_path(contract, "geography.zip_to_tract_crosswalk") or {}
    if crosswalk.get("enabled") is True:
        if crosswalk.get("access_decision") != "approved" or crosswalk.get("terms_verified") is not True:
            errors.append("zip_to_tract_crosswalk requires an approved access_decision and terms_verified true")
    if get_path(contract, "geography.zip_definition") == "usps_zip" and crosswalk.get("enabled") is not True:
        errors.append("usps_zip requires an enabled, approved zip_to_tract_crosswalk")

    if not allow_draft:
        if get_path(contract, "location_join.approximation_disclosed") is not True:
            errors.append("location_join.approximation_disclosed must be true for a deployable contract")
        if get_path(contract, "rights_and_terms.terms_acknowledged") is not True:
            errors.append("rights_and_terms.terms_acknowledged must be true for a deployable contract")
        if get_path(contract, "approvals.workspace_writes_approved") is not True:
            errors.append("approvals.workspace_writes_approved must be true for a deployable contract")
        if get_path(contract, "variables.reliability_cv_max_percent") is None:
            errors.append("variables.reliability_cv_max_percent must be set for a deployable contract")
        if get_path(contract, "variables.reliability_thresholds_approved") is not True:
            errors.append("variables.reliability_thresholds_approved must be true for a deployable contract")
        if get_path(contract, "privacy.min_group_size_policy") in (None, "", "decision_required"):
            errors.append("privacy.min_group_size_policy must be decided for a deployable contract")
        if catalog.get("catalog_status") != "approved":
            errors.append("the referenced catalog must be approved for a deployable contract")
        for path, value in walk(contract):
            if path.endswith(".decision_required") and value is True:
                errors.append(f"Unresolved decision: {path}")
            if isinstance(value, str) and value.strip().lower().startswith("replace_with"):
                errors.append(f"Placeholder value: {path}")
    return errors


def main() -> int:
    args = parse_args()
    try:
        document = json.loads(args.path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"File not found: {args.path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    if isinstance(document, dict) and "metrics" in document:
        errors = validate_catalog(document, allow_draft=args.allow_draft)
        kind = "variable catalog"
    elif isinstance(document, dict) and "request" in document:
        try:
            catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError) as error:
            print(f"Catalog unreadable: {error}", file=sys.stderr)
            return 2
        catalog_errors = validate_catalog(catalog, allow_draft=True)
        errors = catalog_errors + validate_contract(document, catalog, allow_draft=args.allow_draft)
        kind = "request contract"
    else:
        print("Document must contain either a top-level 'metrics' array or a 'request' object", file=sys.stderr)
        return 1

    if errors:
        print(f"Census enrichment {kind} is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    print(f"Census enrichment {kind} is valid ({state}): {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
