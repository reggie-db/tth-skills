#!/usr/bin/env python3
"""Render the canonical POS model or a source-to-canonical lineage as Mermaid.

Views:
  er           Mermaid erDiagram of the canonical model (default).
  lineage      Mermaid flowchart of source systems to canonical entities. Needs --mapping.
  constraints  SQL that declares primary and foreign keys on the canonical tables,
               so Catalog Explorer's entity relationship diagram shows them.

Output goes to stdout. Paste Mermaid into a Markdown fence or a Mermaid renderer.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = SKILL_DIR / "assets" / "canonical-model.json"
DEFAULT_PREFIX = "pos_canonical_"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--canonical-model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--mapping", type=Path, help="POS mapping contract JSON (required for lineage)")
    parser.add_argument("--view", choices=["er", "lineage", "constraints"], default="er")
    parser.add_argument("--catalog", help="Unity Catalog catalog for constraints view")
    parser.add_argument("--schema", help="Unity Catalog schema for constraints view")
    parser.add_argument("--table-prefix", help="Override the table prefix; defaults to the mapping's pipeline.table_prefix")
    return parser.parse_args()


def node_id(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", text)


def clean_comment(text: str, limit: int = 60) -> str:
    cleaned = re.sub(r"[\"<>\n\r]", " ", text).strip()
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 3].rstrip() + "..."


def base_type(spark_type: str) -> str:
    # Mermaid attribute types must be a single word; keep the base type.
    return spark_type.split("(", 1)[0]


def foreign_key_columns(entity: dict) -> set[str]:
    return {column for fk in entity.get("foreign_keys", []) for column in fk.get("columns", [])}


def render_er(model: dict) -> str:
    entities = model["entities"]
    lines = ["erDiagram"]
    for name, entity in entities.items():
        for fk in entity.get("foreign_keys", []):
            label = ", ".join(fk["columns"])
            lines.append(f'    {node_id(fk["references"])} ||--o{{ {node_id(name)} : "{label}"')
    for name, entity in entities.items():
        pk = set(entity.get("primary_key", []))
        fk_columns = foreign_key_columns(entity)
        lines.append(f"    {node_id(name)} {{")
        for field, spec in entity["fields"].items():
            keys = []
            if field in pk:
                keys.append("PK")
            if field in fk_columns:
                keys.append("FK")
            comment = "restricted" if spec.get("classification") == "restricted" else ""
            suffix = " ".join(part for part in (", ".join(keys), f'"{comment}"' if comment else "") if part)
            lines.append(f"        {base_type(spec['type'])} {field}{(' ' + suffix) if suffix else ''}")
        lines.append("    }")
    return "\n".join(lines)


def lineage_counts(model: dict, mapping: dict) -> list[tuple[str, str, int, int]]:
    """Return (source_id, entity, mapped, approved) rows for entities with at least one mapping."""
    rows = []
    for source in mapping.get("sources", []):
        counts: dict[str, list[int]] = {}
        for item in source.get("mappings", []):
            entity = str(item.get("canonical_field", "")).split(".", 1)[0]
            if entity not in model["entities"]:
                continue
            totals = counts.setdefault(entity, [0, 0])
            totals[0] += 1
            if item.get("review_status") == "approved":
                totals[1] += 1
        for entity in model["entities"]:
            if entity in counts:
                rows.append((source["source_id"], entity, counts[entity][0], counts[entity][1]))
    return rows


def render_lineage(model: dict, mapping: dict) -> str:
    rows = lineage_counts(model, mapping)
    if not rows:
        return "flowchart LR\n    empty[No mapped entities]"
    lines = ["flowchart LR", '    subgraph sources["Source systems"]']
    sources = mapping.get("sources", [])
    for source in sources:
        origin = source.get("origin", "")
        lines.append(f'        src_{node_id(source["source_id"])}["{clean_comment(source["source_id"], 40)}<br/>{origin}"]')
    lines.append("    end")
    lines.append('    subgraph canonical["Canonical entities"]')
    used = sorted({entity for _, entity, _, _ in rows})
    for entity in used:
        lines.append(f'        ent_{node_id(entity)}["{entity}"]')
    lines.append("    end")
    for source_id, entity, mapped, approved in rows:
        lines.append(
            f'    src_{node_id(source_id)} -->|"{mapped} mapped, {approved} approved"| ent_{node_id(entity)}'
        )
    return "\n".join(lines)


def render_constraints(model: dict, catalog: str, schema: str, prefix: str) -> str:
    def table(name: str) -> str:
        return f"`{catalog}`.`{schema}`.`{prefix}{name}`"

    lines = [
        "-- Declares informational primary and foreign keys for Catalog Explorer's ERD.",
        "-- Run after the canonical tables exist. Keys are not enforced by Unity Catalog.",
        "-- Verify the NOT NULL and constraint syntax on your runtime before deployment.",
    ]
    for name, entity in model["entities"].items():
        for column in entity.get("primary_key", []):
            lines.append(f"ALTER TABLE {table(name)} ALTER COLUMN {column} SET NOT NULL;")
        pk = ", ".join(entity.get("primary_key", []))
        lines.append(f"ALTER TABLE {table(name)} ADD CONSTRAINT {name}_pk PRIMARY KEY ({pk});")
    for name, entity in model["entities"].items():
        for fk in entity.get("foreign_keys", []):
            columns = ", ".join(fk["columns"])
            ref_columns = ", ".join(fk.get("referenced_columns", []))
            lines.append(
                f"ALTER TABLE {table(name)} ADD CONSTRAINT {fk['name']} FOREIGN KEY ({columns}) "
                f"REFERENCES {table(fk['references'])} ({ref_columns});"
            )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    try:
        model = json.loads(args.canonical_model.read_text(encoding="utf-8"))
        mapping: Any = json.loads(args.mapping.read_text(encoding="utf-8")) if args.mapping else None
    except FileNotFoundError as error:
        print(f"File not found: {error.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}", file=sys.stderr)
        return 2

    if args.view == "er":
        print(render_er(model))
    elif args.view == "lineage":
        if mapping is None:
            print("--view lineage requires --mapping", file=sys.stderr)
            return 2
        print(render_lineage(model, mapping))
    else:
        if not args.catalog or not args.schema:
            print("--view constraints requires --catalog and --schema", file=sys.stderr)
            return 2
        prefix = args.table_prefix
        if prefix is None:
            prefix = (mapping or {}).get("pipeline", {}).get("table_prefix", DEFAULT_PREFIX)
        print(render_constraints(model, args.catalog, args.schema, prefix))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
