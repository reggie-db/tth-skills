from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_taxonomy.py"
TEMPLATE = SKILL_DIR / "assets" / "taxonomy.template.json"


class ValidateTaxonomyTest(unittest.TestCase):
    def run_validator(self, path: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(path), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_template_is_valid_draft(self) -> None:
        result = self.run_validator(TEMPLATE, "--allow-draft")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_template_is_not_approved(self) -> None:
        result = self.run_validator(TEMPLATE)
        self.assertEqual(result.returncode, 1)
        self.assertIn("approved_by", result.stderr)
        self.assertIn("-draft", result.stderr)

    def test_approved_taxonomy_is_valid(self) -> None:
        taxonomy = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        taxonomy.update(
            {
                "taxonomy_version": "1.0.0",
                "approved_by": "guest_experience_owner",
                "approved_at": "2026-01-15T00:00:00Z",
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "taxonomy.json"
            path.write_text(json.dumps(taxonomy), encoding="utf-8")
            result = self.run_validator(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unknown_escalation_topic_is_rejected(self) -> None:
        taxonomy = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        taxonomy["escalation_rules"][0]["topic_ids"] = ["not_a_topic"]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "taxonomy.json"
            path.write_text(json.dumps(taxonomy), encoding="utf-8")
            result = self.run_validator(path, "--allow-draft")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown topics", result.stderr)


if __name__ == "__main__":
    unittest.main()
