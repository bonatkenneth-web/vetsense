import sqlite3
import tempfile
import unittest
from pathlib import Path

from app import _page, check_database, parse_multipart_form


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"


class WebAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "web.db"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_home_page_is_mobile_friendly_and_explains_limits(self) -> None:
        body = _page()
        self.assertIn('name="visible_symptoms"', body)
        self.assertIn('name="affected_duration"', body)
        self.assertIn('name="image"', body)
        self.assertIn('name="viewport"', body)
        self.assertIn("cannot confirm a disease", body)

    def test_multipart_parser_reads_case_and_image_fields(self) -> None:
        boundary = "VetSenseBoundary123"
        fields = {
            "animal_type": "Broiler",
            "visible_symptoms": "PLACEHOLDER visible change",
            "affected_duration": "PLACEHOLDER duration",
            "consent_to_process": "yes",
            "consent_to_retain": "yes",
        }
        chunks = []
        for name, value in fields.items():
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
            )
        image = b"\xff\xd8PLACEHOLDER-IMAGE\xff\xd9"
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"../../unsafe.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode()
            + image
            + b"\r\n"
        )
        chunks.append(f"--{boundary}--\r\n".encode())
        parsed_fields, parsed_image = parse_multipart_form(
            f"multipart/form-data; boundary={boundary}", b"".join(chunks)
        )
        self.assertEqual(parsed_fields, fields)
        self.assertEqual(parsed_image, image)
        self.assertNotIn("filename", parsed_fields)

    def test_parser_rejects_non_multipart_content(self) -> None:
        with self.assertRaisesRegex(ValueError, "form data"):
            parse_multipart_form("text/plain", b"content")

    def test_result_page_says_analysis_is_unavailable_and_not_a_diagnosis(self) -> None:
        case = {
            "observation_id": 42,
            "analysis": {
                "analysis_status": "analysis_unavailable",
                "message": "No model is connected.",
                "supporting_veterinary_information": [],
            },
        }
        body = _page(case=case)
        self.assertIn("Case reference: 42", body)
        self.assertIn("Image analysis unavailable", body)
        self.assertIn("No visual findings or disease possibilities were generated", body)
        self.assertIn("No matching approved learning material", body)

    def test_result_page_labels_adapter_output_as_possible_visual_pattern(self) -> None:
        body = _page(case={
            "observation_id": 7,
            "analysis": {
                "analysis_status": "completed",
                "case_reference": "VS-7",
                "message": "Possible visual findings are shown for review.",
                "image_quality_status": "usable",
                "possible_visual_findings": [{
                    "label": "feather pattern",
                    "confidence": 0.6,
                    "uncertainty": "Not calibrated.",
                }],
                "limitations": ["Possible visual patterns are not diagnoses."],
                "recommended_next_steps": ["Contact a registered veterinarian."],
                "supporting_approved_knowledge": [],
            },
        })
        self.assertIn("Possible visual pattern:", body)
        self.assertIn("not a disease probability", body)
        self.assertIn("Contact a registered veterinarian.", body)

    def test_database_schema_check_passes(self) -> None:
        check_database(self.database)


if __name__ == "__main__":
    unittest.main()
