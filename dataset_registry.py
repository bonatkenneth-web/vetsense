"""Image dataset registry and fail-closed eligibility checks.

This module manages metadata only. It does not download datasets, create a
training export, or start model training. Every eligibility result is computed
from the current records and private file contents at the time of the request.
"""

from __future__ import annotations

import csv
import hashlib
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from auth_review import AuthorizationError, _principal_for_token


class RegistryError(ValueError):
    """Raised for invalid or inconsistent registry operations."""


PERMISSIONS = {"permitted", "permitted_with_conditions"}
PURPOSES = {"case_processing", "photo_upload", "future_ai_training"}
HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@contextmanager
def _database(database: Path):
    connection = sqlite3.connect(database, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _principal(connection: sqlite3.Connection, token: str, now: int):
    return _principal_for_token(connection, token, now)


def import_source_csv(database: Path, csv_path: Path) -> int:
    """Idempotently import public source metadata without changing review state."""
    count = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as source, _database(database) as connection:
        for row in csv.DictReader(source):
            dataset_id = row.get("dataset_id", "").strip()
            if not dataset_id:
                raise RegistryError("Each source row needs a dataset_id.")
            existing = connection.execute(
                "SELECT dataset_id FROM image_dataset_sources WHERE dataset_id=?", (dataset_id,)
            ).fetchone()
            if existing:
                # Imports update descriptive provenance, never rights decisions.
                connection.execute(
                    "UPDATE image_dataset_sources SET dataset_name=?, original_source_url=?, licence=?, "
                    "rights_terms_url=?, species=?, breed=?, disease_or_visual_category=?, image_modality=?, "
                    "reported_image_count=?, labels_summary=?, label_verification_status=?, collection_location=?, "
                    "source_version=?, last_reviewed_at=?, restrictions=?, notes=? WHERE dataset_id=?",
                    (row.get("dataset_name"), row.get("original_source_url"), row.get("licence"),
                     row.get("rights_terms_url"), row.get("species"), row.get("breed"),
                     row.get("disease_or_visual_category"), row.get("image_type"),
                     int(row["number_of_images"]) if row.get("number_of_images", "").isdigit() else None,
                     row.get("labels"), row.get("label_verification_status"), row.get("collection_location"),
                     row.get("dataset_version"), row.get("date_last_reviewed"),
                     row.get("data_use_eligibility_class") + "; " + row.get("rights_review_notes", ""),
                     row.get("notes"), dataset_id),
                )
            else:
                connection.execute(
                    "INSERT INTO image_dataset_sources (dataset_id,dataset_name,original_source_url,licence,"
                    "rights_terms_url,data_use_eligibility_class,access_permission_status,internal_research_status,"
                    "ml_training_status,validation_testing_status,commercial_model_use_status,"
                    "original_material_redistribution_status,trained_weights_distribution_status,legal_review_required,"
                    "rights_review_status,rights_conditions_satisfied,species,breed,disease_or_visual_category,"
                    "image_modality,reported_image_count,labels_summary,label_verification_status,collection_location,"
                    "source_version,last_reviewed_at,restrictions,notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (dataset_id, row.get("dataset_name"), row.get("original_source_url"), row.get("licence"),
                     row.get("rights_terms_url"), row.get("data_use_eligibility_class") or "E",
                     row.get("access_permission_status") or "unclear", row.get("internal_research_status") or "unclear",
                     row.get("ml_training_status") or "unclear", row.get("validation_testing_status") or "unclear",
                     row.get("commercial_model_use_status") or "unclear",
                     row.get("original_material_redistribution_status") or "unclear",
                     row.get("trained_weights_distribution_status") or "unclear",
                     1 if row.get("legal_review_required", "1").strip() == "1" else 0,
                     "unreviewed", 0, row.get("species"), row.get("breed"),
                     row.get("disease_or_visual_category"), row.get("image_type"),
                     int(row["number_of_images"]) if row.get("number_of_images", "").isdigit() else None,
                     row.get("labels"), row.get("label_verification_status"), row.get("collection_location"),
                     row.get("dataset_version"), row.get("date_last_reviewed"),
                     row.get("rights_review_notes"), row.get("notes")),
                )
            count += 1
    return count


def review_source_rights(
    database: Path, token: str, dataset_id: str, *, decision: str,
    rights_evidence_reference: str, conditions_and_notes: str,
    permissions: dict[str, str], legal_review_required: bool,
    conditions_satisfied: bool, eligibility_class: str,
    now: int | None = None,
) -> str:
    """Record reviewer decision and current rights summary; clearance is strict."""
    now = int(time.time()) if now is None else int(now)
    if decision not in {"under_review", "cleared", "blocked"}:
        raise RegistryError("Unsupported rights decision.")
    if not rights_evidence_reference.strip() or not conditions_and_notes.strip():
        raise RegistryError("Evidence reference and review notes are required.")
    required = {"access", "training", "validation", "commercial",
                "original_redistribution", "trained_weights_distribution"}
    if set(permissions) != required or any(value not in PERMISSIONS for value in permissions.values()):
        raise RegistryError("Rights must explicitly cover access, training, validation and commercial use.")
    if eligibility_class not in {"A", "B", "C", "D", "E"}:
        raise RegistryError("Eligibility class must be A through E.")
    with _database(database) as connection:
        actor = _principal(connection, token, now)
        if actor.role not in {"administrator", "dataset_reviewer"}:
            raise AuthorizationError("Dataset reviewer permission is required.")
        if decision == "cleared" and (legal_review_required or not conditions_satisfied):
            raise RegistryError("Rights cannot be cleared while legal review or conditions remain outstanding.")
        if decision == "cleared" and eligibility_class not in {"A", "B"}:
            raise RegistryError("Only class A or B sources can be cleared for dataset use.")
        source = connection.execute(
            "SELECT dataset_id FROM image_dataset_sources WHERE dataset_id=?", (dataset_id,)
        ).fetchone()
        if source is None:
            raise RegistryError("Dataset source does not exist.")
        values = (permissions["access"], permissions["training"], permissions["validation"],
                  permissions["commercial"], permissions["original_redistribution"],
                  permissions["trained_weights_distribution"], eligibility_class, int(legal_review_required),
                  decision, int(conditions_satisfied), now, dataset_id)
        connection.execute(
            "UPDATE image_dataset_sources SET access_permission_status=?, ml_training_status=?, "
            "validation_testing_status=?, commercial_model_use_status=?, original_material_redistribution_status=?, "
            "trained_weights_distribution_status=?, data_use_eligibility_class=?, "
            "legal_review_required=?, rights_review_status=?, rights_conditions_satisfied=?, "
            "last_reviewed_at=datetime(?, 'unixepoch') WHERE dataset_id=?", values,
        )
        review_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO image_dataset_source_reviews (source_review_id,dataset_id,reviewer_user_id,decision,"
            "rights_evidence_reference,conditions_and_notes,occurred_at) VALUES (?,?,?,?,?,?,datetime(?, 'unixepoch'))",
            (review_id, dataset_id, actor.user_id, decision, rights_evidence_reference.strip(),
             conditions_and_notes.strip(), now),
        )
    return review_id


def register_asset(database: Path, token: str, dataset_id: str, *, origin_kind: str,
                  private_relative_path: str, sha256: str, species: str,
                  image_modality: str, group_id: str | None, provenance: str,
                  now: int | None = None, **metadata: Any) -> str:
    """Register an asset; farmer-contributed records are owned by that farmer."""
    now = int(time.time()) if now is None else int(now)
    if origin_kind not in {"external_dataset", "farmer_contribution", "controlled_research"}:
        raise RegistryError("Unsupported asset origin.")
    if not HEX_SHA256.fullmatch(sha256.lower()):
        raise RegistryError("A lowercase or uppercase SHA-256 checksum is required.")
    path_parts = Path(private_relative_path).parts if private_relative_path else ()
    if (not private_relative_path or Path(private_relative_path).is_absolute() or ".." in path_parts
            or "\\" in private_relative_path or not species.strip() or not image_modality.strip()
            or not provenance.strip()):
        raise RegistryError("Relative private path, species, modality and provenance are required.")
    with _database(database) as connection:
        actor = _principal(connection, token, now)
        if origin_kind == "farmer_contribution":
            if actor.role != "farmer":
                raise AuthorizationError("Only the contributing farmer can register a farmer contribution.")
            contributor_id = actor.user_id
        else:
            if actor.role not in {"administrator", "dataset_reviewer"}:
                raise AuthorizationError("Dataset reviewer permission is required for this asset origin.")
            contributor_id = None
        if not connection.execute("SELECT 1 FROM image_dataset_sources WHERE dataset_id=?", (dataset_id,)).fetchone():
            raise RegistryError("Dataset source does not exist.")
        asset_id = str(uuid.uuid4())
        allowed = {"breed", "age_months", "disease_or_visual_category", "source_label", "label_type",
                   "label_verification_status", "reviewer_user_id", "veterinary_review_reference",
                   "label_verified_at", "quality_status", "collected_at", "geographic_origin",
                   "location_use_status", "restrictions"}
        if set(metadata) - allowed:
            raise RegistryError("Unknown asset metadata field.")
        if any(key in metadata for key in {"label_type", "label_verification_status", "reviewer_user_id",
                                            "veterinary_review_reference", "label_verified_at"}):
            raise RegistryError("Veterinary label decisions must be recorded through record_asset_review().")
        columns = ["asset_id", "dataset_id", "origin_kind", "contributor_user_id", "private_relative_path",
                   "sha256", "species", "image_modality", "group_id", "provenance"] + list(metadata)
        values = [asset_id, dataset_id, origin_kind, contributor_id, private_relative_path, sha256.lower(),
                  species.strip(), image_modality.strip(), group_id, provenance.strip()] + list(metadata.values())
        connection.execute(
            f"INSERT INTO dataset_assets ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})", values
        )
    return asset_id


def record_asset_review(database: Path, token: str, asset_id: str, *, decision: str,
                        label_type: str, label_code: str | None, visible_findings: str,
                        uncertainty: str, quality_status: str, review_reference: str,
                        now: int | None = None) -> str:
    """Append a veterinarian's dataset-label/quality review and update current projection."""
    now = int(time.time()) if now is None else int(now)
    if decision not in {"verified", "corrected", "inconclusive", "rejected"}:
        raise RegistryError("Unsupported asset review decision.")
    if label_type not in {"healthy_animal", "veterinarian_confirmed", "corrected", "unknown_or_inconclusive"}:
        raise RegistryError("Unsupported veterinary label type.")
    if quality_status not in {"acceptable", "retake_recommended", "rejected"}:
        raise RegistryError("Unsupported image quality status.")
    if not visible_findings.strip() or not uncertainty.strip() or not review_reference.strip():
        raise RegistryError("Visible findings, uncertainty and review reference are required.")
    if decision in {"inconclusive", "rejected"} and label_type != "unknown_or_inconclusive":
        raise RegistryError("Inconclusive or rejected reviews cannot create a disease label.")
    if decision == "verified" and label_type not in {"healthy_animal", "veterinarian_confirmed"}:
        raise RegistryError("Verified decisions require a healthy or veterinarian-confirmed label.")
    with _database(database) as connection:
        actor = _principal(connection, token, now)
        if actor.role != "veterinarian":
            raise AuthorizationError("Veterinarian permission is required to verify dataset labels.")
        asset = connection.execute("SELECT asset_id FROM dataset_assets WHERE asset_id=?", (asset_id,)).fetchone()
        if asset is None:
            raise RegistryError("Dataset asset does not exist.")
        review_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO dataset_asset_reviews (asset_review_id,asset_id,reviewer_user_id,decision,label_type,"
            "label_code,visible_findings,uncertainty,quality_status,review_reference,occurred_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,datetime(?, 'unixepoch'))",
            (review_id, asset_id, actor.user_id, decision, label_type, label_code,
             visible_findings.strip(), uncertainty.strip(), quality_status, review_reference.strip(), now),
        )
        verification = "veterinarian_verified" if decision in {"verified", "corrected"} else (
            "inconclusive" if decision == "inconclusive" else "rejected")
        connection.execute(
            "UPDATE dataset_assets SET label_type=?,label_verification_status=?,reviewer_user_id=?,"
            "veterinary_review_reference=?,label_verified_at=datetime(?, 'unixepoch'),quality_status=? WHERE asset_id=?",
            (label_type, verification, actor.user_id, review_reference.strip(), now, quality_status, asset_id),
        )
        return review_id


def record_asset_consent(database: Path, token: str, asset_id: str, *, purpose: str,
                         granted: bool, policy_version: str,
                         now: int | None = None) -> str:
    """Append a consent choice for exactly one purpose and asset."""
    now = int(time.time()) if now is None else int(now)
    if purpose not in PURPOSES or not policy_version.strip():
        raise RegistryError("A supported purpose and policy version are required.")
    with _database(database) as connection:
        actor = _principal(connection, token, now)
        asset = connection.execute("SELECT * FROM dataset_assets WHERE asset_id=?", (asset_id,)).fetchone()
        if asset is None:
            raise RegistryError("Dataset asset does not exist.")
        if asset["origin_kind"] != "farmer_contribution" or actor.role != "farmer" or actor.user_id != asset["contributor_user_id"]:
            raise AuthorizationError("Only the contributing farmer can record consent for this asset.")
        event_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO dataset_asset_consent_events (consent_event_id,asset_id,purpose,granted,policy_version,recorded_at_epoch) "
            "VALUES (?,?,?,?,?,?)", (event_id, asset_id, purpose, int(granted), policy_version.strip(), now),
        )
        return event_id


def _safe_file(private_root: Path, relative_path: str) -> Path | None:
    root = private_root.resolve()
    candidate = (root / relative_path).resolve()
    if candidate == root or root not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def asset_eligibility(database: Path, asset_id: str, private_root: Path) -> dict[str, Any]:
    """Return auditable reasons. Eligible means policy checks only, never clinical validation."""
    failures: list[str] = []
    with _database(database) as connection:
        row = connection.execute(
            "SELECT a.*,s.rights_review_status,s.rights_conditions_satisfied,s.legal_review_required,"
            "s.access_permission_status,s.ml_training_status,s.validation_testing_status,s.commercial_model_use_status,"
            "s.original_material_redistribution_status,s.trained_weights_distribution_status "
            "FROM dataset_assets a JOIN image_dataset_sources s USING(dataset_id) WHERE asset_id=?", (asset_id,)
        ).fetchone()
        if row is None:
            raise RegistryError("Dataset asset does not exist.")
        if row["rights_review_status"] != "cleared": failures.append("source_rights_not_cleared")
        if row["legal_review_required"]: failures.append("legal_review_required")
        if not row["rights_conditions_satisfied"]: failures.append("source_conditions_not_satisfied")
        if row["access_permission_status"] not in PERMISSIONS: failures.append("access_permission_unclear")
        if row["ml_training_status"] not in PERMISSIONS: failures.append("training_permission_unclear")
        if row["validation_testing_status"] not in PERMISSIONS: failures.append("validation_permission_unclear")
        if row["commercial_model_use_status"] not in PERMISSIONS: failures.append("commercial_permission_unclear")
        if row["original_material_redistribution_status"] not in PERMISSIONS:
            failures.append("original_material_redistribution_unclear")
        if row["trained_weights_distribution_status"] not in PERMISSIONS:
            failures.append("trained_weights_distribution_unclear")
        path = _safe_file(private_root, row["private_relative_path"] or "")
        if path is None:
            failures.append("private_file_missing_or_outside_root")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            failures.append("checksum_mismatch")
        if not row["group_id"]: failures.append("group_id_missing")
        if not row["provenance"]: failures.append("provenance_missing")
        if not row["species"]: failures.append("species_missing")
        if not row["image_modality"]: failures.append("image_modality_missing")
        if row["quality_status"] != "acceptable": failures.append("quality_not_accepted")
        if row["label_type"] not in {"healthy_animal", "veterinarian_confirmed", "corrected"}:
            failures.append("label_not_veterinarian_verified")
        if row["label_verification_status"] != "veterinarian_verified":
            failures.append("label_verification_incomplete")
        reviewer = connection.execute(
            "SELECT role,is_active FROM user_accounts WHERE user_id=?", (row["reviewer_user_id"],)
        ).fetchone() if row["reviewer_user_id"] else None
        if not reviewer or reviewer["role"] != "veterinarian" or not reviewer["is_active"]:
            failures.append("active_veterinarian_reviewer_missing")
        if not row["veterinary_review_reference"] or not row["label_verified_at"]:
            failures.append("veterinary_review_evidence_missing")
        if row["origin_kind"] == "farmer_contribution":
            latest = connection.execute(
                "SELECT granted FROM dataset_asset_consent_events WHERE asset_id=? AND purpose='future_ai_training' "
                "ORDER BY recorded_at_epoch DESC, rowid DESC LIMIT 1", (asset_id,)
            ).fetchone()
            if latest is None or not latest["granted"]:
                failures.append("future_ai_training_consent_not_currently_granted")
        return {"asset_id": asset_id, "eligible": not failures, "failures": failures,
                "checked_at_epoch": int(time.time()), "training_started": False}


def dataset_registry_summary(database: Path) -> dict[str, Any]:
    """Aggregate registry state without exposing farmer image contents."""
    with _database(database) as connection:
        return {
            "source_count": connection.execute("SELECT COUNT(*) FROM image_dataset_sources").fetchone()[0],
            "source_rights_status": dict(connection.execute(
                "SELECT rights_review_status,COUNT(*) FROM image_dataset_sources GROUP BY rights_review_status"
            ).fetchall()),
            "asset_count": connection.execute("SELECT COUNT(*) FROM dataset_assets").fetchone()[0],
            "training_started": False,
        }
