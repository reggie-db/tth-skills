from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_DIR / "scripts" / "validate_genie_space.py"


def valid_definition() -> dict:
    return {
        "version": 2,
        "config": {
            "sample_questions": [
                {
                    "id": "10000000000000000000000000000001",
                    "question": ["Which locations had the most transactions last week?"],
                }
            ]
        },
        "data_sources": {
            "metric_views": [
                {
                    "identifier": "analytics.operations.location_metrics",
                    "column_configs": [
                        {
                            "column_name": "region",
                            "enable_entity_matching": True,
                            "enable_format_assistance": True,
                        }
                    ],
                }
            ]
        },
        "instructions": {
            "example_question_sqls": [
                {
                    "id": "20000000000000000000000000000001",
                    "question": ["Which locations had the most transactions last week?"],
                    "sql": [
                        "SELECT location_metrics.location_id, MEASURE(location_metrics.transaction_count) "
                        "FROM analytics.operations.location_metrics "
                        "WHERE location_metrics.business_date >= dateadd(DAY, -7, current_date()) "
                        "GROUP BY location_metrics.location_id"
                    ],
                    "usage_guidance": ["Use for recent location rankings."],
                }
            ]
        },
        "benchmarks": {
            "questions": [
                {
                    "id": "30000000000000000000000000000001",
                    "question": ["Show transaction count by region for the prior week."],
                    "answer": [
                        {
                            "format": "SQL",
                            "content": [
                                "SELECT location_metrics.region, MEASURE(location_metrics.transaction_count) "
                                "FROM analytics.operations.location_metrics "
                                "GROUP BY location_metrics.region"
                            ],
                        }
                    ],
                }
            ]
        },
    }


class ValidateGenieSpaceTest(unittest.TestCase):
    def run_validator(self, payload: dict) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "space.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(path)],
                check=False,
                capture_output=True,
                text=True,
            )

    def test_valid_definition(self) -> None:
        result = self.run_validator(valid_definition())
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_api_wrapper_is_accepted(self) -> None:
        result = self.run_validator({"serialized_space": json.dumps(valid_definition())})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_and_unsorted_ids_are_rejected(self) -> None:
        payload = valid_definition()
        payload["config"]["sample_questions"] = [
            {"id": "f" * 32, "question": ["Second"]},
            {"id": "1" * 32, "question": ["First"]},
        ]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("sorted by id", result.stderr)

    def test_invalid_id_is_rejected(self) -> None:
        payload = valid_definition()
        payload["config"]["sample_questions"][0]["id"] = "not-a-valid-id"
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("32 lowercase hexadecimal", result.stderr)

    def test_duplicate_question_namespace_id_is_rejected(self) -> None:
        payload = valid_definition()
        payload["benchmarks"]["questions"][0]["id"] = payload["config"]["sample_questions"][0]["id"]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Duplicate ID", result.stderr)

    def test_agent_only_benchmark_requires_evaluation_note(self) -> None:
        payload = valid_definition()
        payload["benchmarks"]["questions"][0]["answer"][0]["content"] = []
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("evaluation_note is required", result.stderr)

    def test_unsorted_column_configs_are_rejected(self) -> None:
        payload = valid_definition()
        payload["data_sources"]["metric_views"][0]["column_configs"] = [
            {"column_name": "store"},
            {"column_name": "region"},
        ]
        result = self.run_validator(payload)
        self.assertEqual(result.returncode, 1)
        self.assertIn("sorted by column_name", result.stderr)


if __name__ == "__main__":
    unittest.main()
