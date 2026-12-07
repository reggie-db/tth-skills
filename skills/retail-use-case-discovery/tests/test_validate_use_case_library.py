from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
VALIDATOR = SKILL_DIR / "scripts" / "validate_use_case_library.py"
LIBRARY = SKILL_DIR / "assets" / "use-case-library.json"


class ValidateUseCaseLibraryTest(unittest.TestCase):
    def run_validator(self, payload: dict) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "library.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(path), "--repo-root", str(REPO_ROOT)],
                check=False,
                capture_output=True,
                text=True,
            )

    def base(self) -> dict:
        return json.loads(LIBRARY.read_text(encoding="utf-8"))

    def test_shipped_library_is_valid(self) -> None:
        result = subprocess.run(
            [sys.executable, str(VALIDATOR)],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("40 use cases", result.stdout)

    def test_duplicate_id_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][1]["id"] = payload["use_cases"][0]["id"]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Duplicate use case id", result.stderr)

    def test_unknown_domain_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["domain"] = "hospitality"
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".domain must be one of", result.stderr)

    def test_segment_outside_scope_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["segments"] = ["airline"]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("segments must be a non-empty subset", result.stderr)

    def test_implemented_skill_without_directory_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["foundation_dependencies"] = [
            {"skill": "no-such-skill-here", "status": "implemented"}
        ]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("has no skills/no-such-skill-here/SKILL.md", result.stderr)

    def test_planned_skill_missing_from_catalog_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["foundation_dependencies"] = [
            {"skill": "invented-planned-skill", "status": "planned"}
        ]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not listed in the use-case library", result.stderr)

    def test_unknown_status_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["foundation_dependencies"] = [
            {"skill": "external-ingestion", "status": "maybe"}
        ]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".status must be one of", result.stderr)

    def test_unknown_related_use_case_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["depends_on_use_cases"] = ["does_not_exist"]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown id: does_not_exist", result.stderr)

    def test_dependency_cycle_is_rejected(self) -> None:
        payload = self.base()
        first, second = payload["use_cases"][0], payload["use_cases"][1]
        first["depends_on_use_cases"] = [second["id"]]
        second["depends_on_use_cases"] = [first["id"]]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Dependency cycle", result.stderr)

    def test_missing_required_list_is_rejected(self) -> None:
        payload = self.base()
        payload["use_cases"][0]["kpis"] = []
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".kpis must be a non-empty array", result.stderr)

    def test_missing_file_returns_two(self) -> None:
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), str(SKILL_DIR / "assets" / "nope.json")],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
