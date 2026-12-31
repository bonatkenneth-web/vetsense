"""Run the local, standard-library VetSense poultry image submission app."""

from __future__ import annotations

import argparse
import html
import json
import sqlite3
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from case_analysis import ANIMAL_TYPES, CaseConflict, CaseError, submit_case
from image_uploads import MAX_IMAGE_BYTES


ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "vetsense.db"
DEFAULT_UPLOAD_DIRECTORY = ROOT / "data" / "uploads"
MAX_REQUEST_BYTES = MAX_IMAGE_BYTES + 128 * 1024


def _page(message: str = "", case: dict[str, Any] | None = None) -> str:
    error = f'<p class="error" role="alert">{html.escape(message)}</p>' if message else ""
    result = ""
    if case:
        analysis = case["analysis"]
        resources = ""
        knowledge = analysis.get("supporting_approved_knowledge", analysis.get("supporting_veterinary_information", []))
        for item in knowledge:
            title = html.escape(str(item.get("title") or "Approved learning resource"))
            detail = html.escape(str(item.get("summary") or item.get("body") or ""))
            source_html = ""
            for source in item.get("sources", []):
                source_title = html.escape(str(source.get("title") or "Source"))
                url = str(source.get("url") or "")
                if url.startswith(("https://", "http://")):
                    source_html += (
                        f'<li><a href="{html.escape(url, quote=True)}" '
                        f'rel="noopener noreferrer">{source_title}</a></li>'
                    )
                else:
                    source_html += f"<li>{source_title}</li>"
            sources = f"<ul>{source_html}</ul>" if source_html else ""
            resources += f"<article><h3>{title}</h3><p>{detail}</p>{sources}</article>"
        if not resources:
            resources = "<p>No matching approved learning material was found for these details.</p>"
        findings = ""
        for item in analysis.get("possible_visual_findings", []):
            label = html.escape(str(item.get("label") or "Possible visual pattern"))
            score = item.get("confidence")
            score_text = (
                f"<p>Model score: {html.escape(str(score))} "
                "(not a disease probability; not clinically calibrated).</p>"
                if score is not None else "<p>Model confidence is unavailable.</p>"
            )
            uncertainty = html.escape(str(item.get("uncertainty") or analysis.get("uncertainty") or "Uncertain"))
            findings += f"<li><strong>Possible visual pattern:</strong> {label}{score_text}<p>{uncertainty}</p></li>"
        if findings:
            findings_html = f"<h3>Possible visual findings</h3><ul>{findings}</ul>"
        else:
            findings_html = "<p><strong>No visual findings or disease possibilities were generated.</strong></p>"
        quality = html.escape(str(analysis.get("image_quality_status") or "uncertain"))
        uncertainty_text = html.escape(str(analysis.get("uncertainty") or ""))
        model_identity = ""
        if analysis.get("model_name"):
            model_identity = html.escape(str(analysis["model_name"]))
            if analysis.get("model_version"):
                model_identity += " " + html.escape(str(analysis["model_version"]))
            model_identity = f"<p>Model: {model_identity}</p>"
        limitations = "".join(f"<li>{html.escape(str(item))}</li>" for item in analysis.get("limitations", []))
        next_steps = "".join(f"<li>{html.escape(str(item))}</li>" for item in analysis.get("recommended_next_steps", []))
        model_title = "Image analysis unavailable" if analysis.get("analysis_status") != "completed" else "Model output for review"
        result = f"""
        <section class="result" aria-labelledby="result-title">
          <p class="case-id">Case reference: {html.escape(str(analysis.get('case_reference') or case['observation_id']))}</p>
          <h2 id="result-title">{model_title}</h2>
          <p>{html.escape(analysis['message'])}</p>
          {model_identity}
          <p>Image quality status: {quality}. This check does not assess blur, lighting, or whether the relevant area is visible.</p>
          {findings_html}
          {f'<p>Uncertainty: {uncertainty_text}</p>' if uncertainty_text else ''}
          {f'<h3>Limitations</h3><ul>{limitations}</ul>' if limitations else ''}
          {f'<h3>Recommended next steps</h3><ul>{next_steps}</ul>' if next_steps else ''}
          <h3>Approved learning resources that may be relevant</h3>
          <p>These resources are educational and do not diagnose the animal.</p>
          {resources}
        </section>"""

    options = "".join(
        f'<option value="{html.escape(item, quote=True)}">{html.escape(item)}</option>'
        for item in ANIMAL_TYPES
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Submit a poultry photo for safe educational support.">
  <script src="/local-cases.js" defer></script>
  <script src="/app.js" defer></script>
  <title>VetSense poultry observation</title>
  <style>
    :root {{ color-scheme: light; font-family: system-ui, sans-serif; color: #17231c; background: #f2f6f1; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; padding: 1rem; }}
    main {{ max-width: 42rem; margin: 0 auto; }}
    header {{ padding: 1.25rem 0 .5rem; }}
    h1 {{ margin-bottom: .35rem; font-size: clamp(1.7rem, 7vw, 2.4rem); }}
    .intro {{ color: #435248; line-height: 1.5; }}
    form, .result {{ background: white; border: 1px solid #d5dfd6; border-radius: 1rem; padding: 1.15rem; }}
    label {{ display: block; font-weight: 650; margin: 1rem 0 .4rem; }}
    input, select, textarea {{ width: 100%; padding: .8rem; border: 1px solid #87968b; border-radius: .55rem; font: inherit; }}
    textarea {{ min-height: 7rem; resize: vertical; }}
    input[type="checkbox"] {{ width: auto; min-width: 1.2rem; min-height: 1.2rem; margin: .1rem .65rem 0 0; }}
    .consent {{ display: flex; align-items: flex-start; font-weight: 450; line-height: 1.45; }}
    button {{ width: 100%; border: 0; border-radius: .6rem; padding: .95rem; margin-top: 1.25rem; color: white; background: #17653c; font: inherit; font-weight: 700; }}
    button:focus, input:focus, select:focus, textarea:focus {{ outline: 3px solid #e2a500; outline-offset: 2px; }}
    .error {{ background: #fff1f0; border-left: 4px solid #9d2d24; padding: .8rem; }}
    .notice {{ background: #e9f1e9; padding: .85rem; border-radius: .5rem; line-height: 1.45; }}
    .result {{ margin: 1.2rem 0; }}
    .case-id {{ color: #435248; }}
    article {{ border-top: 1px solid #d5dfd6; padding-top: .5rem; }}
    footer {{ color: #435248; font-size: .92rem; line-height: 1.5; padding: 1rem .2rem; }}
  </style>
</head>
<body><main>
  <header>
    <h1>Share a poultry observation</h1>
    <p class="intro">Tell us what you can see and upload a clear photo. This tool provides educational information, not a diagnosis.</p>
  </header>
  {error}
  {result}
    <form action="/api/sync" method="post" enctype="multipart/form-data">
    <label for="animal_type">Type of poultry</label>
    <select id="animal_type" name="animal_type" required><option value="">Choose one</option>{options}</select>

    <label for="image">Photo (JPG or PNG, up to 8 MB)</label>
    <input id="image" name="image" type="file" accept="image/jpeg,image/png,.jpg,.jpeg,.png" required>
    <p>Use good light and do not delay veterinary care to take a photo. Leave people and personal details out of the image.</p>

    <label for="symptoms">What visible changes have you noticed?</label>
    <textarea id="symptoms" name="visible_symptoms" maxlength="2000" required></textarea>

    <label for="duration">How long have you noticed the changes?</label>
    <input id="duration" name="affected_duration" maxlength="100" required>

    <label class="consent"><input type="checkbox" name="consent_to_process" value="yes" required>
      I agree to have this image processed for this case.</label>
    <label class="consent"><input type="checkbox" name="consent_to_retain" value="yes" required>
      I agree that the image will be stored with this case on this device.</label>

    <p class="notice">A photo cannot confirm a disease. VetSense does not provide medicine or treatment instructions. Contact a registered veterinarian for an assessment.</p>
    <button id="submit-case" type="submit">Save on this device, then submit</button>
  </form>
  <section aria-labelledby="local-cases-title">
    <h2 id="local-cases-title">Cases saved in this browser</h2>
    <p>Case details and photos are saved in this browser before submission. Browser storage is not encrypted and can be cleared in browser settings. Use a device and browser profile you control.</p>
    <p id="local-case-status" role="status" aria-live="polite">Loading saved cases…</p>
    <div id="local-case-list"></div>
  </section>
  <section id="server-result" aria-live="polite"></section>
  <noscript><p class="notice">JavaScript is required to save a case locally before submission. No case will be sent unless local saving is available.</p></noscript>
  <footer>Submissions are stored in this local project database and upload folder. Keep this app on a trusted device.</footer>
</main></body></html>"""


def parse_multipart_form(content_type: str, raw: bytes) -> tuple[dict[str, str], bytes | None]:
    """Decode the small multipart form used by the local submission page."""
    if not content_type.lower().startswith("multipart/form-data;"):
        raise ValueError("The form data could not be read. Please try again.")
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii") + raw
    )
    if not message.is_multipart():
        raise ValueError("The submitted form was not valid.")

    fields: dict[str, str] = {}
    image_data: bytes | None = None
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        if name == "image":
            image_data = payload
        else:
            charset = part.get_content_charset() or "utf-8"
            try:
                fields[name] = payload.decode(charset).strip()
            except (LookupError, UnicodeDecodeError):
                fields[name] = payload.decode("utf-8", errors="replace").strip()
    return fields, image_data


def make_handler(
    database: Path,
    upload_directory: Path,
    model_adapter: Any | None = None,
) -> type[BaseHTTPRequestHandler]:
    class VetSenseHandler(BaseHTTPRequestHandler):
        server_version = "VetSenseLocal/1.0"

        def _respond(self, status: int, body: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def _respond_asset(self, asset_path: Path, content_type: str, *, service_worker: bool = False) -> None:
            try:
                payload = asset_path.read_bytes()
            except OSError:
                self._respond(404, _page("Page not found."))
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache")
            if service_worker:
                self.send_header("Service-Worker-Allowed", "/")
            self.end_headers()
            self.wfile.write(payload)

        def _respond_json(self, status: int, value: dict[str, Any]) -> None:
            payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            assets = {
                "/app.js": (ROOT / "web" / "app.js", "text/javascript; charset=utf-8", False),
                "/local-cases.js": (ROOT / "web" / "local-cases.js", "text/javascript; charset=utf-8", False),
                "/service-worker.js": (ROOT / "web" / "service-worker.js", "text/javascript; charset=utf-8", True),
                "/offline.html": (ROOT / "web" / "offline.html", "text/html; charset=utf-8", False),
            }
            if path in assets:
                asset_path, content_type, service_worker = assets[path]
                self._respond_asset(asset_path, content_type, service_worker=service_worker)
                return
            if path != "/":
                self._respond(404, _page("Page not found."))
                return
            self._respond(200, _page())

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            is_sync_api = path == "/api/sync"
            if path not in {"/submit", "/api/sync"}:
                self._respond(404, _page("Page not found."))
                return

            def send_error(status: int, message: str) -> None:
                if is_sync_api:
                    self._respond_json(status, {"error": message})
                else:
                    self._respond(status, _page(message))

            content_type = self.headers.get("Content-Type", "")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0:
                send_error(400, "The form was empty. Please try again.")
                return
            if length > MAX_REQUEST_BYTES:
                send_error(413, "The upload is too large. Image files must be 8 MB or smaller.")
                return

            raw = self.rfile.read(length)
            try:
                fields, image_data = parse_multipart_form(content_type, raw)
            except ValueError as error:
                send_error(400, str(error))
                return
            if image_data is None:
                send_error(400, "Choose a photo before submitting the case.")
                return
            client_case_id = fields.get("client_case_id")
            if is_sync_api and not client_case_id:
                send_error(400, "A client case ID is required for synchronization.")
                return
            try:
                case = submit_case(
                    database,
                    upload_directory,
                    image_data,
                    fields.get("animal_type", ""),
                    fields.get("visible_symptoms", ""),
                    fields.get("affected_duration", ""),
                    consent_to_process=fields.get("consent_to_process") == "yes",
                    consent_to_retain=fields.get("consent_to_retain") == "yes",
                    model_adapter=model_adapter,
                    client_case_id=client_case_id,
                )
            except CaseConflict as error:
                send_error(409, str(error))
                return
            except (CaseError, ValueError) as error:
                send_error(400, str(error))
                return
            except (OSError, sqlite3.Error, FileNotFoundError) as error:
                self.log_error("Case submission failed: %s", error)
                send_error(500, "The case could not be saved. Please try again or contact a veterinarian directly.")
                return
            if is_sync_api:
                result_html = _page(case=case) if case.get("analysis") else ""
                self._respond_json(200, {
                    "status": "acknowledged",
                    "duplicate": bool(case.get("duplicate")),
                    "observation_id": case["observation_id"],
                    "case_reference": f"VS-{case['observation_id']}",
                    "analysis": case.get("analysis"),
                    "result_html": result_html,
                })
                return
            self._respond(200, _page(case=case))

        def log_message(self, format: str, *args: Any) -> None:
            # Avoid logging submitted symptoms or image metadata in terminal logs.
            super().log_message(format, *args)

    return VetSenseHandler


def check_database(database: Path) -> None:
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}. Run python3 migrate.py first.")
    with sqlite3.connect(database) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(image_observations)")}
    required = {
        "visible_symptoms", "affected_duration", "image_quality_status",
        "model_name", "model_version", "analysis_status", "analysis_result_json",
        "client_case_id", "sync_payload_sha256",
    }
    if not required.issubset(columns):
        raise RuntimeError("Case fields are missing. Run python3 migrate.py before starting the app.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    parser.add_argument("--uploads", type=Path, default=DEFAULT_UPLOAD_DIRECTORY, help="Private upload directory")
    parser.add_argument("--host", default="127.0.0.1", help="Listen address (default is local device only)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    check_database(args.db)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.db, args.uploads))
    print(f"VetSense local app: http://{args.host}:{args.port}")
    print("Stop with Ctrl+C. Do not expose this prototype to the public internet.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping VetSense local app.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
