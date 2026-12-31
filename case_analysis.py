"""Store poultry observation cases and prepare safe, model-ready analysis data."""

from __future__ import annotations

import json
import hashlib
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from analysis_service import NO_MODEL_MESSAGE, analyze_case, validate_analysis_result as _validate_analysis_result
from image_uploads import store_image
from search import search_approved


ANIMAL_TYPES = ("Broiler", "Layer", "Chick", "Local chicken", "Other poultry")
MAX_SYMPTOM_LENGTH = 2000
MAX_DURATION_LENGTH = 100
class CaseError(ValueError):
    """Raised when submitted case information is incomplete or invalid."""


class CaseConflict(CaseError):
    """Raised when a client case ID is reused with different case data."""


def _payload_digest(
    image_data: bytes,
    animal_type: str,
    symptoms: str,
    duration: str,
) -> str:
    digest = hashlib.sha256()
    for value in (animal_type.encode("utf-8"), symptoms.encode("utf-8"), duration.encode("utf-8"), image_data):
        digest.update(len(value).to_bytes(8, "big"))
        digest.update(value)
    return digest.hexdigest()


def _existing_client_case(database: Path, client_case_id: str, payload_digest: str) -> dict[str, Any] | None:
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT observation_id, image_storage_key, bird_type, visible_symptoms, "
            "affected_duration, sync_payload_sha256, analysis_result_json "
            "FROM image_observations WHERE client_case_id = ?",
            (client_case_id,),
        ).fetchone()
    if row is None:
        return None
    if row[5] != payload_digest:
        raise CaseConflict("This case ID was already used for different case data.")
    try:
        analysis = json.loads(row[6]) if row[6] else None
    except (TypeError, json.JSONDecodeError):
        analysis = None
    return {
        "observation_id": int(row[0]),
        "image_storage_key": row[1],
        "animal_type": row[2],
        "visible_symptoms": row[3] or "",
        "affected_duration": row[4] or "",
        "analysis": analysis,
        "client_case_id": client_case_id,
        "duplicate": True,
    }


def find_supporting_knowledge(database: Path, query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Find approved content and preserve its registered source references."""
    if limit < 1:
        return []
    matches: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    searches = [query] + [word for word in query.split() if len(word) >= 3]
    for search_text in searches:
        for item in search_approved(database, search_text):
            content_id = int(item["content_id"])
            if content_id not in seen_ids:
                matches.append(item)
                seen_ids.add(content_id)
                if len(matches) >= limit:
                    break
        if len(matches) >= limit:
            break
    if not matches:
        return []

    ids = [int(item["content_id"]) for item in matches]
    placeholders = ",".join("?" for _ in ids)
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        source_rows = connection.execute(
            "SELECT cs.content_id, s.title, s.organisation_or_author, s.url, "
            "s.publication_date, s.access_date FROM content_sources cs "
            "JOIN sources s ON s.source_id = cs.source_id "
            f"WHERE cs.content_id IN ({placeholders}) ORDER BY s.title COLLATE NOCASE",
            ids,
        ).fetchall()
    sources_by_id: dict[int, list[dict[str, Any]]] = {content_id: [] for content_id in ids}
    for row in source_rows:
        sources_by_id[int(row["content_id"])].append(
            {key: row[key] for key in row.keys() if key != "content_id"}
        )

    return [
        {
            "content_id": int(item["content_id"]),
            "content_code": item["content_code"],
            "title": item["title"],
            "version": int(item["version"]),
            "summary": item["summary"],
            "body": item["body"],
            "visible_features": item["visible_features"],
            "limitations": item["limitations"],
            "seek_vet_guidance": item["seek_vet_guidance"],
            "sources": sources_by_id[int(item["content_id"])],
        }
        for item in matches
    ]


def build_analysis_result(knowledge: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the compatibility unavailable result used without an image adapter."""
    result = {
        "case_reference": None,
        "species": "Chicken",
        "poultry_type": None,
        "analysis_status": "analysis_unavailable",
        "image_quality_status": "uncertain",
        "image_quality": {"status": "uncertain", "checks": [], "limitations": ["No image-quality assessment was supplied."]},
        "model_name": None,
        "model_version": None,
        "possible_visual_findings": [],
        "prediction_confidence": None,
        "uncertainty": "No vision model is connected.",
        "supporting_approved_knowledge": knowledge,
        "source_references": [
            {"title": source.get("title"), "url": source.get("url"), "content_id": item.get("content_id"), "content_code": item.get("content_code")}
            for item in knowledge for source in item.get("sources", [])
        ],
        "limitations": [
            "An ordinary image cannot confirm a disease or reveal microscopic disease.",
            "No image model is connected; no visual finding was generated.",
        ],
        "model_connected": False,
        "message": NO_MODEL_MESSAGE,
        "possible_diseases": None,
        "observed_visual_symptoms": None,
        "confidence_score": None,
        "supporting_veterinary_information": knowledge,
        "recommended_next_steps": [
            "Contact a registered veterinarian for an assessment. The image has not been interpreted by this prototype."
        ],
        "urgency_level": "not_assessed",
        "veterinary_referral_recommended": True,
        "diagnosis_status": "not_confirmed",
    }
    _validate_analysis_result(result)
    return result


def validate_analysis_result(result: dict[str, Any]) -> None:
    """Keep the Phase 2 entry point while using Phase 4 validation rules."""
    _validate_analysis_result(result)


def submit_case(
    database: Path,
    upload_directory: Path,
    image_data: bytes,
    animal_type: str,
    visible_symptoms: str,
    affected_duration: str,
    *,
    consent_to_process: bool,
    consent_to_retain: bool,
    model_adapter: Any | None = None,
    client_case_id: str | None = None,
) -> dict[str, Any]:
    """Save a case and run optional model analysis through the Phase 4 service."""
    animal_type = animal_type.strip()
    symptoms = visible_symptoms.strip()
    duration = affected_duration.strip()
    if animal_type not in ANIMAL_TYPES:
        raise CaseError("Choose one of the listed poultry types.")
    if len(symptoms) > MAX_SYMPTOM_LENGTH:
        raise CaseError("The symptom description must be 2,000 characters or fewer.")
    if len(duration) > MAX_DURATION_LENGTH:
        raise CaseError("The duration must be 100 characters or fewer.")
    if not consent_to_process or not consent_to_retain:
        raise CaseError("Consent to process and store the image is required to submit this case.")
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}. Run migrate.py first.")

    if client_case_id is not None:
        try:
            client_case_id = str(uuid.UUID(client_case_id))
        except (ValueError, AttributeError) as error:
            raise CaseError("The client case ID is invalid.") from error
    payload_digest = _payload_digest(image_data, animal_type, symptoms, duration)
    if client_case_id:
        existing = _existing_client_case(database, client_case_id, payload_digest)
        if existing is not None:
            return existing

    image_key = store_image(image_data, upload_directory)
    try:
        query = " ".join(part for part in (animal_type, symptoms) if part)
        knowledge = find_supporting_knowledge(database, query)
        with sqlite3.connect(database) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            cursor = connection.execute(
                "INSERT INTO image_observations "
                "(animal_group, bird_type, visible_symptoms, affected_duration, "
                "image_category, image_storage_key, consent_to_process, consent_to_retain, "
                "analysis_status, limitations_shown, escalation_message, client_case_id, sync_payload_sha256) "
                "VALUES ('poultry', ?, ?, ?, 'farmer_upload', ?, 1, 1, 'pending', ?, ?, ?, ?)",
                (
                    animal_type,
                    symptoms or None,
                    duration or None,
                    image_key,
                    "No image analysis was performed; ordinary photos cannot confirm a disease.",
                    NO_MODEL_MESSAGE,
                    client_case_id,
                    payload_digest if client_case_id else None,
                ),
            )
            observation_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError:
        (upload_directory / image_key).unlink(missing_ok=True)
        if client_case_id:
            existing = _existing_client_case(database, client_case_id, payload_digest)
            if existing is not None:
                return existing
        raise
    try:
        result = analyze_case(
            case_reference=f"VS-{observation_id}",
            species="Chicken",
            poultry_type=animal_type,
            image_path=upload_directory / image_key,
            knowledge=knowledge,
            model_adapter=model_adapter,
        )
        with sqlite3.connect(database) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                "UPDATE image_observations SET image_quality_status = ?, model_name = ?, model_version = ?, "
                "analysis_status = ?, analysis_result_json = ?, limitations_shown = ?, escalation_message = ? "
                "WHERE observation_id = ?",
                (
                    result["image_quality_status"],
                    result["model_name"],
                    result["model_version"],
                    result["analysis_status"],
                    json.dumps(result, ensure_ascii=False),
                    " ".join(result["limitations"]),
                    result["message"],
                    observation_id,
                ),
            )
            for item in knowledge:
                connection.execute(
                    "INSERT INTO image_observation_content (observation_id, content_id) VALUES (?, ?)",
                    (observation_id, item["content_id"]),
                )
    except Exception:
        (upload_directory / image_key).unlink(missing_ok=True)
        if "observation_id" in locals():
            try:
                with sqlite3.connect(database) as connection:
                    connection.execute(
                        "DELETE FROM image_observations WHERE observation_id = ? AND image_storage_key = ?",
                        (observation_id, image_key),
                    )
            except sqlite3.Error:
                pass
        raise

    return {
        "observation_id": observation_id,
        "image_storage_key": image_key,
        "animal_type": animal_type,
        "visible_symptoms": symptoms,
        "affected_duration": duration,
        "analysis": result,
        "client_case_id": client_case_id,
        "duplicate": False,
    }
