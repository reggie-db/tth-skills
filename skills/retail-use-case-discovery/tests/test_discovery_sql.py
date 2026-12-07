from __future__ import annotations

import re
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_DIR / "scripts"
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|create|drop|alter|grant|revoke|truncate|replace|optimize|vacuum|comment\s+on)\b",
    re.IGNORECASE,
)


def strip_comments(sql: str) -> str:
    without_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", " ", without_block)


class DiscoverySqlTest(unittest.TestCase):
    def sql_files(self) -> list[Path]:
        return sorted(SCRIPTS.glob("discover_*.sql"))

    def test_expected_discovery_files_exist(self) -> None:
        names = {path.name for path in self.sql_files()}
        self.assertEqual(
            names,
            {
                "discover_data_domain_coverage.sql",
                "discover_genie_use.sql",
                "discover_popularity_preflight.sql",
                "discover_table_popularity.sql",
                "discover_uc_inventory.sql",
            },
        )

    def test_popularity_filters_the_nested_job_id_field(self) -> None:
        # job_info is a STRUCT, so `job_info IS NULL` is never true and drops every row.
        body = strip_comments((SCRIPTS / "discover_table_popularity.sql").read_text(encoding="utf-8"))
        self.assertIn("q.query_source.job_info.job_id IS NULL", body)
        self.assertIsNone(re.search(r"job_info\s+IS\s+NULL", body, re.IGNORECASE))

    def test_preflight_and_popularity_share_the_same_eligibility_filters(self) -> None:
        def filters(path: Path) -> set[str]:
            body = strip_comments(path.read_text(encoding="utf-8"))
            return {line.strip() for line in body.splitlines() if line.strip().startswith("AND q.")}

        popularity = filters(SCRIPTS / "discover_table_popularity.sql")
        preflight = filters(SCRIPTS / "discover_popularity_preflight.sql")
        self.assertTrue(popularity)
        self.assertEqual(popularity, preflight)

    def test_preflight_returns_counts_only(self) -> None:
        body = strip_comments((SCRIPTS / "discover_popularity_preflight.sql").read_text(encoding="utf-8"))
        self.assertIn("eligible_statements", body)
        self.assertIn("catalog_lineage_statements", body)
        self.assertNotIn("executed_by,", body)
        self.assertNotIn("statement_text", body)

    def test_every_discovery_file_is_read_only(self) -> None:
        for path in self.sql_files():
            with self.subTest(file=path.name):
                body = strip_comments(path.read_text(encoding="utf-8"))
                self.assertIsNone(FORBIDDEN.search(body), f"write keyword found in {path.name}")
                first_token = body.strip().split()[0].upper()
                self.assertIn(first_token, {"SELECT", "WITH"})

    def test_every_discovery_file_declares_its_bindings(self) -> None:
        for path in self.sql_files():
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("Required", text)
                bindings = set(re.findall(r":([a-z_]+)\b", text))
                self.assertTrue(bindings, "expected at least one named binding")

    def test_popularity_output_excludes_statement_text_and_identities(self) -> None:
        body = strip_comments((SCRIPTS / "discover_table_popularity.sql").read_text(encoding="utf-8"))
        self.assertNotIn("statement_text", body)
        final_select = body[body.rfind("SELECT"):]
        projection = final_select[: final_select.find("FROM table_use")]
        for line in projection.splitlines():
            if "executed_by" in line:
                self.assertIn("COUNT(DISTINCT", line, f"identity leaks into output: {line.strip()}")


if __name__ == "__main__":
    unittest.main()
