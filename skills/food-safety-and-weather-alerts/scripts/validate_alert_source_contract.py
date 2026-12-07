#!/usr/bin/env python3
"""Validate an alert-source contract for recalls and weather feeds without dependencies.

A contract records where an alert comes from, how it may be fetched, the rights
basis, and the landing and retention rules. It holds credential references only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


CONTRACT_STATUSES = {"draft", "approved", "retired"}
AGENCIES = {"FDA", "USDA_FSIS", "NWS", "AIRNOW"}
SOURCE_TYPES = {"json_api", "xlsx_export", "html_listing", "manual_feed"}
FETCH_METHODS = {"api_get", "file_download", "manual_review"}
AUTH_METHODS = {"none", "api_key"}
CREDENTIAL_REFERENCE_TYPES = {"secret_scope", "uc_connection"}
RATE_LIMIT_POLICIES = {"documented", "not_public_backoff_on_429"}
CANONICAL_MODELS = {"food_safety_alert_v1", "weather_alert_v1"}
PLACEHOLDER_PREFIXES = ("replace_with", "unresolved")
SLUG_PATTERN = re.compile(r"[a-z][a-z0-9_]{2,62}")
SEMVER_PATTERN = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
CADENCE_PATTERN = re.compile(r"P(?:\d+D|T\d+[HM])")
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
FORBIDDEN_SECRET_KEYS = {
    "api_secret",
    "client_secret",
    "password",
    "access_token",
    "refresh_token",
    "private_key",
    "secret_value",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path, help="Path to a JSON alert-source contract")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow placeholders, unconfirmed terms, and unresolved approvals",
    )
    return parser.parse_args()


def get_path(value: Any, dotted_path: str) -> Any:
    current = value
    for part in dotted_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def iter_items(value: Any, path: str = "$") -> list[tuple[str, str, Any]]:
    """Return (path, key, value) for every object member, recursively."""
    items: list[tuple[str, str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            items.append((child_path, key, child))
            items.extend(iter_items(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(iter_items(child, f"{path}[{index}]"))
    return items


def iter_strings(value: Any) -> list[tuple[str, str]]:
    return [(item_path, item) for item_path, _, item in iter_items(value) if isinstance(item, str)]


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    # Placeholders can sit inside a longer value, e.g. a User-Agent string.
    return normalized.startswith(PLACEHOLDER_PREFIXES) or "replace_with" in normalized


def valid_https_url(value: Any) -> bool:
    if not is_nonempty_string(value):
        return False
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc) and parsed.username is None and parsed.password is None


def valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def positive_int(value: Any, maximum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= maximum


def validate(contract: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract root must be a JSON object"]

    required_paths = [
        "contract_version",
        "status",
        "source.source_slug",
        "source.agency",
        "source.display_name",
        "source.source_type",
        "source.owner",
        "endpoint.base_url",
        "endpoint.documented_at",
        "endpoint.verified_on",
        "endpoint.fetch_method",
        "authorization.method",
        "client_identity.user_agent",
        "rights.terms_uri",
        "collection.cadence",
        "collection.timeout_seconds",
        "collection.max_requests_per_run",
        "collection.rate_limit_policy",
        "normalization.canonical_model",
        "normalization.preserve_raw_payload",
        "landing.raw_table",
        "landing.retention_days",
        "operations.stop_conditions",
    ]
    for path in required_paths:
        value = get_path(contract, path)
        if value is None or value == "":
            errors.append(f"Missing required value: {path}")

    version = get_path(contract, "contract_version")
    if isinstance(version, str) and not SEMVER_PATTERN.fullmatch(version):
        errors.append("contract_version must be semantic version text such as 1.0.0 or 0.1.0-draft")
    if get_path(contract, "status") not in CONTRACT_STATUSES:
        errors.append("status must be draft, approved, or retired")

    slug = get_path(contract, "source.source_slug")
    if isinstance(slug, str) and not SLUG_PATTERN.fullmatch(slug):
        errors.append("source.source_slug must be 3-63 lowercase letters, numbers, or underscores")

    agency = get_path(contract, "source.agency")
    if agency not in AGENCIES:
        errors.append(f"source.agency must be one of: {', '.join(sorted(AGENCIES))}")
    source_type = get_path(contract, "source.source_type")
    if source_type not in SOURCE_TYPES:
        errors.append(f"source.source_type must be one of: {', '.join(sorted(SOURCE_TYPES))}")
    fetch_method = get_path(contract, "endpoint.fetch_method")
    if fetch_method not in FETCH_METHODS:
        errors.append(f"endpoint.fetch_method must be one of: {', '.join(sorted(FETCH_METHODS))}")

    # Coherence between how a source is delivered and how it may be fetched.
    if source_type == "json_api" and fetch_method != "api_get":
        errors.append("json_api sources must use endpoint.fetch_method api_get")
    if source_type == "xlsx_export" and fetch_method != "file_download":
        errors.append("xlsx_export sources must use endpoint.fetch_method file_download")
    if source_type in {"html_listing", "manual_feed"} and fetch_method != "manual_review":
        errors.append(
            "html_listing and manual_feed sources must use endpoint.fetch_method manual_review; "
            "automated scraping needs an approved rights decision outside this contract"
        )

    for path in ("endpoint.base_url", "endpoint.documented_at", "rights.terms_uri"):
        value = get_path(contract, path)
        if isinstance(value, str) and value and not is_placeholder(value) and not valid_https_url(value):
            errors.append(f"{path} must be an HTTPS URL without embedded credentials")

    auth_method = get_path(contract, "authorization.method")
    if auth_method not in AUTH_METHODS:
        errors.append(f"authorization.method must be one of: {', '.join(sorted(AUTH_METHODS))}")
    if auth_method == "api_key":
        reference_type = get_path(contract, "authorization.credential_reference_type")
        if reference_type not in CREDENTIAL_REFERENCE_TYPES:
            errors.append("authorization.credential_reference_type must be secret_scope or uc_connection for api_key")
        if not is_nonempty_string(get_path(contract, "authorization.credential_reference")):
            errors.append("authorization.credential_reference is required for api_key")

    user_agent = get_path(contract, "client_identity.user_agent")
    if agency == "NWS" and not is_nonempty_string(user_agent):
        errors.append("NWS requests require client_identity.user_agent identifying the application")
    if isinstance(user_agent, str) and "@" in user_agent:
        errors.append("client_identity.user_agent must not contain an email address; use a role alias reference")

    cadence = get_path(contract, "collection.cadence")
    if isinstance(cadence, str) and not CADENCE_PATTERN.fullmatch(cadence):
        errors.append("collection.cadence must be an ISO 8601 duration such as PT15M, PT1H, or P1D")
    timeout = get_path(contract, "collection.timeout_seconds")
    if timeout is not None and not positive_int(timeout, 120):
        errors.append("collection.timeout_seconds must be an integer from 1 through 120")
    max_requests = get_path(contract, "collection.max_requests_per_run")
    if max_requests is not None and not positive_int(max_requests, 10000):
        errors.append("collection.max_requests_per_run must be an integer from 1 through 10000")
    rate_policy = get_path(contract, "collection.rate_limit_policy")
    if rate_policy is not None and rate_policy not in RATE_LIMIT_POLICIES:
        errors.append("collection.rate_limit_policy must be documented or not_public_backoff_on_429")

    if get_path(contract, "normalization.preserve_raw_payload") is not True:
        errors.append("normalization.preserve_raw_payload must be true")
    model = get_path(contract, "normalization.canonical_model")
    if model is not None and model not in CANONICAL_MODELS:
        errors.append("normalization.canonical_model must be food_safety_alert_v1 or weather_alert_v1")

    retention = get_path(contract, "landing.retention_days")
    if retention is not None and not positive_int(retention, 3650):
        errors.append("landing.retention_days must be an integer from 1 through 3650")

    ack = get_path(contract, "operations.acknowledgment_target_minutes")
    if ack not in (None, "") and not positive_int(ack, 10080):
        errors.append("operations.acknowledgment_target_minutes must be a positive integer, or null while unresolved")

    for path, key, value in iter_items(contract):
        if key in FORBIDDEN_SECRET_KEYS and value not in (None, "", [], {}):
            errors.append(f"Secret value field is forbidden: {path}")
    for path, value in iter_strings(contract):
        if EMAIL_PATTERN.search(value):
            errors.append(f"Personal contact details are not allowed; use a role reference: {path}")
        if re.search(r"://[^/\s]*@", value):
            errors.append(f"Embedded URL credentials are not allowed: {path}")

    if not allow_draft:
        if get_path(contract, "rights.terms_reviewed_on") in (None, "") or not valid_iso_date(
            get_path(contract, "rights.terms_reviewed_on")
        ):
            errors.append("Deployable contracts require rights.terms_reviewed_on as YYYY-MM-DD")
        if not is_nonempty_string(get_path(contract, "rights.use_confirmed_by")):
            errors.append("Deployable contracts require rights.use_confirmed_by")
        purposes = get_path(contract, "rights.approved_purposes")
        if not isinstance(purposes, list) or not purposes:
            errors.append("Deployable contracts require a non-empty rights.approved_purposes array")
        if not valid_iso_date(get_path(contract, "endpoint.verified_on")):
            errors.append("Deployable contracts require endpoint.verified_on as YYYY-MM-DD")
        if not isinstance(get_path(contract, "operations.stop_conditions"), list) or not get_path(
            contract, "operations.stop_conditions"
        ):
            errors.append("Deployable contracts require a non-empty operations.stop_conditions array")
        if not positive_int(get_path(contract, "operations.acknowledgment_target_minutes"), 10080):
            errors.append("Deployable contracts require operations.acknowledgment_target_minutes as a positive integer")
        if get_path(contract, "status") != "approved":
            errors.append("Deployable contracts must have status approved")
        if not is_nonempty_string(get_path(contract, "approved_by")):
            errors.append("Deployable contracts require approved_by")
        for path, value in iter_strings(contract):
            if is_placeholder(value):
                errors.append(f"Placeholder is not allowed in a deployable contract: {path}")

    return sorted(set(errors))


def main() -> int:
    args = parse_args()
    try:
        contract = json.loads(args.contract.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Contract not found: {args.contract}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors = validate(contract, allow_draft=args.allow_draft)
    if errors:
        print("Alert-source contract is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "deployable"
    print(f"Alert-source contract is valid ({state}): {args.contract}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
