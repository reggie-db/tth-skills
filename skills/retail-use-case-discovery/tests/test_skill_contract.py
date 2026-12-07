from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
REQUIRED_SECTIONS = [
    "## Overview",
    "## When to Use",
    "## Prerequisites",
    "## Quick Start",
    "## Workflow",
    "## Key Parameters",
    "## Expected Outputs",
    "## Guardrails",
    "## References",
]


class SkillContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SKILL_MD.read_text(encoding="utf-8")

    def test_frontmatter_matches_repository_metadata(self) -> None:
        match = re.match(r"---\n(.*?)\n---\n", self.text, re.DOTALL)
        self.assertIsNotNone(match)
        front = match.group(1)
        self.assertIn("name: retail-use-case-discovery", front)
        self.assertIn('version: "0.1.0"', front)
        self.assertIn("author: reggie-db", front)
        self.assertIn("segments: [qsr, c-store]", front)

    def test_description_front_loads_keywords_and_points_to_neighbours(self) -> None:
        description = re.search(r"description: >-\n\s+(.*?)\n(?=\w)", self.text, re.DOTALL)
        self.assertIsNotNone(description)
        text = " ".join(description.group(1).split())
        self.assertIn("use case", text[:120].lower())
        self.assertIn("For ", text)
        self.assertIn("genie-space-from-usage", text)
        self.assertIn("generate-metadata", text)

    def test_required_sections_are_present_in_order(self) -> None:
        positions = [self.text.find(section) for section in REQUIRED_SECTIONS]
        self.assertTrue(all(p >= 0 for p in positions), positions)
        self.assertEqual(positions, sorted(positions))

    def test_stop_points_follow_overview_and_list_never_rules(self) -> None:
        overview = self.text.find("## Overview")
        stop_points = self.text.find("## Stop points")
        when_to_use = self.text.find("## When to Use")
        self.assertTrue(0 <= overview < stop_points < when_to_use)
        section = self.text[stop_points:when_to_use]
        self.assertIn("Never do these, even when asked:", section)
        self.assertIn("statement text", section)
        self.assertIn("weights", section)
        self.assertNotIn("{{SKILL_SPECIFIC_NEVER_LIST}}", self.text)

    def test_zero_popularity_rows_are_not_reported_as_no_usage(self) -> None:
        evidence = (SKILL_DIR / "references" / "evidence-discovery.md").read_text(encoding="utf-8")
        for phrase in ("no rows returned", "no usage of this catalog", "discover_popularity_preflight.sql"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, evidence)
        self.assertIn("no rows returned", self.text)

    def test_referenced_files_exist(self) -> None:
        for relative in re.findall(r"\]\((references/[^)]+|assets/[^)]+|scripts/[^)]+)\)", self.text):
            with self.subTest(path=relative):
                self.assertTrue((SKILL_DIR / relative).is_file(), relative)

    def test_all_json_assets_parse(self) -> None:
        for path in SKILL_DIR.glob("**/*.json"):
            with self.subTest(path=path.name):
                json.loads(path.read_text(encoding="utf-8"))

    def test_eval_files_have_matching_ids(self) -> None:
        evalset = json.loads((SKILL_DIR / "eval" / "evalset.json").read_text(encoding="utf-8"))
        expectations = json.loads((SKILL_DIR / "eval" / "expectations.json").read_text(encoding="utf-8"))
        self.assertEqual({item["id"] for item in evalset}, set(expectations))
        for key, items in expectations.items():
            with self.subTest(task=key):
                self.assertGreaterEqual(len(items), 3)


if __name__ == "__main__":
    unittest.main()
