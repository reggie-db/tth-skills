#!/usr/bin/env python3
"""Validate a Genie serialized-space v2 definition without dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_SOURCES = 30
MAX_STRING_LENGTH = 25_000
MAX_SERIALIZED_BYTES = 3_500_000
RELATIONSHIP_TAGS = {
    "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--",
    "--rt=FROM_RELATIONSHIP_TYPE_ONE_TO_MANY--",
    "--rt=FROM_RELATIONSHIP_TYPE_ONE_TO_ONE--",
    "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_MANY--",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("definition", type=Path, help="Serialized definition or API payload JSON")
    return parser.parse_args()


def iter_strings(value: Any, path: str = "$") -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from iter_strings(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from iter_strings(child, f"{path}[{index}]")


def require_string_array(
    item: dict[str, Any], key: str, path: str, errors: list[str], *, allow_empty: bool = False
) -> None:
    value = item.get(key)
    if not isinstance(value, list) or (not allow_empty and not value):
        errors.append(f"{path}.{key} must be {'an' if allow_empty else 'a non-empty'} array of strings")
        return
    if not all(isinstance(entry, str) for entry in value):
        errors.append(f"{path}.{key} must contain only strings")


def validate_ids(
    items: Any,
    path: str,
    namespace: set[str],
    errors: list[str],
) -> list[dict[str, Any]]:
    if items is None:
        return []
    if not isinstance(items, list):
        errors.append(f"{path} must be an array")
        return []
    objects: list[dict[str, Any]] = []
    ids: list[str] = []
    for index, item in enumerate(items):
        item_path = f"{path}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_path} must be an object")
            continue
        objects.append(item)
        item_id = item.get("id")
        if not isinstance(item_id, str) or not ID_PATTERN.fullmatch(item_id):
            errors.append(f"{item_path}.id must be 32 lowercase hexadecimal characters")
            continue
        ids.append(item_id)
        if item_id in namespace:
            errors.append(f"Duplicate ID in its namespace: {item_id}")
        namespace.add(item_id)
    if ids != sorted(ids):
        errors.append(f"{path} must be sorted by id")
    return objects


def validate_sources(data_sources: Any, errors: list[str]) -> None:
    if not isinstance(data_sources, dict):
        errors.append("$.data_sources must be an object")
        return
    total_sources = 0
    for source_key in ("tables", "metric_views"):
        sources = data_sources.get(source_key, [])
        path = f"$.data_sources.{source_key}"
        if not isinstance(sources, list):
            errors.append(f"{path} must be an array")
            continue
        total_sources += len(sources)
        identifiers: list[str] = []
        for index, source in enumerate(sources):
            source_path = f"{path}[{index}]"
            if not isinstance(source, dict):
                errors.append(f"{source_path} must be an object")
                continue
            identifier = source.get("identifier")
            if not isinstance(identifier, str) or len(identifier.split(".")) < 3:
                errors.append(f"{source_path}.identifier must be a fully qualified identifier")
            else:
                identifiers.append(identifier)
            configs = source.get("column_configs", [])
            if not isinstance(configs, list):
                errors.append(f"{source_path}.column_configs must be an array")
                continue
            names: list[str] = []
            for config_index, config in enumerate(configs):
                config_path = f"{source_path}.column_configs[{config_index}]"
                if not isinstance(config, dict):
                    errors.append(f"{config_path} must be an object")
                    continue
                name = config.get("column_name")
                if not isinstance(name, str) or not name:
                    errors.append(f"{config_path}.column_name is required")
                else:
                    names.append(name)
                for key in ("description", "synonyms"):
                    if key in config:
                        require_string_array(config, key, config_path, errors)
            if names != sorted(names):
                errors.append(f"{source_path}.column_configs must be sorted by column_name")
            if len(names) != len(set(names)):
                errors.append(f"{source_path}.column_configs contains duplicate column_name values")
        if identifiers != sorted(identifiers):
            errors.append(f"{path} must be sorted by identifier")
        if len(identifiers) != len(set(identifiers)):
            errors.append(f"{path} contains duplicate identifiers")
    if total_sources == 0:
        errors.append("At least one table or metric view is required")
    if total_sources > MAX_SOURCES:
        errors.append(f"Source count exceeds {MAX_SOURCES}: {total_sources}")


def validate(definition: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(definition, dict):
        return ["Definition root must be a JSON object"]
    if definition.get("version") != 2:
        errors.append("$.version must equal 2")

    validate_sources(definition.get("data_sources"), errors)
    question_ids: set[str] = set()
    instruction_ids: set[str] = set()

    config = definition.get("config", {})
    if not isinstance(config, dict):
        errors.append("$.config must be an object")
        config = {}
    samples = validate_ids(config.get("sample_questions"), "$.config.sample_questions", question_ids, errors)
    for index, item in enumerate(samples):
        require_string_array(item, "question", f"$.config.sample_questions[{index}]", errors)

    instructions = definition.get("instructions", {})
    if not isinstance(instructions, dict):
        errors.append("$.instructions must be an object")
        instructions = {}

    text_items = validate_ids(
        instructions.get("text_instructions"),
        "$.instructions.text_instructions",
        instruction_ids,
        errors,
    )
    if len(text_items) > 1:
        errors.append("$.instructions.text_instructions may contain at most one item")
    for index, item in enumerate(text_items):
        require_string_array(item, "content", f"$.instructions.text_instructions[{index}]", errors)

    examples = validate_ids(
        instructions.get("example_question_sqls"),
        "$.instructions.example_question_sqls",
        instruction_ids,
        errors,
    )
    for index, item in enumerate(examples):
        path = f"$.instructions.example_question_sqls[{index}]"
        require_string_array(item, "question", path, errors)
        require_string_array(item, "sql", path, errors)
        if "usage_guidance" in item:
            require_string_array(item, "usage_guidance", path, errors)

    joins = validate_ids(
        instructions.get("join_specs"),
        "$.instructions.join_specs",
        instruction_ids,
        errors,
    )
    for index, item in enumerate(joins):
        path = f"$.instructions.join_specs[{index}]"
        sql = item.get("sql")
        if not isinstance(sql, list) or len(sql) != 2 or not all(isinstance(v, str) for v in sql):
            errors.append(f"{path}.sql must contain a join condition and relationship tag")
        elif sql[1] not in RELATIONSHIP_TAGS:
            errors.append(f"{path}.sql[1] is not a supported relationship tag")
        for side in ("left", "right"):
            value = item.get(side)
            if not isinstance(value, dict) or not value.get("identifier") or not value.get("alias"):
                errors.append(f"{path}.{side} requires identifier and alias")

    snippets = instructions.get("sql_snippets", {})
    if not isinstance(snippets, dict):
        errors.append("$.instructions.sql_snippets must be an object")
        snippets = {}
    for snippet_type in ("measures", "filters", "expressions"):
        items = validate_ids(
            snippets.get(snippet_type),
            f"$.instructions.sql_snippets.{snippet_type}",
            instruction_ids,
            errors,
        )
        for index, item in enumerate(items):
            path = f"$.instructions.sql_snippets.{snippet_type}[{index}]"
            require_string_array(item, "sql", path, errors)
            if "synonyms" in item:
                require_string_array(item, "synonyms", path, errors)

    benchmarks = definition.get("benchmarks", {})
    if not isinstance(benchmarks, dict):
        errors.append("$.benchmarks must be an object")
        benchmarks = {}
    benchmark_items = validate_ids(
        benchmarks.get("questions"),
        "$.benchmarks.questions",
        question_ids,
        errors,
    )
    for index, item in enumerate(benchmark_items):
        path = f"$.benchmarks.questions[{index}]"
        require_string_array(item, "question", path, errors)
        answers = item.get("answer")
        if not isinstance(answers, list) or not answers:
            errors.append(f"{path}.answer must be a non-empty array")
            continue
        has_sql_content = False
        for answer_index, answer in enumerate(answers):
            answer_path = f"{path}.answer[{answer_index}]"
            if not isinstance(answer, dict):
                errors.append(f"{answer_path} must be an object")
                continue
            if answer.get("format") != "SQL":
                errors.append(f"{answer_path}.format must equal SQL")
            require_string_array(answer, "content", answer_path, errors, allow_empty=True)
            content = answer.get("content")
            if isinstance(content, list) and content:
                has_sql_content = True
        if not has_sql_content:
            notes = item.get("evaluation_note")
            if not isinstance(notes, list) or not notes or not all(isinstance(v, str) for v in notes):
                errors.append(f"{path}.evaluation_note is required when SQL answer content is empty")

    for path, value in iter_strings(definition):
        if len(value) > MAX_STRING_LENGTH:
            errors.append(f"{path} exceeds {MAX_STRING_LENGTH} characters")

    serialized = json.dumps(definition, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(serialized) > MAX_SERIALIZED_BYTES:
        errors.append(f"Serialized definition exceeds {MAX_SERIALIZED_BYTES} bytes")
    return errors


def unwrap(payload: Any) -> Any:
    if not isinstance(payload, dict) or "serialized_space" not in payload:
        return payload
    serialized = payload["serialized_space"]
    if not isinstance(serialized, str):
        raise ValueError("serialized_space must be a JSON string")
    try:
        return json.loads(serialized)
    except json.JSONDecodeError as error:
        raise ValueError(f"serialized_space is not valid JSON: {error}") from error


def main() -> int:
    args = parse_args()
    try:
        payload = json.loads(args.definition.read_text(encoding="utf-8"))
        definition = unwrap(payload)
    except FileNotFoundError:
        print(f"Definition not found: {args.definition}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2

    errors = validate(definition)
    if errors:
        print("Genie definition is invalid:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(f"Genie definition is valid: {args.definition}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
