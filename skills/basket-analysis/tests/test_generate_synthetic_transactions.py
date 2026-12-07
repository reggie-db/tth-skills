from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
GENERATOR = SKILL_DIR / "scripts" / "generate_synthetic_transactions.py"
FORBIDDEN_COLUMNS = {"loyalty_id", "member_id", "card_number", "customer_name", "phone", "email"}


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class GenerateSyntheticTransactionsTest(unittest.TestCase):
    def generate(self, output_dir: Path, segment: str, seed: int = 17) -> Path:
        result = subprocess.run(
            [
                sys.executable,
                str(GENERATOR),
                "--output-dir",
                str(output_dir),
                "--segment",
                segment,
                "--baskets",
                "1500",
                "--seed",
                str(seed),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return output_dir / "synthetic_basket_lines.csv"

    def test_generator_is_deterministic_for_each_segment(self) -> None:
        for segment in ["c-store", "qsr"]:
            with self.subTest(segment=segment), tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
                first = self.generate(Path(first_dir), segment)
                second = self.generate(Path(second_dir), segment)
                self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_every_row_is_labeled_synthetic_and_has_no_identifiers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.generate(Path(temp_dir), "c-store")
            rows = read_rows(path)
            header = set(rows[0].keys())
        self.assertTrue(rows)
        self.assertTrue(all(row["synthetic_flag"] == "True" for row in rows))
        self.assertTrue(all(row["transaction_id"].startswith("SYN-TXN-") for row in rows))
        self.assertTrue(all(row["location_id"].startswith("SYN-LOC-") for row in rows))
        self.assertFalse(header & FORBIDDEN_COLUMNS)
        self.assertEqual({row["loyalty_status"] for row in rows}, {"member", "non_member"})

    def test_c_store_output_has_fuel_visits_and_split_tickets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            rows = read_rows(self.generate(Path(temp_dir), "c-store"))
        fuel_tickets = {row["transaction_id"] for row in rows if row["line_type"] == "fuel"}
        visit_ticket_counts: dict[str, set[str]] = {}
        for row in rows:
            visit_ticket_counts.setdefault(row["visit_group_key"], set()).add(row["transaction_id"])
        self.assertTrue(fuel_tickets)
        self.assertTrue(any(len(tickets) > 1 for tickets in visit_ticket_counts.values()))

    def test_analysis_flags_exclude_fuel_fees_and_combo_headers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            c_store = read_rows(self.generate(Path(temp_dir) / "c", "c-store"))
            qsr = read_rows(self.generate(Path(temp_dir) / "q", "qsr"))
        for row in c_store + qsr:
            if row["line_type"] in {"fuel", "fee", "combo"}:
                self.assertEqual(row["is_analysis_line"], "False", row)
        self.assertTrue(any(row["combo_id"] and row["line_type"] == "food" for row in qsr))

    def test_basket_id_is_the_contract_basket_key_for_each_segment(self) -> None:
        # c-store uses visit_window baskets, so basket_id is the visit key and spans split tickets.
        # QSR uses transaction baskets, so basket_id is the ticket.
        with tempfile.TemporaryDirectory() as temp_dir:
            c_store = read_rows(self.generate(Path(temp_dir) / "c", "c-store"))
            qsr = read_rows(self.generate(Path(temp_dir) / "q", "qsr"))
        self.assertTrue(all(row["basket_id"] == row["visit_group_key"] for row in c_store))
        tickets_by_basket: dict[str, set[str]] = {}
        for row in c_store:
            tickets_by_basket.setdefault(row["basket_id"], set()).add(row["transaction_id"])
        self.assertTrue(any(len(tickets) > 1 for tickets in tickets_by_basket.values()))
        self.assertTrue(all(row["basket_id"] == row["transaction_id"] for row in qsr))

    def test_planted_coffee_and_roller_grill_attach_is_present(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            rows = read_rows(self.generate(Path(temp_dir), "c-store"))
        baskets: dict[str, set[str]] = {}
        for row in rows:
            if row["is_analysis_line"] == "True":
                baskets.setdefault(row["visit_group_key"], set()).add(row["item_id"])
        coffee = [items for items in baskets.values() if "COF-MED" in items]
        with_grill = [items for items in coffee if "RG-DOG" in items]
        grill_total = [items for items in baskets.values() if "RG-DOG" in items]
        conditional = len(with_grill) / len(coffee)
        base = len(grill_total) / len(baskets)
        self.assertGreater(conditional / base, 1.2)


if __name__ == "__main__":
    unittest.main()
