from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
ASSET = SKILL_DIR / "assets" / "supplier-suffixes.json"
REFERENCE = SKILL_DIR / "references" / "item-matching-and-recall-scoping.md"
SEMVER = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")


def load_asset() -> dict:
    return json.loads(ASSET.read_text(encoding="utf-8"))


def recalling_firm_key(raw: str, forms: list[str]) -> str:
    """Executable form of the normalization rule in the asset. Keep it in step with the asset."""
    text = re.sub(r"[^A-Z0-9]+", " ", raw.upper()).strip()
    # Longer forms first, so "L L C" is tried before a shorter form it contains.
    ordered = sorted(forms, key=lambda form: -len(form))
    changed = True
    while changed:
        changed = False
        for form in ordered:
            if text != form and text.endswith(" " + form):
                text = text[: -(len(form) + 1)]
                changed = True
                break
    return text


class SupplierSuffixesTest(unittest.TestCase):
    def test_asset_is_versioned_and_states_its_status(self) -> None:
        asset = load_asset()
        self.assertRegex(asset["version"], SEMVER)
        self.assertIn(asset["status"], {"draft_for_steward_review", "approved"})
        if asset["status"] == "approved":
            self.assertTrue(asset["approved_by"], "an approved suffix list needs approved_by")

    def test_forms_are_uppercase_unique_and_plain(self) -> None:
        forms: list[str] = []
        for entry in load_asset()["suffixes"]:
            self.assertTrue(entry["meaning"].strip())
            self.assertTrue(entry["forms"], entry)
            for form in entry["forms"]:
                self.assertRegex(form, r"^[A-Z]+( [A-Z]+)*$", form)
                forms.append(form)
        self.assertEqual(len(forms), len(set(forms)), "a suffix form appears in two entries")

    def test_rules_and_collision_handling_are_written_down(self) -> None:
        asset = load_asset()
        self.assertEqual(asset["applies_to"], "recalling_firm_key")
        self.assertGreaterEqual(len(asset["normalization"]), 4)
        self.assertIn("steward review", asset["collision_rule"])
        self.assertIn("version", asset["record_rule"])

    def test_examples_follow_the_normalization_rule(self) -> None:
        asset = load_asset()
        forms = [form for entry in asset["suffixes"] for form in entry["forms"]]
        self.assertTrue(asset["examples"])
        for example in asset["examples"]:
            with self.subTest(raw=example["raw"]):
                self.assertEqual(
                    recalling_firm_key(example["raw"], forms),
                    example["recalling_firm_key"],
                )

    def test_reference_points_to_the_asset(self) -> None:
        text = REFERENCE.read_text(encoding="utf-8")
        self.assertIn("assets/supplier-suffixes.json", text)
        self.assertNotIn("legal suffixes removed by a listed rule", text)


if __name__ == "__main__":
    unittest.main()
