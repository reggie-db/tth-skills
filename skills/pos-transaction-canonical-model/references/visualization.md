# Visualization

The renderer script draws two Mermaid diagrams from the canonical model and the mapping contract. It also writes Unity Catalog key DDL so the Databricks entity relationship diagram shows the relationships.

## Mermaid entity relationship diagram

```bash
python3 skills/pos-transaction-canonical-model/scripts/render_pos_model.py --view er
```

The output is a Mermaid `erDiagram`. Each entity lists its fields, with `PK` and `FK` markers and a `"restricted"` comment on restricted fields. Relationships come from the declared foreign keys. Attribute types are reduced to one word (`DECIMAL`, not `DECIMAL(18,4)`), because Mermaid attribute types must be single words.

Paste the output into a Markdown code fence tagged `mermaid`, or into any Mermaid renderer.

## Mermaid lineage flowchart

```bash
python3 skills/pos-transaction-canonical-model/scripts/render_pos_model.py \
  --view lineage --mapping path/to/pos-mapping.json
```

The flowchart draws one node per source and one node per canonical entity that the source feeds. Each edge is labeled with the mapped field count and the approved count. An edge that reads `6 mapped, 0 approved` tells a reviewer the source feeds the entity but nothing is approved yet. Use this view in review meetings to show coverage.

Source nodes show the source ID and origin, not the upstream table path. Keep paths out of diagrams that leave the team.

## Unity Catalog keys and Catalog Explorer

```bash
python3 skills/pos-transaction-canonical-model/scripts/render_pos_model.py \
  --view constraints --catalog <catalog> --schema <schema>
```

The output is SQL that sets `NOT NULL` on primary key columns, adds primary keys, then adds foreign keys. Run it after the canonical tables exist, in the target catalog and schema.

What the Databricks docs confirm:

- primary and foreign keys can be declared in Unity Catalog on Delta tables, and they are informational only (not enforced);
- a foreign key must reference a primary key or unique constraint in another table, with matching column counts and types;
- Catalog Explorer's entity relationship diagram shows the primary and foreign key relationships declared on tables, and it is reached from a table's **View relationships** link in the Overview tab;
- the diagram reflects declared constraints only, not query data flow. Use lineage for data flow.

Two things the renderer does not verify and you must check on your runtime: that `ALTER COLUMN ... SET NOT NULL` is accepted as written, and that declared keys appear in the diagram for your workspace version.

Do not use these keys to enforce referential integrity. They inform tools and people. Quality checks belong in expectations and audit views.

## Reading the diagrams

- A relationship to `check` from each child table is the main thing to verify. If a child is missing its arrow, the foreign key is missing from the model.
- Restricted fields should appear only in the entities that need them. A restricted field in a diagram for a broad audience is a finding.
- The lineage view should match the contract. If a source you expected has no edge, its `supported_entities` or its mappings are incomplete.
