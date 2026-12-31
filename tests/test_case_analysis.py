import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from case_analysis import (
    build_analysis_result,
    find_supporting_knowledge,
    submit_case,
    validate_analysis_result,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
SAMPLE_JPEG = (
    b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00\x00\xff\xd9"
)


class CaseAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = self.root / "case.db"
        self.upload_directory = self.root / "uploads"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))
            source_id = connection.execute(
                "INSERT INTO sources (title, organisation_or_author, url) "
                "VALUES ('PLACEHOLDER source for test', 'PLACEHOLDER', 'https://example.invalid')"
            ).lastrowid
            connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body, status) "
                "VALUES ('PLACEHOLDER-APPROVED', 'PLACEHOLDER broiler feather', 'lesson', 'PLACEHOLDER broiler feather information', 'draft')"
            )
            self.approved_id = connection.execute(
                "SELECT content_id FROM content_items WHERE content_code = 'PLACEHOLDER-APPROVED'"
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO content_sources (content_id, source_id, note) VALUES (?, ?, 'PLACEHOLDER test link')",
                (self.approved_id, source_id),
            )
            connection.execute(
                "UPDATE content_items SET status = 'under_review' WHERE content_id = ?",
                (self.approved_id,),
            )
            connection.execute(
                "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                "VALUES (?, 1, 'PLACEHOLDER test reviewer', 'approved')",
                (self.approved_id,),
            )
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (self.approved_id,),
            )
            connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body) "
                "VALUES ('PLACEHOLDER-DRAFT', 'PLACEHOLDER broiler feather', 'lesson', 'PLACEHOLDER broiler feather draft')"
            )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_case_submission_persists_case_and_image_reference(self) -> None:
        case = submit_case(
            self.database,
            self.upload_directory,
            SAMPLE_JPEG,
            "Broiler",
            "Feather appearance changed",
            "about two days",
            consent_to_process=True,
            consent_to_retain=True,
        )
        with sqlite3.connect(self.database) as connection:
            row = connection.execute(
                "SELECT animal_group, bird_type, visible_symptoms, affected_duration, "
                "image_storage_key, analysis_status, analysis_result_json "
                "FROM image_observations WHERE observation_id = ?",
                (case["observation_id"],),
            ).fetchone()
            linked = connection.execute(
                "SELECT content_id FROM image_observation_content WHERE observation_id = ?",
                (case["observation_id"],),
            ).fetchall()
        self.assertEqual(row[:4], ("poultry", "Broiler", "Feather appearance changed", "about two days"))
        self.assertTrue((self.upload_directory / row[4]).is_file())
        self.assertEqual(row[5], "analysis_unavailable")
        self.assertEqual(json.loads(row[6])["diagnosis_status"], "not_confirmed")
        self.assertEqual(linked, [(self.approved_id,)])

    def test_retrieval_uses_approved_knowledge_and_keeps_sources(self) -> None:
        items = find_supporting_knowledge(self.database, "Broiler feather")
        self.assertEqual([item["content_id"] for item in items], [self.approved_id])
        self.assertEqual(items[0]["sources"][0]["title"], "PLACEHOLDER source for test")

    def test_analysis_is_explicitly_unavailable_without_a_vision_model(self) -> None:
        result = build_analysis_result([])
        self.assertEqual(result["analysis_status"], "analysis_unavailable")
        self.assertFalse(result["model_connected"])
        self.assertIsNone(result["possible_diseases"])
        self.assertIsNone(result["confidence_score"])
        self.assertEqual(result["urgency_level"], "not_assessed")

    def test_unverified_diagnosis_cannot_be_marked_confirmed(self) -> None:
        for status in ("confirmed", "veterinarian_confirmed"):
            result = {
                "analysis_status": "completed",
                "diagnosis_status": status,
                "veterinarian_verified": False,
            }
            with self.subTest(status=status):
                with self.assertRaisesRegex(ValueError, "without veterinarian verification"):
                    validate_analysis_result(result)

    def test_submission_requires_image_storage_consent(self) -> None:
        with self.assertRaisesRegex(ValueError, "Consent"):
            submit_case(
                self.database,
                self.upload_directory,
                SAMPLE_JPEG,
                "Broiler",
                "",
                "",
                consent_to_process=True,
                consent_to_retain=False,
            )
        self.assertFalse(self.upload_directory.exists())


if __name__ == "__main__":
    unittest.main()
