#!/usr/bin/env python3
"""Validate a Voice of Guest taxonomy without external dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


ID_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,62}")
REQUIRED_SENTIMENTS = {"positive", "negative", "neutral", "mixed"}
REQUIRED_SEVERITIES = ["low", "medium", "high", "critical"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("taxonomy", type=Path)
    parser.add_argument("--allow-draft", action="store_true")
    return parser.parse_args()


def valid_id(value: Any) -> bool:
    return isinstance(value, str) and ID_PATTERN.fullmatch(value) is not None


def validate(taxonomy: Any, allow_draft: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(taxonomy, dict):
        return ["Taxonomy root must be a JSON object"]

    version = taxonomy.get("taxonomy_version")
    if not isinstance(version, str) or not version:
        errors.append("taxonomy_version is required")

    topics = taxonomy.get("topics")
    topic_ids: set[str] = set()
    if not isinstance(topics, list) or not topics:
        errors.append("topics must be a non-empty array")
    else:
        for index, topic in enumerate(topics):
            if not isinstance(topic, dict):
                errors.append(f"topics[{index}] must be an object")
                continue
            topic_id = topic.get("topic_id")
            if not valid_id(topic_id):
                errors.append(f"topics[{index}].topic_id must be lowercase snake_case")
            elif topic_id in topic_ids:
                errors.append(f"Duplicate topic_id: {topic_id}")
            else:
                topic_ids.add(topic_id)
            if not isinstance(topic.get("description"), str) or not topic["description"].strip():
                errors.append(f"topics[{index}].description is required")
            subtopics = topic.get("subtopics")
            if not isinstance(subtopics, list):
                errors.append(f"topics[{index}].subtopics must be an array")
            elif len(subtopics) != len(set(subtopics)):
                errors.append(f"topics[{index}].subtopics contains duplicates")
            elif any(not valid_id(subtopic) for subtopic in subtopics):
                errors.append(f"topics[{index}].subtopics must use lowercase snake_case")

    sentiments = taxonomy.get("sentiment_labels")
    if not isinstance(sentiments, list) or set(sentiments) != REQUIRED_SENTIMENTS:
        errors.append("sentiment_labels must contain positive, negative, neutral, and mixed")

    severity_levels = taxonomy.get("severity_levels")
    severity_names: list[str] = []
    if not isinstance(severity_levels, list):
        errors.append("severity_levels must be an array")
    else:
        for index, level in enumerate(severity_levels):
            if not isinstance(level, dict):
                errors.append(f"severity_levels[{index}] must be an object")
                continue
            severity_names.append(level.get("severity"))
            if not isinstance(level.get("description"), str) or not level["description"].strip():
                errors.append(f"severity_levels[{index}].description is required")
        if severity_names != REQUIRED_SEVERITIES:
            errors.append("severity_levels must be ordered low, medium, high, critical")

    rules = taxonomy.get("escalation_rules")
    rule_ids: set[str] = set()
    if not isinstance(rules, list) or not rules:
        errors.append("escalation_rules must be a non-empty array")
    else:
        for index, rule in enumerate(rules):
            if not isinstance(rule, dict):
                errors.append(f"escalation_rules[{index}] must be an object")
                continue
            rule_id = rule.get("rule_id")
            if not valid_id(rule_id):
                errors.append(f"escalation_rules[{index}].rule_id must be lowercase snake_case")
            elif rule_id in rule_ids:
                errors.append(f"Duplicate rule_id: {rule_id}")
            else:
                rule_ids.add(rule_id)
            referenced_topics = rule.get("topic_ids")
            if not isinstance(referenced_topics, list):
                errors.append(f"escalation_rules[{index}].topic_ids must be an array")
            else:
                unknown = sorted(set(referenced_topics) - topic_ids)
                if unknown:
                    errors.append(f"escalation_rules[{index}] references unknown topics: {', '.join(unknown)}")
            if rule.get("minimum_severity") not in REQUIRED_SEVERITIES:
                errors.append(f"escalation_rules[{index}].minimum_severity is invalid")
            if rule.get("action") != "human_review":
                errors.append(f"escalation_rules[{index}].action must be human_review")
            sla = rule.get("review_sla_minutes")
            if not isinstance(sla, int) or isinstance(sla, bool) or sla <= 0:
                errors.append(f"escalation_rules[{index}].review_sla_minutes must be a positive integer")

    statuses = taxonomy.get("closed_loop_statuses")
    if not isinstance(statuses, list) or not statuses or len(statuses) != len(set(statuses)):
        errors.append("closed_loop_statuses must be a non-empty array of unique values")

    if not allow_draft:
        if not taxonomy.get("approved_by"):
            errors.append("approved_by is required for an approved taxonomy")
        if not taxonomy.get("approved_at"):
            errors.append("approved_at is required for an approved taxonomy")
        if isinstance(version, str) and version.endswith("-draft"):
            errors.append("taxonomy_version must not end in -draft for an approved taxonomy")

    return errors


def main() -> int:
    args = parse_args()
    try:
        taxonomy = json.loads(args.taxonomy.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Taxonomy not found: {args.taxonomy}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    errors = validate(taxonomy, args.allow_draft)
    if errors:
        print("Taxonomy is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    state = "draft" if args.allow_draft else "approved"
    print(f"Taxonomy is valid ({state}): {args.taxonomy}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
