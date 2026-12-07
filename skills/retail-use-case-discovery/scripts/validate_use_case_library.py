#!/usr/bin/env python3
"""Validate the retail use-case library without external dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_LIBRARY = SKILL_DIR / "assets" / "use-case-library.json"
REPO_ROOT = Path(__file__).resolve().parents[3]

DOMAINS = {
    "revenue_and_menu",
    "store_ops_and_labor",
    "supply_chain_and_food_safety",
    "guest_and_marketing",
    "franchise",
    "fuel_and_cstore",
    "compliance",
    "platform",
}
SEGMENTS = {"qsr", "c-store"}
STATUSES = {"implemented", "planned"}
ID_PATTERN = re.compile(r"[a-z][a-z0-9_]{2,62}")
SKILL_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
REQUIRED_TEXT = ("title", "problem_statement", "risk_notes")
REQUIRED_LISTS = ("kpis", "data_domains", "databricks_capabilities")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, nargs="?", default=DEFAULT_LIBRARY)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    return parser.parse_args()


def find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if nxt not in state:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for node in graph:
        if node not in state:
            found = visit(node)
            if found:
                return found
    return None


def check_skill_reference(
    name: Any,
    status: str | None,
    repo_root: Path,
    catalog_skills: set[str],
    path: str,
    errors: list[str],
) -> None:
    if not isinstance(name, str) or not SKILL_PATTERN.fullmatch(name):
        errors.append(f"{path} must be a lowercase hyphenated skill name")
        return
    if status == "implemented":
        if not (repo_root / "skills" / name / "SKILL.md").is_file():
            errors.append(f"{path}: implemented skill '{name}' has no skills/{name}/SKILL.md")
    elif status == "planned":
        if name not in catalog_skills:
            errors.append(f"{path}: planned skill '{name}' is not listed in the use-case library")
    elif status is None:
        implemented = (repo_root / "skills" / name / "SKILL.md").is_file()
        if not implemented and name not in catalog_skills:
            errors.append(f"{path}: '{name}' is neither implemented nor listed in the use-case library")
    else:
        errors.append(f"{path}.status must be one of {sorted(STATUSES)}")


def validate(library: Any, repo_root: Path) -> list[str]:
    """Validate the use-case library and its skill references."""
    errors: list[str] = []
    if not isinstance(library, dict):
        return ["Library root must be a JSON object"]
    if not isinstance(library.get("library_version"), str) or not library["library_version"]:
        errors.append("library_version is required")

    use_cases = library.get("use_cases")
    if not isinstance(use_cases, list) or not use_cases:
        return errors + ["use_cases must be a non-empty array"]

    catalog_skills = {
        item.get("catalog_skill")
        for item in use_cases
        if isinstance(item, dict) and isinstance(item.get("catalog_skill"), str)
    }
    ids: list[str] = []
    graph: dict[str, list[str]] = {}

    for index, item in enumerate(use_cases):
        path = f"use_cases[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{path} must be an object")
            continue

        use_case_id = item.get("id")
        if not isinstance(use_case_id, str) or not ID_PATTERN.fullmatch(use_case_id):
            errors.append(f"{path}.id must be lowercase snake_case, 3-63 characters")
            continue
        if use_case_id in ids:
            errors.append(f"Duplicate use case id: {use_case_id}")
        ids.append(use_case_id)
        path = f"use_cases[{use_case_id}]"

        for key in REQUIRED_TEXT:
            if not isinstance(item.get(key), str) or not item[key].strip():
                errors.append(f"{path}.{key} is required")
        for key in REQUIRED_LISTS:
            values = item.get(key)
            if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
                errors.append(f"{path}.{key} must be a non-empty array of strings")

        if item.get("domain") not in DOMAINS:
            errors.append(f"{path}.domain must be one of {sorted(DOMAINS)}")

        segments = item.get("segments")
        if not isinstance(segments, list) or not segments or not set(segments) <= SEGMENTS:
            errors.append(f"{path}.segments must be a non-empty subset of {sorted(SEGMENTS)}")
        elif len(segments) != len(set(segments)):
            errors.append(f"{path}.segments contains duplicates")

        if not isinstance(item.get("is_foundation"), bool):
            errors.append(f"{path}.is_foundation must be true or false")

        anchor = item.get("public_anchor")
        if anchor is not None and (not isinstance(anchor, str) or not anchor.strip()):
            errors.append(f"{path}.public_anchor must be null or a non-empty string")

        catalog_skill = item.get("catalog_skill")
        if catalog_skill is not None:
            check_skill_reference(catalog_skill, None, repo_root, catalog_skills, f"{path}.catalog_skill", errors)

        dependencies = item.get("foundation_dependencies")
        if not isinstance(dependencies, list):
            errors.append(f"{path}.foundation_dependencies must be an array")
        else:
            for dep_index, dep in enumerate(dependencies):
                dep_path = f"{path}.foundation_dependencies[{dep_index}]"
                if not isinstance(dep, dict):
                    errors.append(f"{dep_path} must be an object")
                    continue
                check_skill_reference(dep.get("skill"), dep.get("status"), repo_root, catalog_skills, dep_path, errors)

        related = item.get("depends_on_use_cases")
        if not isinstance(related, list) or not all(isinstance(v, str) for v in related):
            errors.append(f"{path}.depends_on_use_cases must be an array of use case ids")
            related = []
        graph[use_case_id] = related

    for use_case_id, related in graph.items():
        for target in related:
            if target not in ids:
                errors.append(f"use_cases[{use_case_id}].depends_on_use_cases references unknown id: {target}")
            if target == use_case_id:
                errors.append(f"use_cases[{use_case_id}] depends on itself")

    cycle = find_cycle({k: [v for v in vs if v in graph] for k, vs in graph.items()})
    if cycle:
        errors.append("Dependency cycle: " + " -> ".join(cycle))
    return errors


def main() -> int:
    args = parse_args()
    try:
        library = json.loads(args.library.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Library not found: {args.library}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors = validate(library, args.repo_root)
    if errors:
        print("Use case library is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    count = len(library["use_cases"])
    print(f"Use case library is valid: {count} use cases ({args.library})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
