from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
RENDERER = SKILL_DIR / "scripts" / "render_pos_model.py"
TEMPLATE = SKILL_DIR / "assets" / "pos-mapping.template.json"

ATTRIBUTE_LINE = re.compile(r'^        [A-Z]+ [a-z_][a-z0-9_]*( (PK|FK)(, (PK|FK))?)?( "restricted")?$')


class RenderPosModelTest(unittest.TestCase):
    def run_renderer(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RENDERER), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_er_view_draws_relationships_and_keys(self) -> None:
        result = self.run_renderer()
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "erDiagram")
        self.assertIn('    check ||--o{ check_line : "check_id"', lines)
        self.assertIn("        STRING check_id PK", lines)
        self.assertIn("        STRING location_id FK", lines)

    def test_er_view_marks_restricted_fields_and_uses_single_word_types(self) -> None:
        result = self.run_renderer()
        self.assertIn('        STRING card_token_ref "restricted"', result.stdout)
        self.assertIn("        DECIMAL total_amount", result.stdout)
        self.assertNotIn("(18", result.stdout)

    def test_er_attribute_lines_are_mermaid_safe(self) -> None:
        result = self.run_renderer()
        attribute_lines = [
            line for line in result.stdout.splitlines() if line.startswith("        ") and not line.strip().endswith("{")
        ]
        self.assertGreater(len(attribute_lines), 50)
        for line in attribute_lines:
            self.assertRegex(line, ATTRIBUTE_LINE, line)

    def test_lineage_requires_a_mapping(self) -> None:
        result = self.run_renderer("--view", "lineage")
        self.assertEqual(result.returncode, 2)
        self.assertIn("requires --mapping", result.stderr)

    def test_lineage_shows_sources_and_approval_counts(self) -> None:
        result = self.run_renderer("--view", "lineage", "--mapping", str(TEMPLATE))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("flowchart LR", result.stdout)
        self.assertIn('src_vendor_a_v1["vendor_a_v1<br/>direct_table"]', result.stdout)
        self.assertIn('src_vendor_a_v1 -->|"6 mapped, 0 approved"| ent_check', result.stdout)

    def test_constraints_need_catalog_and_schema(self) -> None:
        result = self.run_renderer("--view", "constraints")
        self.assertEqual(result.returncode, 2)

    def test_constraints_declare_primary_keys_before_foreign_keys(self) -> None:
        result = self.run_renderer("--view", "constraints", "--catalog", "cat", "--schema", "sch")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = [line for line in result.stdout.splitlines() if line.startswith("ALTER TABLE")]
        first_fk = next(i for i, line in enumerate(lines) if "FOREIGN KEY" in line)
        last_pk = max(i for i, line in enumerate(lines) if "PRIMARY KEY" in line)
        self.assertLess(last_pk, first_fk)
        self.assertIn("`cat`.`sch`.`pos_canonical_check`", result.stdout)
        self.assertIn("check_line_check_fk FOREIGN KEY (check_id) REFERENCES `cat`.`sch`.`pos_canonical_check` (check_id);", result.stdout)

    def test_missing_file_returns_two(self) -> None:
        result = self.run_renderer("--canonical-model", str(SKILL_DIR / "assets" / "nope.json"))
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
