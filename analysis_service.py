"""Modular orchestration for safe poultry case analysis.

Inference is supplied through an optional adapter. This module has no model
dependency and returns an unavailable result when no adapter is connected.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Protocol

from image_quality import assess_image_quality


NO_MODEL_MESSAGE = (
    "The image has not been analysed because a vision model is not connected. "
    "A photo and description are not enough to confirm a diagnosis. Contact a "
    "registered veterinarian for an assessment, especially if you are concerned."
)
BASE_LIMITATIONS = [
    "An ordinary image cannot confirm a disease or reveal microscopic disease.",
    "Model findings, when available, are possible visual patterns and are not a diagnosis.",
    "Model confidence is not a disease probability and may be uncalibrated.",
]
VETERINARY_NEXT_STEP = "Contact a registered veterinarian for assessment, especially if the bird is worsening or you are concerned."


class VisionAdapter(Protocol):
    """Adapter contract for a future, separately validated vision model."""

    model_name: str
    model_version: str

    def analyze(self, image_path: Path, species: str, poultry_type: str) -> dict[str, Any]: ...


def _approved_next_steps(knowledge: list[dict[str, Any]]) -> list[str]:
    steps: list[str] = []
    for item in knowledge:
        text = (item.get("seek_vet_guidance") or "").strip()
        if text and text not in steps:
            steps.append(text)
    if VETERINARY_NEXT_STEP not in steps:
        steps.append(VETERINARY_NEXT_STEP)
    return steps


def _source_references(knowledge: list[dict[str, Any]]) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in knowledge:
        for source in item.get("sources", []):
            key = (str(source.get("title") or ""), str(source.get("url") or ""))
            if key in seen:
                continue
            seen.add(key)
            references.append({
                "title": source.get("title"),
                "organisation_or_author": source.get("organisation_or_author"),
                "url": source.get("url"),
                "content_id": item.get("content_id"),
                "content_code": item.get("content_code"),
            })
    return references


def _validate_model_output(output: dict[str, Any]) -> list[dict[str, Any]]:
    findings = output.get("findings", [])
    if not isinstance(findings, list):
        raise ValueError("Vision adapter findings must be a list.")
    validated: list[dict[str, Any]] = []
    for item in findings:
        if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not item["label"].strip():
            raise ValueError("Each model finding needs a non-empty label.")
        confidence = item.get("confidence")
        if confidence is not None and (
            isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence) or confidence < 0 or confidence > 1
        ):
            raise ValueError("Finding confidence must be a finite score from 0 to 1 or null.")
        validated.append({
            "label": item["label"].strip(),
            "confidence": confidence,
            "confidence_semantics": "model score for a possible visual pattern; not a disease probability",
            "uncertainty": item.get("uncertainty") or output.get("uncertainty") or "The score is not clinically calibrated.",
        })
    return validated


def analyze_case(
    *,
    case_reference: str,
    species: str,
    poultry_type: str,
    image_path: Path,
    knowledge: list[dict[str, Any]],
    model_adapter: VisionAdapter | None = None,
) -> dict[str, Any]:
    quality = assess_image_quality(image_path)
    findings: list[dict[str, Any]] = []
    model_name = model_version = None
    uncertainty = ""
    model_limitations: list[str] = []
    status = "analysis_unavailable"
    message = NO_MODEL_MESSAGE

    if quality["status"] == "unsupported":
        uncertainty = "The image format or file contents are unsupported."
        message = "The image could not be assessed. Please provide a valid JPEG or PNG and seek veterinary advice as needed."
    elif quality["status"] == "retake_needed":
        uncertainty = "The image dimensions are too limited for this prototype."
        message = "The image may not show enough detail. Retake it in good light and do not delay veterinary care."
    elif model_adapter is not None:
        try:
            model_name = str(model_adapter.model_name)
            model_version = str(model_adapter.model_version)
            if not model_name.strip() or not model_version.strip():
                raise ValueError("Vision adapter identity must include a model name and version.")
            output = model_adapter.analyze(image_path, species, poultry_type)
            if not isinstance(output, dict):
                raise ValueError("Vision adapter must return an object.")
            raw_limitations = output.get("limitations", [])
            if isinstance(raw_limitations, str):
                raw_limitations = [raw_limitations]
            model_limitations = [str(item) for item in raw_limitations]
            if output.get("supported_input") is False:
                uncertainty = str(output.get("uncertainty") or "This input is unfamiliar or outside the supported model scope.")
                message = "The image is outside the model's supported scope. No prediction was returned."
            else:
                findings = _validate_model_output(output)
                uncertainty = str(output.get("uncertainty") or ("Model output is not clinically validated." if findings else "The model returned no finding."))
                status = "completed"
                message = "Possible visual findings are shown for review. They are not a diagnosis."
        except Exception:
            findings = []
            status = "analysis_unavailable"
            uncertainty = "The vision adapter failed or returned invalid output."
            message = "The case was saved, but image analysis is unavailable. Contact a registered veterinarian for assessment."
            model_limitations = ["Adapter errors are not shown with submitted case details."]

    approved_limitations = [
        str(item["limitations"]).strip()
        for item in knowledge
        if isinstance(item.get("limitations"), str) and item["limitations"].strip()
    ]
    limitations = BASE_LIMITATIONS + quality["limitations"] + approved_limitations + model_limitations
    prediction_confidence = [
        {
            "finding_label": item["label"],
            "score": item["confidence"],
            "semantics": item["confidence_semantics"],
        }
        for item in findings
        if item["confidence"] is not None
    ] or None
    result = {
        "case_reference": case_reference,
        "species": species,
        "poultry_type": poultry_type,
        "analysis_status": status,
        "image_quality_status": quality["status"],
        "image_quality": quality,
        "model_name": model_name,
        "model_version": model_version,
        "possible_visual_findings": findings,
        "prediction_confidence": prediction_confidence,
        "uncertainty": uncertainty,
        "supporting_approved_knowledge": knowledge,
        "source_references": _source_references(knowledge),
        "limitations": list(dict.fromkeys(limitations)),
        "recommended_next_steps": _approved_next_steps(knowledge),
        "veterinary_referral_recommended": True,
        "diagnosis_status": "not_confirmed",
        "model_connected": model_adapter is not None,
        "message": message,
        # Backwards-compatible fields used by Phase 2 UI/tests.
        "possible_diseases": None,
        "observed_visual_symptoms": [item["label"] for item in findings] if findings else None,
        "confidence_score": None,
        "supporting_veterinary_information": knowledge,
        "urgency_level": "not_assessed",
    }
    validate_analysis_result(result)
    return result


def validate_analysis_result(result: dict[str, Any]) -> None:
    if result.get("diagnosis_status") in {"confirmed", "veterinarian_confirmed"}:
        if not result.get("veterinarian_verified") or not result.get("verified_by_veterinarian"):
            raise ValueError("A diagnosis cannot be confirmed without veterinarian verification.")
    if result.get("possible_diseases") is not None or result.get("confidence_score") is not None:
        raise ValueError("Disease predictions and disease probability scores are not supported.")
    if result.get("analysis_status") == "analysis_unavailable" and result.get("possible_visual_findings"):
        raise ValueError("Unavailable analysis cannot contain visual findings.")
    if result.get("image_quality_status") in {"unsupported", "retake_needed"} and result.get("possible_visual_findings"):
        raise ValueError("Unsupported or poor-detail images cannot contain model findings.")
