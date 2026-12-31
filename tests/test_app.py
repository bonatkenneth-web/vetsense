import json
import sqlite3
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from http.server import HTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import _page, check_database, make_handler, parse_multipart_form


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
SAMPLE_JPEG = (
    b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00\x00\xff\xd9"
)


def multipart_case(client_case_id: str | None, symptoms: str) -> tuple[str, bytes]:
    boundary = "VetSenseSyncBoundary"
    fields = {
        "animal_type": "Broiler",
        "visible_symptoms": symptoms,
        "affected_duration": "test duration",
        "consent_to_process": "yes",
        "consent_to_retain": "yes",
    }
    if client_case_id is not None:
        fields["client_case_id"] = client_case_id
    parts = []
    for name, value in fields.items():
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
        )
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"synthetic.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode()
        + SAMPLE_JPEG + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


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
        self.assertIn("Save on this device, then submit", body)
        self.assertIn('id="local-case-list"', body)
        self.assertIn("before submission", body)
        self.assertIn('name="viewport"', body)
        self.assertIn('src="/app.js"', body)
        self.assertIn("cannot confirm a disease", body)

    def test_sync_api_acknowledges_duplicate_and_rejects_changed_payload(self) -> None:
        upload_directory = Path(self.temp_dir.name) / "uploads"
        server = HTTPServer(("127.0.0.1", 0), make_handler(self.database, upload_directory))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        client_case_id = str(uuid.uuid4())
        try:
            base_url = f"http://127.0.0.1:{server.server_port}/api/sync"

            def post(symptoms: str) -> dict:
                content_type, data = multipart_case(client_case_id, symptoms)
                request = Request(base_url, data=data, headers={"Content-Type": content_type}, method="POST")
                with urlopen(request) as response:
                    return json.loads(response.read())

            first = post("PLACEHOLDER sync test symptoms")
            repeated = post("PLACEHOLDER sync test symptoms")
            self.assertEqual(first["status"], "acknowledged")
            self.assertFalse(first["duplicate"])
            self.assertTrue(repeated["duplicate"])
            self.assertEqual(first["observation_id"], repeated["observation_id"])
            with self.assertRaises(HTTPError) as raised:
                post("Changed content using the same ID")
            conflict_response = raised.exception
            self.assertEqual(conflict_response.code, 409)
            with conflict_response:
                conflict_message = json.loads(conflict_response.read())["error"]
            self.assertIn("different case data", conflict_message)
            with sqlite3.connect(self.database) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM image_observations").fetchone()[0], 1)
            self.assertEqual(len(list(upload_directory.iterdir())), 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_local_app_serves_offline_shell_assets(self) -> None:
        server = HTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.database, Path(self.temp_dir.name) / "uploads"),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            with urlopen(f"{base_url}/service-worker.js") as response:
                worker = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get("Service-Worker-Allowed"), "/")
                self.assertIn("vetsense-shell-v4", worker)
                self.assertIn("addEventListener(\"sync\"", worker)
            with urlopen(base_url) as response:
                policy = response.headers.get("Content-Security-Policy", "")
                self.assertIn("connect-src 'self'", policy)
            with urlopen(f"{base_url}/offline.html") as response:
                offline_page = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertIn("You can create a case and save it in this browser", offline_page)
                self.assertIn('<form action="/api/sync"', offline_page)
                self.assertIn('name="visible_symptoms"', offline_page)
                self.assertIn('name="image"', offline_page)
            with urlopen(f"{base_url}/app.js") as response:
                self.assertEqual(response.status, 200)
                self.assertIn("serviceWorker.register", response.read().decode("utf-8"))
            with urlopen(f"{base_url}/local-cases.js") as response:
                self.assertEqual(response.status, 200)
                self.assertIn("indexedDB.open", response.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_legacy_submit_endpoint_remains_available_for_existing_clients(self) -> None:
        upload_directory = Path(self.temp_dir.name) / "legacy-uploads"
        server = HTTPServer(("127.0.0.1", 0), make_handler(self.database, upload_directory))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            content_type, data = multipart_case(None, "PLACEHOLDER legacy endpoint test")
            request = Request(
                f"http://127.0.0.1:{server.server_port}/submit",
                data=data,
                headers={"Content-Type": content_type},
                method="POST",
            )
            with urlopen(request) as response:
                body = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertIn("Case reference:", body)
                self.assertIn("text/html", response.headers.get("Content-Type", ""))
            with sqlite3.connect(self.database) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM image_observations").fetchone()[0], 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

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
