"""Store poultry observation cases and prepare safe, model-ready analysis data."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from image_uploads import store_image
from search import search_approved


ANIMAL_TYPES = ("Broiler", "Layer", "Chick", "Local chicken", "Other poultry")
MAX_SYMPTOM_LENGTH = 2000
MAX_DURATION_LENGTH = 100
NO_MODEL_MESSAGE = (
    "The image has not been analysed because a vision model is not connected. "
    "A photo and description are not enough to confirm a diagnosis. Contact a "
    "registered veterinarian for an assessment, especially if you are concerned."
)


class CaseError(ValueError):
    """Raised when submitted case information is incomplete or invalid."""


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
            "sources": sources_by_id[int(item["content_id"])],
        }
        for item in matches
    ]


def build_analysis_result(knowledge: list[dict[str, Any]]) -> dict[str, Any]:
    """Return an explicit unavailable result without inventing image findings."""
    result = {
        "analysis_status": "analysis_unavailable",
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
    validate_analysis_result(result)
    return result


def validate_analysis_result(result: dict[str, Any]) -> None:
    """Reject any attempt to mark an unverified model result as confirmed."""
    if result.get("diagnosis_status") in {"confirmed", "veterinarian_confirmed"}:
        if not result.get("veterinarian_verified") or not result.get("verified_by_veterinarian"):
            raise ValueError("A diagnosis cannot be confirmed without veterinarian verification.")
    if result.get("analysis_status") == "analysis_unavailable":
        if result.get("possible_diseases") is not None:
            raise ValueError("Unavailable analysis cannot contain possible diseases.")
        if result.get("confidence_score") is not None:
            raise ValueError("Unavailable analysis cannot contain a confidence score.")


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
) -> dict[str, Any]:
    """Save an image case, attach approved references, and record unavailable AI."""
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

    image_key = store_image(image_data, upload_directory)
    try:
        query = " ".join(part for part in (animal_type, symptoms) if part)
        knowledge = find_supporting_knowledge(database, query)
        result = build_analysis_result(knowledge)
        with sqlite3.connect(database) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            cursor = connection.execute(
                "INSERT INTO image_observations "
                "(animal_group, bird_type, visible_symptoms, affected_duration, "
                "image_category, image_storage_key, consent_to_process, consent_to_retain, "
                "analysis_status, analysis_result_json, limitations_shown, escalation_message) "
                "VALUES ('poultry', ?, ?, ?, 'farmer_upload', ?, 1, 1, ?, ?, ?, ?)",
                (
                    animal_type,
                    symptoms or None,
                    duration or None,
                    image_key,
                    result["analysis_status"],
                    json.dumps(result, ensure_ascii=False),
                    "No image analysis was performed; ordinary photos cannot confirm a disease.",
                    NO_MODEL_MESSAGE,
                ),
            )
            observation_id = int(cursor.lastrowid)
            for item in knowledge:
                connection.execute(
                    "INSERT INTO image_observation_content (observation_id, content_id) VALUES (?, ?)",
                    (observation_id, item["content_id"]),
                )
    except Exception:
        (upload_directory / image_key).unlink(missing_ok=True)
        raise

    return {
        "observation_id": observation_id,
        "image_storage_key": image_key,
        "animal_type": animal_type,
        "visible_symptoms": symptoms,
        "affected_duration": duration,
        "analysis": result,
    }
