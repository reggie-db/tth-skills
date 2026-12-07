from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
PROPOSER = SKILL_DIR / "scripts" / "propose_mappings.py"
MODEL = SKILL_DIR / "assets" / "canonical-model.json"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def synthetic_profile() -> dict:
    parent_values = [f"T{n:04d}" for n in range(1, 11)]
    child_values = parent_values[:6]
    return {
        "source_id": "vendor_a_v1",
        "tables": [
            {
                "table": "orders",
                "row_count": 10,
                "columns": [
                    {
                        "name": "ticket_no",
                        "data_type": "string",
                        "distinct_count": 10,
                        "null_fraction": 0.0,
                        "value_hashes": [digest(v) for v in parent_values],
                    },
                    {
                        "name": "total",
                        "data_type": "decimal(18,2)",
                        "distinct_count": 10,
                        "null_fraction": 0.0,
                        "value_hashes": [digest(f"{n}.00") for n in range(10)],
                    },
                    {
                        "name": "updated_at",
                        "data_type": "timestamp",
                        "distinct_count": 10,
                        "null_fraction": 0.0,
                        "value_hashes": [digest(f"t{n}") for n in range(10)],
                    },
                ],
            },
            {
                "table": "lines",
                "row_count": 20,
                "columns": [
                    {
                        "name": "ticket_no",
                        "data_type": "string",
                        "distinct_count": 6,
                        "null_fraction": 0.0,
                        "value_hashes": [digest(v) for v in child_values],
                    }
                ],
            },
        ],
    }


def make_profile(columns: list[tuple[str, str, str]], hashes: dict[str, list[str]] | None = None) -> dict:
    """Build a one-table profile from (table, column, data_type) triples. Hashes are optional per column name."""
    hashes = hashes or {}
    tables: dict[str, list[dict]] = {}
    for table, name, data_type in columns:
        tables.setdefault(table, []).append(
            {
                "name": name,
                "data_type": data_type,
                "distinct_count": max(len(hashes.get(name, [])), 1),
                "null_fraction": 0.0,
                "value_hashes": [digest(value) for value in hashes.get(name, [])],
            }
        )
    return {"source_id": "vendor_b_v1", "tables": [{"table": t, "row_count": 10, "columns": cols} for t, cols in tables.items()]}


CATEGORY = {"STRING": "string", "BOOLEAN": "boolean", "BIGINT": "numeric", "INT": "numeric", "DATE": "date", "TIMESTAMP": "timestamp"}


class ProposeMappingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.profile_path = Path(self._temp.name) / "profile.json"
        self.profile_path.write_text(json.dumps(synthetic_profile()), encoding="utf-8")

    def tearDown(self) -> None:
        self._temp.cleanup()

    def run_proposer(self, profile: dict | None = None) -> dict:
        path = self.profile_path
        if profile is not None:
            path = Path(self._temp.name) / "case.json"
            path.write_text(json.dumps(profile), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(PROPOSER), str(path)],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def proposal_for(self, output: dict, field: str) -> dict | None:
        return next((item for item in output["proposals"] if item["canonical_field"] == field), None)

    def test_name_and_synonym_match_proposes_source_column(self) -> None:
        output = self.run_proposer()
        by_field = {item["canonical_field"]: item for item in output["proposals"]}
        check_number = by_field["check.source_check_id"]
        self.assertEqual({check_number["source_path"], *check_number["alternatives"]}, {"orders.ticket_no", "lines.ticket_no"})
        self.assertTrue(check_number["ambiguous"], "identical-score columns in two tables must be flagged")
        self.assertEqual(check_number["confidence"], "low")
        self.assertIn("ambiguous", check_number["review_flags"])
        self.assertEqual(by_field["check.total_amount"]["source_path"], "orders.total")
        self.assertFalse(by_field["check.total_amount"]["ambiguous"])
        self.assertEqual(by_field["check.total_amount"]["transform"], "to_decimal")
        self.assertEqual(by_field["check.event_ts_utc"]["source_path"], "orders.updated_at")

    def test_no_proposal_is_approved_or_high_confidence(self) -> None:
        output = self.run_proposer()
        self.assertTrue(output["proposals"])
        for item in output["proposals"]:
            self.assertEqual(item["review_status"], "proposed")
            self.assertEqual(item["evidence"], "inferred")
            self.assertNotEqual(item["confidence"], "high")
            self.assertEqual(item["reviewed_by"], "")

    def test_hashed_overlap_suggests_candidate_foreign_key(self) -> None:
        output = self.run_proposer()
        self.assertEqual(len(output["key_candidates"]), 1)
        candidate = output["key_candidates"][0]
        self.assertEqual(candidate["child"], "lines.ticket_no")
        self.assertEqual(candidate["parent"], "orders.ticket_no")
        self.assertEqual(candidate["containment"], 1.0)
        self.assertEqual(candidate["status"], "candidate_foreign_key")

    def test_output_contains_no_raw_values(self) -> None:
        raw = json.dumps(self.run_proposer())
        self.assertNotIn("T0001", raw)
        self.assertNotIn("9.00", raw)

    # Regressions from the Genie Code POS run (T0-4 and T1-4).

    def test_order_type_is_a_code_map_proposal_not_a_direct_copy(self) -> None:
        # Wrong before: order_type -> channel_code with transform trim, medium-level evidence of a direct copy.
        output = self.run_proposer(make_profile([("orders", "order_type", "string")]))
        proposal = self.proposal_for(output, "check.channel_code")
        self.assertIsNotNone(proposal)
        self.assertEqual(proposal["source_path"], "orders.order_type")
        self.assertEqual(proposal["transform"], "map_code")
        self.assertEqual(proposal["args_required"], ["code_map", "unmapped_value"])
        self.assertEqual(proposal["confidence"], "low")
        self.assertIn("code_map_required", proposal["review_flags"])

    def test_updated_at_is_not_proposed_as_opened_at(self) -> None:
        # Wrong before: updated_at -> opened_at_utc (an update time is not an open time).
        output = self.run_proposer(make_profile([("orders", "updated_at", "timestamp")]))
        self.assertIsNone(self.proposal_for(output, "check.opened_at_utc"))
        event = self.proposal_for(output, "check.event_ts_utc")
        self.assertEqual(event["source_path"], "orders.updated_at")

    def test_total_is_not_proposed_as_subtotal(self) -> None:
        # Wrong before: total -> subtotal_amount on a shared substring.
        output = self.run_proposer(make_profile([("orders", "total", "decimal(18,2)")]))
        self.assertIsNone(self.proposal_for(output, "check.subtotal_amount"))
        self.assertEqual(self.proposal_for(output, "check.total_amount")["source_path"], "orders.total")

    def test_string_code_is_never_proposed_for_a_count_field(self) -> None:
        # Wrong before: item_code (string) -> item_count (INT).
        output = self.run_proposer(make_profile([("lines", "item_code", "string")]))
        self.assertIsNone(self.proposal_for(output, "check.item_count"))
        rejected = [item for item in output["rejected_candidates"] if item["canonical_field"] == "check.item_count"]
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["source_path"], "lines.item_code")
        self.assertTrue(rejected[0]["reason"].startswith("type_incompatible"))

    def test_rev_is_proposed_for_source_revision(self) -> None:
        # Wrong before: rev was missing from the synonym list.
        output = self.run_proposer(make_profile([("orders", "rev", "bigint")]))
        proposal = self.proposal_for(output, "check.source_revision")
        self.assertEqual(proposal["source_path"], "orders.rev")
        self.assertEqual(proposal["confidence"], "medium")

    def test_type_incompatible_column_is_never_the_top_proposal(self) -> None:
        columns = [
            ("orders", "item_code", "string"),
            ("orders", "ticket_no", "string"),
            ("orders", "total", "decimal(18,2)"),
            ("orders", "updated_at", "timestamp"),
            ("orders", "business_day", "date"),
            ("orders", "tender_amount", "string"),
        ]
        output = self.run_proposer(make_profile(columns))
        types = {f"orders.{name}": data_type for _, name, data_type in columns}
        model = json.loads(MODEL.read_text(encoding="utf-8"))
        fields = {f"{entity}.{name}": spec for entity, entity_spec in model["entities"].items() for name, spec in entity_spec["fields"].items()}
        self.assertTrue(output["proposals"])
        for item in output["proposals"]:
            source_category = "numeric" if types[item["source_path"]].startswith("decimal") else types[item["source_path"]]
            canonical_type = fields[item["canonical_field"]]["type"]
            canonical_category = "numeric" if canonical_type.startswith("DECIMAL") else CATEGORY[canonical_type]
            self.assertEqual(source_category, canonical_category, item)

    def test_partial_token_match_is_low_confidence_and_flagged(self) -> None:
        output = self.run_proposer(make_profile([("orders", "channel_label", "string")]))
        proposal = self.proposal_for(output, "channel.channel_name")
        self.assertIsNotNone(proposal)
        self.assertEqual(proposal["name_match"], "partial_token")
        self.assertEqual(proposal["confidence"], "low")
        self.assertIn("partial_name_match", proposal["review_flags"])
        self.assertIn("low_confidence", proposal["review_flags"])

    def test_restricted_columns_are_never_scored_or_hashed(self) -> None:
        # Card, cashier, and token names are listed by name only and never proposed or used as key candidates.
        profile = make_profile(
            [
                ("tenders", "card_number", "string"),
                ("tenders", "card_token", "string"),
                ("checks", "cashier_name", "string"),
                ("checks", "ticket_no", "string"),
                ("lines", "card_number", "string"),
            ],
            hashes={"card_number": [f"4{n:015d}" for n in range(8)], "ticket_no": [f"T{n}" for n in range(8)]},
        )
        output = self.run_proposer(profile)
        self.assertEqual(set(output["restricted_columns"]), {"tenders.card_number", "tenders.card_token", "checks.cashier_name", "lines.card_number"})
        for item in output["proposals"]:
            self.assertNotIn("card", item["source_path"])
            self.assertNotIn("cashier", item["source_path"])
        raw = json.dumps(output)
        for value in [f"4{n:015d}" for n in range(8)]:
            self.assertNotIn(value, raw)
        for candidate in output["key_candidates"]:
            self.assertNotIn("card", candidate["child"] + candidate["parent"])


if __name__ == "__main__":
    unittest.main()
