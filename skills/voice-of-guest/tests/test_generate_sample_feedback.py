from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
GENERATOR = SKILL_DIR / "scripts" / "generate_sample_feedback.py"
TAXONOMY = SKILL_DIR / "assets" / "taxonomy.template.json"

# A default c-store run (2000 rows, seed 42) must show every taxonomy topic and subtopic.
MIN_TOPIC_ROWS = 20
MIN_SUBTOPIC_ROWS = 3


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class GenerateSampleFeedbackTest(unittest.TestCase):
    def generate(self, output_dir: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(GENERATOR),
                "--output-dir",
                str(output_dir),
                "--rows",
                "1200",
                "--seed",
                "17",
            ],
            check=False,
            capture_output=True,
            text=True,
        )

    def generate_default(self, output_dir: Path) -> subprocess.CompletedProcess[str]:
        # No --rows or --seed: the documented c-store default (2000 rows, seed 42).
        return subprocess.run(
            [sys.executable, str(GENERATOR), "--output-dir", str(output_dir)],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_generator_is_deterministic_and_labels_rows(self) -> None:
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first = Path(first_dir)
            second = Path(second_dir)
            first_result = self.generate(first)
            second_result = self.generate(second)
            self.assertEqual(first_result.returncode, 0, first_result.stderr)
            self.assertEqual(second_result.returncode, 0, second_result.stderr)
            self.assertEqual(
                (first / "guest_feedback.jsonl").read_bytes(),
                (second / "guest_feedback.jsonl").read_bytes(),
            )
            feedback = read_jsonl(first / "guest_feedback.jsonl")
            operations = read_jsonl(first / "store_day_operations.jsonl")

        self.assertEqual(len(feedback), 1200)
        self.assertTrue(all(row["is_synthetic"] for row in feedback))
        self.assertTrue(all(row["is_synthetic"] for row in operations))
        self.assertTrue(any(row["incident_flag"] for row in operations))

    def test_incident_produces_visible_guest_and_operations_signal(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            result = self.generate(output)
            self.assertEqual(result.returncode, 0, result.stderr)
            feedback = read_jsonl(output / "guest_feedback.jsonl")
            operations = read_jsonl(output / "store_day_operations.jsonl")

        incident_ops = [row for row in operations if row["incident_flag"]]
        normal_ops = [row for row in operations if not row["incident_flag"]]
        incident_service = sum(row["avg_service_seconds"] for row in incident_ops) / len(incident_ops)
        normal_service = sum(row["avg_service_seconds"] for row in normal_ops) / len(normal_ops)
        incident_feedback = [row for row in feedback if row["incident_id"]]
        normal_feedback = [row for row in feedback if not row["incident_id"]]
        incident_negative_rate = sum(row["sentiment_expected"] == "negative" for row in incident_feedback) / len(incident_feedback)
        normal_negative_rate = sum(row["sentiment_expected"] == "negative" for row in normal_feedback) / len(normal_feedback)

        self.assertGreater(incident_service, normal_service * 1.4)
        self.assertGreater(incident_negative_rate, normal_negative_rate + 0.25)

    def test_c_store_default_covers_every_taxonomy_topic_and_subtopic(self) -> None:
        taxonomy = json.loads(TAXONOMY.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            result = self.generate_default(output)
            self.assertEqual(result.returncode, 0, result.stderr)
            feedback = read_jsonl(output / "guest_feedback.jsonl")

        self.assertEqual(len(feedback), 2000)
        topic_counts = Counter(topic for row in feedback for topic in row["topic_ids_expected"])
        subtopic_counts = Counter(sub for row in feedback for sub in row["subtopic_ids_expected"])

        expected_topics = {topic["topic_id"] for topic in taxonomy["topics"]}
        expected_subtopics = {
            (topic["topic_id"], sub) for topic in taxonomy["topics"] for sub in topic["subtopics"]
        }
        self.assertEqual(set(topic_counts), expected_topics)
        for topic_id in sorted(expected_topics):
            with self.subTest(topic=topic_id):
                self.assertGreaterEqual(topic_counts[topic_id], MIN_TOPIC_ROWS)

        observed_subtopics = {
            (row_topic, sub)
            for row in feedback
            for row_topic, sub in zip(row["topic_ids_expected"], row["subtopic_ids_expected"])
        }
        self.assertEqual(observed_subtopics, expected_subtopics)
        for topic_id, sub in sorted(expected_subtopics):
            with self.subTest(subtopic=f"{topic_id}/{sub}"):
                count = sum(
                    1
                    for row in feedback
                    for row_topic, row_sub in zip(row["topic_ids_expected"], row["subtopic_ids_expected"])
                    if (row_topic, row_sub) == (topic_id, sub)
                )
                self.assertGreaterEqual(count, MIN_SUBTOPIC_ROWS)
        self.assertTrue(all(row["is_synthetic"] for row in feedback))

    def test_restroom_and_forecourt_text_has_several_variants(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            result = self.generate_default(output)
            self.assertEqual(result.returncode, 0, result.stderr)
            feedback = read_jsonl(output / "guest_feedback.jsonl")

        restroom_texts = {
            row["feedback_text"]
            for row in feedback
            if row["subtopic_ids_expected"] == ["restroom"]
        }
        pump_rows = [row for row in feedback if "pump" in row["feedback_text"].lower()]
        self.assertGreaterEqual(len(restroom_texts), 4)
        self.assertGreaterEqual(len(pump_rows), 20)


if __name__ == "__main__":
    unittest.main()
