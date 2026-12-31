import json
import sqlite3
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from case_analysis import (
    CaseConflict,
    build_analysis_result,
    find_supporting_knowledge,
    submit_case,
    validate_analysis_result,
)
from analysis_service import analyze_case
from image_quality import assess_image_quality


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
SAMPLE_JPEG = (
    b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00\x00\xff\xd9"
)


def large_jpeg() -> bytes:
    data = bytearray(SAMPLE_JPEG)
    data[7:9] = (512).to_bytes(2, "big")
    data[9:11] = (512).to_bytes(2, "big")
    return bytes(data)


class FakeVisionAdapter:
    model_name = "PLACEHOLDER vision adapter"
    model_version = "test-1"

    def __init__(self, output):
        self.output = output
        self.calls = 0

    def analyze(self, image_path, species, poultry_type):
        self.calls += 1
        return self.output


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
                "image_storage_key, analysis_status, analysis_result_json, image_quality_status "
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
        self.assertEqual(row[7], "retake_needed")
        self.assertEqual(case["analysis"]["case_reference"], f"VS-{case['observation_id']}")
        self.assertIn("source_references", case["analysis"])
        self.assertEqual(linked, [(self.approved_id,)])

    def test_repeated_client_case_id_returns_existing_case_without_duplicate_image(self) -> None:
        client_case_id = str(uuid.uuid4())
        arguments = (
            self.database,
            self.upload_directory,
            SAMPLE_JPEG,
            "Broiler",
            "Feather appearance changed",
            "about two days",
        )
        first = submit_case(*arguments, consent_to_process=True, consent_to_retain=True, client_case_id=client_case_id)
        repeated = submit_case(*arguments, consent_to_process=True, consent_to_retain=True, client_case_id=client_case_id)
        self.assertEqual(first["observation_id"], repeated["observation_id"])
        self.assertFalse(first["duplicate"])
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(len(list(self.upload_directory.iterdir())), 1)
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM image_observations").fetchone()[0], 1)

    def test_reusing_client_case_id_with_changed_payload_is_a_conflict(self) -> None:
        client_case_id = str(uuid.uuid4())
        submit_case(
            self.database, self.upload_directory, SAMPLE_JPEG, "Broiler",
            "Feather appearance changed", "about two days",
            consent_to_process=True, consent_to_retain=True, client_case_id=client_case_id,
        )
        with self.assertRaises(CaseConflict):
            submit_case(
                self.database, self.upload_directory, SAMPLE_JPEG, "Broiler",
                "Different symptoms under same ID", "about two days",
                consent_to_process=True, consent_to_retain=True, client_case_id=client_case_id,
            )
        self.assertEqual(len(list(self.upload_directory.iterdir())), 1)
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM image_observations").fetchone()[0], 1)

    def test_concurrent_duplicate_submissions_store_one_case_and_one_image(self) -> None:
        client_case_id = str(uuid.uuid4())

        def submit() -> dict:
            return submit_case(
                self.database,
                self.upload_directory,
                SAMPLE_JPEG,
                "Broiler",
                "Concurrent duplicate test",
                "test duration",
                consent_to_process=True,
                consent_to_retain=True,
                client_case_id=client_case_id,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            cases = list(executor.map(lambda _: submit(), range(2)))
        self.assertEqual(cases[0]["observation_id"], cases[1]["observation_id"])
        self.assertEqual(len(list(self.upload_directory.iterdir())), 1)
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM image_observations").fetchone()[0], 1)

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
        self.assertIn("possible_visual_findings", result)
        self.assertIn("image_quality_status", result)

    def test_low_detail_image_is_rejected_before_model_inference(self) -> None:
        path = self.root / "small.jpg"
        path.write_bytes(SAMPLE_JPEG)
        adapter = FakeVisionAdapter({"findings": [{"label": "PLACEHOLDER", "confidence": 0.9}]})
        result = analyze_case(
            case_reference="VS-test",
            species="Chicken",
            poultry_type="Broiler",
            image_path=path,
            knowledge=[],
            model_adapter=adapter,
        )
        self.assertEqual(result["image_quality_status"], "retake_needed")
        self.assertEqual(adapter.calls, 0)
        self.assertEqual(result["possible_visual_findings"], [])

    def test_model_findings_are_possible_visual_patterns_with_uncertainty_and_sources(self) -> None:
        path = self.root / "large.jpg"
        path.write_bytes(large_jpeg())
        guidance = "PLACEHOLDER: ask a veterinarian to assess this observation."
        knowledge = [{
            "content_id": 9,
            "content_code": "PLACEHOLDER-9",
            "seek_vet_guidance": guidance,
            "sources": [{"title": "PLACEHOLDER source", "url": "https://example.invalid/source"}],
        }]
        adapter = FakeVisionAdapter({
            "findings": [{"label": "feather appearance pattern", "confidence": 0.72}],
            "uncertainty": "PLACEHOLDER uncertainty",
        })
        result = analyze_case(
            case_reference="VS-test",
            species="Chicken",
            poultry_type="Broiler",
            image_path=path,
            knowledge=knowledge,
            model_adapter=adapter,
        )
        self.assertEqual(result["analysis_status"], "completed")
        self.assertEqual(result["possible_visual_findings"][0]["confidence"], 0.72)
        self.assertEqual(result["prediction_confidence"][0]["score"], 0.72)
        self.assertIn("not a disease probability", result["possible_visual_findings"][0]["confidence_semantics"])
        self.assertEqual(result["source_references"][0]["title"], "PLACEHOLDER source")
        self.assertIn(guidance, result["recommended_next_steps"])
        self.assertEqual(result["diagnosis_status"], "not_confirmed")
        self.assertIsNone(result["confidence_score"])

    def test_unfamiliar_input_is_returned_as_uncertain_without_findings(self) -> None:
        path = self.root / "large.jpg"
        path.write_bytes(large_jpeg())
        adapter = FakeVisionAdapter({
            "supported_input": False,
            "uncertainty": "Outside supported scope.",
            "findings": [{"label": "should be ignored", "confidence": 1.0}],
        })
        result = analyze_case(
            case_reference="VS-test",
            species="Chicken",
            poultry_type="Broiler",
            image_path=path,
            knowledge=[],
            model_adapter=adapter,
        )
        self.assertEqual(result["analysis_status"], "analysis_unavailable")
        self.assertEqual(result["possible_visual_findings"], [])
        self.assertEqual(result["uncertainty"], "Outside supported scope.")

    def test_model_adapter_failure_keeps_case_analysis_unavailable(self) -> None:
        path = self.root / "large.jpg"
        path.write_bytes(large_jpeg())

        class BrokenAdapter:
            model_name = "PLACEHOLDER broken"
            model_version = "test"

            def analyze(self, image_path, species, poultry_type):
                raise RuntimeError("PLACEHOLDER failure")

        result = analyze_case(
            case_reference="VS-test",
            species="Chicken",
            poultry_type="Broiler",
            image_path=path,
            knowledge=[],
            model_adapter=BrokenAdapter(),
        )
        self.assertEqual(result["analysis_status"], "analysis_unavailable")
        self.assertEqual(result["possible_visual_findings"], [])
        self.assertEqual(result["model_name"], "PLACEHOLDER broken")

    def test_optional_adapter_metadata_and_result_are_persisted(self) -> None:
        adapter = FakeVisionAdapter({"findings": [{"label": "feather appearance pattern", "confidence": 0.6}]})
        case = submit_case(
            self.database,
            self.upload_directory,
            large_jpeg(),
            "Layer",
            "PLACEHOLDER observation",
            "PLACEHOLDER duration",
            consent_to_process=True,
            consent_to_retain=True,
            model_adapter=adapter,
        )
        with sqlite3.connect(self.database) as connection:
            row = connection.execute(
                "SELECT image_quality_status, model_name, model_version, analysis_status "
                "FROM image_observations WHERE observation_id = ?",
                (case["observation_id"],),
            ).fetchone()
        self.assertEqual(row, ("usable", adapter.model_name, adapter.model_version, "completed"))
        self.assertEqual(case["analysis"]["case_reference"], f"VS-{case['observation_id']}")
        self.assertEqual(adapter.calls, 1)

    def test_quality_assessment_does_not_claim_to_measure_blur_or_lighting(self) -> None:
        path = self.root / "large.jpg"
        path.write_bytes(large_jpeg())
        report = assess_image_quality(path)
        self.assertEqual(report["status"], "usable")
        self.assertTrue(any("Blur" in item for item in report["limitations"]))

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
