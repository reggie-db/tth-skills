from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_match_links.py"


def lot_row(**overrides: object) -> dict:
    row = {
        "link_key": "link-0001",
        "alert_key": "alert-fda-0001",
        "match_rule": "lot_exact",
        "scope_basis": "lot_exact",
        "status": "candidate",
    }
    row.update(overrides)
    return row


def ai_row(**overrides: object) -> dict:
    row = {
        "link_key": "link-ai-0001",
        "alert_key": "alert-fda-0002",
        "match_rule": "ai_similarity",
        "scope_basis": "ai_candidate",
        "status": "candidate",
        "score_note": "relative score, used for ranking only",
    }
    row.update(overrides)
    return row


def confirmed(row: dict) -> dict:
    row = copy.deepcopy(row)
    row.update(
        {
            "status": "confirmed",
            "reviewed_by": "food_safety_owner_role",
            "decision_at": "2026-12-04T15:30:00Z",
            "reason": "Lot and alert verified against the lot record.",
        }
    )
    return row


class ValidateMatchLinksTest(unittest.TestCase):
    def run_validator(self, payload: object) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "links.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(path)],
                check=False,
                capture_output=True,
                text=True,
            )

    def test_candidates_from_any_rule_are_valid(self) -> None:
        result = self.run_validator([lot_row(), ai_row()])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2 rows", result.stdout)

    def test_ai_match_cannot_be_confirmed_even_with_a_reviewer(self) -> None:
        result = self.run_validator([confirmed(ai_row())])
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot be confirmed automatically", result.stderr)

    def test_every_ai_rule_is_blocked_from_confirmation(self) -> None:
        for rule in ("ai_search", "ai_extract"):
            with self.subTest(rule=rule):
                result = self.run_validator([confirmed(ai_row(match_rule=rule))])
                self.assertEqual(result.returncode, 1)
                self.assertIn(rule, result.stderr)

    def test_ai_rule_must_use_the_ai_scope(self) -> None:
        result = self.run_validator([ai_row(scope_basis="lot_exact")])
        self.assertEqual(result.returncode, 1)
        self.assertIn("must use scope_basis ai_candidate", result.stderr)

    def test_deterministic_rule_cannot_claim_ai_scope(self) -> None:
        result = self.run_validator([lot_row(scope_basis="ai_candidate")])
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires an ai_ match_rule", result.stderr)

    def test_confirmed_link_needs_reviewer_time_and_reason(self) -> None:
        row = confirmed(lot_row())
        for field in ("reviewed_by", "decision_at", "reason"):
            with self.subTest(missing=field):
                broken = copy.deepcopy(row)
                broken[field] = ""
                result = self.run_validator([broken])
                self.assertEqual(result.returncode, 1)
                self.assertIn(field, result.stderr)

    def test_confirmed_deterministic_link_with_reviewer_is_valid(self) -> None:
        result = self.run_validator([confirmed(lot_row())])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_personal_email_in_reviewer_field_is_rejected(self) -> None:
        row = confirmed(lot_row())
        row["reviewed_by"] = "reviewer@example.com"
        result = self.run_validator([row])
        self.assertEqual(result.returncode, 1)
        self.assertIn("personal contact details", result.stderr)

    def test_unknown_status_and_rule_are_rejected(self) -> None:
        result = self.run_validator([lot_row(status="closed"), lot_row(match_rule="fuzzy_guess")])
        self.assertEqual(result.returncode, 1)
        self.assertIn("unsupported status", result.stderr)
        self.assertIn("unsupported match_rule", result.stderr)

    def test_object_form_with_links_key_is_accepted(self) -> None:
        result = self.run_validator({"links": [lot_row()]})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_root_must_be_a_list_of_rows(self) -> None:
        result = self.run_validator({"unexpected": True})
        self.assertEqual(result.returncode, 1)
        self.assertIn("Root must be", result.stderr)


if __name__ == "__main__":
    unittest.main()
