"""Authenticated, idempotent server-side contribution acceptance primitives.

These functions are not an HTTP endpoint and must not be exposed on a network
without an HTTPS/authenticated deployment. They acknowledge only records and
photos committed to the local SQLite database and private upload directory.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from auth_review import AuthorizationError, _principal_for_token
from image_uploads import UploadError, store_image


class ContributionError(ValueError):
    """Raised when a contribution is incomplete, unauthorized or conflicting."""


class ContributionConflict(ContributionError):
    """Raised when an idempotency key is reused with different content."""


CLIENT_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
POLICY_VERSION = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@contextmanager
def _database(database: Path):
    connection = sqlite3.connect(database, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _latest_grant(connection: sqlite3.Connection, table: str, target: str, target_id: str, purpose: str) -> bool:
    if table not in {"contribution_case_consent_events", "contribution_photo_consent_events"}:
        raise ValueError("Invalid consent table.")
    row = connection.execute(
        f"SELECT granted FROM {table} WHERE {target}=? AND purpose=? "
        "ORDER BY recorded_at_epoch DESC,rowid DESC LIMIT 1", (target_id, purpose),
    ).fetchone()
    return bool(row and row["granted"])


def _audit(connection: sqlite3.Connection, actor_id: str, event: str, subject_type: str, subject_id: str) -> None:
    connection.execute(
        "INSERT INTO security_audit_events (event_id,actor_user_id,event_type,subject_type,subject_id) "
        "VALUES (?,?,?,?,?)", (str(uuid.uuid4()), actor_id, event, subject_type, subject_id),
    )


def accept_case(database: Path, token: str, *, client_case_id: str, metadata: dict[str, Any],
                case_processing_consent: bool, policy_version: str,
                now: int | None = None) -> dict[str, Any]:
    """Accept a case only with explicit processing consent; duplicate requests are safe."""
    now = int(time.time()) if now is None else int(now)
    if not CLIENT_ID.fullmatch(client_case_id) or not POLICY_VERSION.fullmatch(policy_version):
        raise ContributionError("Case identifier or consent policy version is invalid.")
    if not isinstance(metadata, dict) or len(json.dumps(metadata, ensure_ascii=False).encode()) > 64 * 1024:
        raise ContributionError("Case metadata is invalid or too large.")
    if not case_processing_consent:
        raise ContributionError("Explicit case-processing consent is required before server synchronization.")
    canonical = json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with _database(database) as connection:
        actor = _principal_for_token(connection, token, now)
        if actor.role != "farmer":
            raise AuthorizationError("Farmer permission is required to synchronize a farmer case.")
        existing = connection.execute(
            "SELECT case_id,payload_sha256 FROM contribution_cases WHERE farmer_user_id=? AND client_case_id=?",
            (actor.user_id, client_case_id),
        ).fetchone()
        if existing:
            if existing["payload_sha256"] != digest:
                raise ContributionConflict("This case identifier was already used with different case information.")
            return {"status": "acknowledged", "duplicate": True, "case_id": existing["case_id"]}
        case_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO contribution_cases (case_id,farmer_user_id,client_case_id,payload_sha256,case_metadata_json,created_at_epoch) "
            "VALUES (?,?,?,?,?,?)", (case_id, actor.user_id, client_case_id, digest, canonical, now),
        )
        connection.execute(
            "INSERT INTO contribution_case_consent_events (consent_event_id,case_id,purpose,granted,policy_version,recorded_at_epoch) "
            "VALUES (?,?,'case_processing',1,?,?)", (str(uuid.uuid4()), case_id, policy_version, now),
        )
        _audit(connection, actor.user_id, "contribution_case_received", "contribution_case", case_id)
        return {"status": "acknowledged", "duplicate": False, "case_id": case_id}


def accept_photo(database: Path, token: str, upload_directory: Path, *, case_id: str,
                 client_photo_id: str, photo_data: bytes, expected_sha256: str,
                 metadata: dict[str, Any], photo_upload_consent: bool,
                 future_ai_training_consent: bool = False, policy_version: str,
                 now: int | None = None) -> dict[str, Any]:
    """Persist one photo after explicit upload consent; training consent is independent/default-denied."""
    now = int(time.time()) if now is None else int(now)
    if not CLIENT_ID.fullmatch(client_photo_id) or not POLICY_VERSION.fullmatch(policy_version):
        raise ContributionError("Photo identifier or consent policy version is invalid.")
    if not isinstance(metadata, dict) or len(json.dumps(metadata, ensure_ascii=False).encode()) > 32 * 1024:
        raise ContributionError("Photo metadata is invalid or too large.")
    if not photo_upload_consent:
        raise ContributionError("Explicit photo upload and sharing consent is required.")
    actual_hash = hashlib.sha256(photo_data).hexdigest()
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256) or actual_hash != expected_sha256.lower():
        raise ContributionError("Photo checksum does not match the uploaded bytes.")
    canonical = json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with _database(database) as connection:
        actor = _principal_for_token(connection, token, now)
        if actor.role != "farmer":
            raise AuthorizationError("Farmer permission is required to synchronize a photo.")
        case = connection.execute(
            "SELECT case_id FROM contribution_cases WHERE case_id=? AND farmer_user_id=?", (case_id, actor.user_id)
        ).fetchone()
        if case is None:
            raise AuthorizationError("The case does not belong to this farmer or is unavailable.")
        if not _latest_grant(connection, "contribution_case_consent_events", "case_id", case_id, "case_processing"):
            raise ContributionError("Current case-processing consent is not granted.")
        existing = connection.execute(
            "SELECT photo_id,sha256 FROM contribution_photos WHERE case_id=? AND client_photo_id=?",
            (case_id, client_photo_id),
        ).fetchone()
        if existing:
            if existing["sha256"] != actual_hash:
                raise ContributionConflict("This photo identifier was already used with different photo bytes.")
            return {"status": "acknowledged", "duplicate": True, "photo_id": existing["photo_id"],
                    "sha256": actual_hash}
        stored_path = store_image(photo_data, upload_directory)
        photo_id = str(uuid.uuid4())
        try:
            connection.execute(
                "INSERT INTO contribution_photos (photo_id,case_id,farmer_user_id,client_photo_id,sha256,private_relative_path,photo_metadata_json,received_at_epoch) "
                "VALUES (?,?,?,?,?,?,?,?)", (photo_id, case_id, actor.user_id, client_photo_id, actual_hash,
                                               stored_path, canonical, now),
            )
            for purpose, granted in (("photo_upload", True), ("future_ai_training", bool(future_ai_training_consent))):
                connection.execute(
                    "INSERT INTO contribution_photo_consent_events (consent_event_id,photo_id,purpose,granted,policy_version,recorded_at_epoch) "
                    "VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), photo_id, purpose, int(granted), policy_version, now),
                )
            _audit(connection, actor.user_id, "contribution_photo_received", "contribution_photo", photo_id)
        except Exception:
            (upload_directory / stored_path).unlink(missing_ok=True)
            raise
        return {"status": "acknowledged", "duplicate": False, "photo_id": photo_id, "sha256": actual_hash}


def withdraw_photo_consent(database: Path, token: str, photo_id: str, *, purpose: str,
                           policy_version: str, now: int | None = None) -> None:
    """Append a farmer withdrawal event; never edits or deletes prior consent history."""
    now = int(time.time()) if now is None else int(now)
    if purpose not in {"photo_upload", "future_ai_training"} or not POLICY_VERSION.fullmatch(policy_version):
        raise ContributionError("Photo consent purpose or policy version is invalid.")
    with _database(database) as connection:
        actor = _principal_for_token(connection, token, now)
        row = connection.execute("SELECT farmer_user_id FROM contribution_photos WHERE photo_id=?", (photo_id,)).fetchone()
        if actor.role != "farmer" or row is None or row["farmer_user_id"] != actor.user_id:
            raise AuthorizationError("Only the contributing farmer can withdraw this photo consent.")
        connection.execute(
            "INSERT INTO contribution_photo_consent_events (consent_event_id,photo_id,purpose,granted,policy_version,recorded_at_epoch) "
            "VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), photo_id, purpose, 0, policy_version, now),
        )
        _audit(connection, actor.user_id, "contribution_photo_consent_withdrawn", "contribution_photo", photo_id)


def withdraw_case_processing_consent(database: Path, token: str, case_id: str, *,
                                    policy_version: str, now: int | None = None) -> None:
    """Append a case-processing withdrawal and block subsequent photo sync for that case."""
    now = int(time.time()) if now is None else int(now)
    if not POLICY_VERSION.fullmatch(policy_version):
        raise ContributionError("Consent policy version is invalid.")
    with _database(database) as connection:
        actor = _principal_for_token(connection, token, now)
        row = connection.execute("SELECT farmer_user_id FROM contribution_cases WHERE case_id=?", (case_id,)).fetchone()
        if actor.role != "farmer" or row is None or row["farmer_user_id"] != actor.user_id:
            raise AuthorizationError("Only the contributing farmer can withdraw this case consent.")
        connection.execute(
            "INSERT INTO contribution_case_consent_events (consent_event_id,case_id,purpose,granted,policy_version,recorded_at_epoch) "
            "VALUES (?,?,'case_processing',0,?,?)", (str(uuid.uuid4()), case_id, policy_version, now),
        )
        _audit(connection, actor.user_id, "contribution_case_consent_withdrawn", "contribution_case", case_id)
