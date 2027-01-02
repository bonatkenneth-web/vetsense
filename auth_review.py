"""Local authentication and veterinarian case-review primitives.

This module does not expose an HTTP endpoint. Callers must enforce HTTPS before
using it remotely. It deliberately keeps content-item reviews in
``review_workflow.py`` separate from farmer-case reviews.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class AuthenticationError(ValueError):
    """Raised for invalid, expired, revoked or disabled credentials."""


class AuthorizationError(ValueError):
    """Raised when an authenticated account lacks the required role/access."""


class ReviewError(ValueError):
    """Raised when a case review is incomplete or inconsistent."""


ROLES = {"farmer", "veterinarian", "administrator", "dataset_reviewer"}
USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
SESSION_LIFETIME_SECONDS = 8 * 60 * 60
MAX_FAILED_LOGINS = 8
LOCKOUT_SECONDS = 15 * 60
SCRYPT_N = 1 << 14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_LENGTH = 32
_DUMMY_SALT = b"VetSense-login-timing-salt"
_DUMMY_HASH = hashlib.scrypt(
    b"not-a-real-password", salt=_DUMMY_SALT, n=SCRYPT_N, r=SCRYPT_R,
    p=SCRYPT_P, dklen=SCRYPT_LENGTH, maxmem=64 * 1024 * 1024,
)


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    role: str


def _check_database(database: Path) -> None:
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")


def _connect(database: Path) -> sqlite3.Connection:
    _check_database(database)
    connection = sqlite3.connect(database, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _database(database: Path):
    connection = _connect(database)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _validate_username(username: str) -> str:
    normalized = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError("Username must be 3–64 characters using letters, numbers, dot, dash or underscore.")
    return normalized


def _password_bytes(password: str) -> bytes:
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("Password must contain at least 12 characters and be no longer than 1024 characters.")
    return password.encode("utf-8")


def _password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        _password_bytes(password), salt=salt, n=SCRYPT_N, r=SCRYPT_R,
        p=SCRYPT_P, dklen=SCRYPT_LENGTH, maxmem=64 * 1024 * 1024,
    )


def _audit(
    connection: sqlite3.Connection,
    actor_user_id: str | None,
    event_type: str,
    subject_type: str,
    subject_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    connection.execute(
        "INSERT INTO security_audit_events "
        "(event_id, actor_user_id, event_type, subject_type, subject_id, details_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4()), actor_user_id, event_type, subject_type, subject_id,
            json.dumps(details, ensure_ascii=False, sort_keys=True) if details else None,
        ),
    )


def bootstrap_administrator(database: Path, username: str, password: str) -> str:
    """Create the first administrator only; never creates a second bootstrap user."""
    username = _validate_username(username)
    salt = secrets.token_bytes(16)
    password_hash = _password_hash(password, salt)
    user_id = str(uuid.uuid4())
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT 1 FROM user_accounts LIMIT 1").fetchone():
            raise AuthorizationError("Initial administrator setup is already complete.")
        connection.execute(
            "INSERT INTO user_accounts (user_id, username, role, password_salt, password_hash) "
            "VALUES (?, ?, 'administrator', ?, ?)",
            (user_id, username, salt.hex(), password_hash.hex()),
        )
        _audit(connection, user_id, "administrator_bootstrapped", "user", user_id, {"role": "administrator"})
    return user_id


def _principal_for_token(connection: sqlite3.Connection, token: str, now: int) -> Principal:
    if not isinstance(token, str) or len(token) < 32 or len(token) > 512:
        raise AuthenticationError("Authentication is required.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    row = connection.execute(
        "SELECT u.user_id, u.username, u.role FROM auth_sessions s "
        "JOIN user_accounts u ON u.user_id=s.user_id "
        "WHERE s.token_sha256=? AND s.revoked_at_epoch IS NULL "
        "AND s.expires_at_epoch>? AND u.is_active=1",
        (token_hash, now),
    ).fetchone()
    if row is None:
        raise AuthenticationError("Authentication is required.")
    return Principal(row["user_id"], row["username"], row["role"])


def login(database: Path, username: str, password: str, *, now: int | None = None) -> tuple[str, Principal]:
    """Verify credentials and return an opaque bearer token plus its principal."""
    normalized = username.strip().lower() if isinstance(username, str) else ""
    if len(normalized) > 64 or not isinstance(password, str) or len(password) > 1024:
        raise AuthenticationError("Username or password is invalid.")
    now = int(time.time()) if now is None else int(now)
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        account = connection.execute(
            "SELECT * FROM user_accounts WHERE username=?", (normalized,)
        ).fetchone()
        if account is None:
            candidate = hashlib.scrypt(
                password.encode("utf-8"),
                salt=_DUMMY_SALT, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                dklen=SCRYPT_LENGTH, maxmem=64 * 1024 * 1024,
            )
            hmac.compare_digest(candidate, _DUMMY_HASH)
            raise AuthenticationError("Username or password is invalid.")
        locked_until = account["locked_until_epoch"]
        if locked_until is not None and int(locked_until) > now:
            raise AuthenticationError("Username or password is invalid.")
        salt = bytes.fromhex(account["password_salt"])
        # Use the same KDF cost for short invalid attempts, then return the
        # same generic error as for any other credential mismatch.
        candidate = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R,
            p=SCRYPT_P, dklen=SCRYPT_LENGTH, maxmem=64 * 1024 * 1024,
        )
        expected = bytes.fromhex(account["password_hash"])
        if not hmac.compare_digest(candidate, expected) or not account["is_active"]:
            failures = int(account["failed_login_count"]) + 1
            lock_until = now + LOCKOUT_SECONDS if failures >= MAX_FAILED_LOGINS else None
            connection.execute(
                "UPDATE user_accounts SET failed_login_count=?, locked_until_epoch=? WHERE user_id=?",
                (failures, lock_until, account["user_id"]),
            )
            connection.commit()
            raise AuthenticationError("Username or password is invalid.")
        connection.execute(
            "UPDATE user_accounts SET failed_login_count=0, locked_until_epoch=NULL WHERE user_id=?",
            (account["user_id"],),
        )
        token = secrets.token_urlsafe(32)
        connection.execute(
            "INSERT INTO auth_sessions "
            "(session_id, user_id, token_sha256, created_at_epoch, expires_at_epoch) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                str(uuid.uuid4()), account["user_id"],
                hashlib.sha256(token.encode("utf-8")).hexdigest(), now,
                now + SESSION_LIFETIME_SECONDS,
            ),
        )
        _audit(connection, account["user_id"], "login_succeeded", "user", account["user_id"])
        principal = Principal(account["user_id"], account["username"], account["role"])
        return token, principal


def authenticate(database: Path, token: str, *, now: int | None = None) -> Principal:
    """Resolve an active, unexpired session without persisting the raw token."""
    with _database(database) as connection:
        return _principal_for_token(connection, token, int(time.time()) if now is None else int(now))


def logout(database: Path, token: str, *, now: int | None = None) -> None:
    now = int(time.time()) if now is None else int(now)
    with _database(database) as connection:
        principal = _principal_for_token(connection, token, now)
        connection.execute(
            "UPDATE auth_sessions SET revoked_at_epoch=? WHERE token_sha256=? AND revoked_at_epoch IS NULL",
            (now, hashlib.sha256(token.encode("utf-8")).hexdigest()),
        )
        _audit(connection, principal.user_id, "logout", "session", principal.user_id)


def create_account(
    database: Path,
    administrator_token: str,
    username: str,
    password: str,
    role: str,
    *,
    now: int | None = None,
) -> str:
    """Create a role-scoped account after authenticating an administrator."""
    username = _validate_username(username)
    if role not in ROLES:
        raise ValueError("Account role is not supported.")
    salt = secrets.token_bytes(16)
    password_hash = _password_hash(password, salt)
    user_id = str(uuid.uuid4())
    with _database(database) as connection:
        actor = _principal_for_token(connection, administrator_token, int(time.time()) if now is None else int(now))
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        connection.execute(
            "INSERT INTO user_accounts (user_id, username, role, password_salt, password_hash) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, username, role, salt.hex(), password_hash.hex()),
        )
        _audit(connection, actor.user_id, "account_created", "user", user_id, {"role": role})
    return user_id


def set_account_active(
    database: Path,
    administrator_token: str,
    user_id: str,
    active: bool,
    *,
    now: int | None = None,
) -> None:
    """Enable/disable an account; disabling immediately revokes its sessions."""
    at = int(time.time()) if now is None else int(now)
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, administrator_token, at)
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        account = connection.execute(
            "SELECT role, is_active FROM user_accounts WHERE user_id=?", (user_id,)
        ).fetchone()
        if account is None:
            raise AuthenticationError("Account was not found.")
        if user_id == actor.user_id and not active:
            raise AuthorizationError("An administrator cannot disable their own account in this operation.")
        connection.execute("UPDATE user_accounts SET is_active=? WHERE user_id=?", (int(active), user_id))
        if not active:
            connection.execute(
                "UPDATE auth_sessions SET revoked_at_epoch=? WHERE user_id=? AND revoked_at_epoch IS NULL",
                (at, user_id),
            )
        _audit(
            connection, actor.user_id, "account_enabled" if active else "account_disabled",
            "user", user_id, {"role": account["role"]},
        )


def assign_case_for_review(
    database: Path,
    administrator_token: str,
    observation_id: int,
    reviewer_user_id: str,
    *,
    now: int | None = None,
) -> str:
    """Assign an existing case to an active veterinarian account."""
    at = int(time.time()) if now is None else int(now)
    assignment_id = str(uuid.uuid4())
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, administrator_token, at)
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        observation = connection.execute(
            "SELECT observation_id FROM image_observations WHERE observation_id=? AND deleted_at IS NULL",
            (observation_id,),
        ).fetchone()
        reviewer = connection.execute(
            "SELECT user_id FROM user_accounts WHERE user_id=? AND role='veterinarian' AND is_active=1",
            (reviewer_user_id,),
        ).fetchone()
        if observation is None:
            raise ReviewError("Case was not found or is unavailable.")
        if reviewer is None:
            raise AuthorizationError("An active veterinarian account is required for case assignment.")
        connection.execute(
            "INSERT INTO review_assignments (assignment_id, observation_id, reviewer_user_id, assigned_by_user_id) "
            "VALUES (?, ?, ?, ?)",
            (assignment_id, observation_id, reviewer_user_id, actor.user_id),
        )
        _audit(connection, actor.user_id, "case_assigned", "case", str(observation_id), {"assignment_id": assignment_id})
    return assignment_id


def revoke_case_assignment(
    database: Path,
    administrator_token: str,
    assignment_id: str,
    *,
    now: int | None = None,
) -> None:
    at = int(time.time()) if now is None else int(now)
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, administrator_token, at)
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        row = connection.execute(
            "SELECT observation_id, revoked_at FROM review_assignments WHERE assignment_id=?",
            (assignment_id,),
        ).fetchone()
        if row is None:
            raise ReviewError("Case assignment was not found.")
        if row["revoked_at"] is not None:
            return
        connection.execute(
            "UPDATE review_assignments SET revoked_at=CURRENT_TIMESTAMP WHERE assignment_id=?",
            (assignment_id,),
        )
        _audit(connection, actor.user_id, "case_assignment_revoked", "case", str(row["observation_id"]), {"assignment_id": assignment_id})


def list_assigned_cases(database: Path, veterinarian_token: str, *, now: int | None = None) -> list[dict[str, Any]]:
    """Return assigned legacy and synchronized contribution cases."""
    with _database(database) as connection:
        actor = _principal_for_token(connection, veterinarian_token, int(time.time()) if now is None else int(now))
        if actor.role != "veterinarian":
            raise AuthorizationError("Veterinarian permission is required.")
        rows = connection.execute(
            "SELECT DISTINCT o.observation_id, o.animal_group, o.bird_type, o.visible_symptoms, "
            "o.affected_duration, o.image_category, o.created_at "
            "FROM image_observations o JOIN review_assignments a ON a.observation_id=o.observation_id "
            "WHERE a.reviewer_user_id=? AND a.revoked_at IS NULL AND o.deleted_at IS NULL "
            "ORDER BY o.created_at DESC, o.observation_id DESC",
            (actor.user_id,),
        ).fetchall()
        result = [dict(row) | {"case_type": "legacy", "case_ref": str(row["observation_id"])} for row in rows]
        contribution_rows = connection.execute(
            "SELECT c.case_id,c.case_metadata_json,c.created_at_epoch FROM contribution_cases c "
            "JOIN contribution_review_assignments a ON a.case_id=c.case_id "
            "JOIN contribution_case_consent_events ce ON ce.case_id=c.case_id AND ce.purpose='case_processing' "
            "WHERE a.reviewer_user_id=? AND a.revoked_at_epoch IS NULL AND ce.granted=1 "
            "AND ce.rowid=(SELECT ce2.rowid FROM contribution_case_consent_events ce2 "
            "WHERE ce2.case_id=c.case_id AND ce2.purpose='case_processing' "
            "ORDER BY ce2.recorded_at_epoch DESC,ce2.rowid DESC LIMIT 1) "
            "ORDER BY c.created_at_epoch DESC,c.case_id",
            (actor.user_id,),
        ).fetchall()
        for row in contribution_rows:
            try:
                metadata = json.loads(row["case_metadata_json"])
            except (TypeError, json.JSONDecodeError):
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            result.append({
                "case_type": "contribution", "case_ref": row["case_id"], "case_id": row["case_id"],
                "observation_id": row["case_id"], "animal_group": metadata.get("animal_group"),
                "bird_type": metadata.get("bird_type") or metadata.get("species"),
                "visible_symptoms": metadata.get("visible_symptoms") or metadata.get("symptoms"),
                "affected_duration": metadata.get("affected_duration"),
                "image_category": metadata.get("image_category"),
                "created_at": row["created_at_epoch"],
            })
        return result


def assign_contribution_case_for_review(
    database: Path, administrator_token: str, case_id: str, reviewer_user_id: str, *, now: int | None = None,
) -> str:
    """Assign one synchronized contribution case to an active veterinarian."""
    at = int(time.time()) if now is None else int(now)
    assignment_id = str(uuid.uuid4())
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, administrator_token, at)
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        if connection.execute("SELECT 1 FROM contribution_cases WHERE case_id=?", (case_id,)).fetchone() is None:
            raise ReviewError("Contribution case was not found or is unavailable.")
        reviewer = connection.execute(
            "SELECT 1 FROM user_accounts WHERE user_id=? AND role='veterinarian' AND is_active=1", (reviewer_user_id,)
        ).fetchone()
        if reviewer is None:
            raise AuthorizationError("An active veterinarian account is required for case assignment.")
        connection.execute(
            "INSERT INTO contribution_review_assignments "
            "(assignment_id,case_id,reviewer_user_id,assigned_by_user_id,assigned_at_epoch) VALUES (?,?,?,?,?)",
            (assignment_id, case_id, reviewer_user_id, actor.user_id, at),
        )
        _audit(connection, actor.user_id, "contribution_case_assigned", "contribution_case", case_id,
               {"assignment_id": assignment_id})
    return assignment_id


def revoke_contribution_case_assignment(
    database: Path, administrator_token: str, assignment_id: str, *, now: int | None = None,
) -> None:
    at = int(time.time()) if now is None else int(now)
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, administrator_token, at)
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        row = connection.execute(
            "SELECT case_id,revoked_at_epoch FROM contribution_review_assignments WHERE assignment_id=?", (assignment_id,)
        ).fetchone()
        if row is None:
            raise ReviewError("Contribution case assignment was not found.")
        if row["revoked_at_epoch"] is None:
            connection.execute(
                "UPDATE contribution_review_assignments SET revoked_at_epoch=? WHERE assignment_id=?",
                (at, assignment_id),
            )
            _audit(connection, actor.user_id, "contribution_case_assignment_revoked", "contribution_case",
                   row["case_id"], {"assignment_id": assignment_id})


def contribution_case_photos(
    database: Path, veterinarian_token: str, case_id: str, *, now: int | None = None,
) -> list[dict[str, Any]]:
    """Return only photos whose current review-sharing consent remains granted."""
    at = int(time.time()) if now is None else int(now)
    with _database(database) as connection:
        actor = _principal_for_token(connection, veterinarian_token, at)
        if actor.role != "veterinarian":
            raise AuthorizationError("Veterinarian permission is required.")
        assigned = connection.execute(
            "SELECT 1 FROM contribution_review_assignments WHERE case_id=? AND reviewer_user_id=? "
            "AND revoked_at_epoch IS NULL LIMIT 1", (case_id, actor.user_id),
        ).fetchone()
        if assigned is None:
            raise AuthorizationError("This case is not assigned to the signed-in veterinarian.")
        case_grant = connection.execute(
            "SELECT granted FROM contribution_case_consent_events WHERE case_id=? AND purpose='case_processing' "
            "ORDER BY recorded_at_epoch DESC,rowid DESC LIMIT 1", (case_id,),
        ).fetchone()
        if case_grant is None or not case_grant["granted"]:
            raise AuthorizationError("Current case-processing consent is not granted.")
        rows = connection.execute(
            "SELECT p.photo_id,p.sha256,p.photo_metadata_json FROM contribution_photos p "
            "JOIN contribution_photo_consent_events e ON e.photo_id=p.photo_id AND e.purpose='photo_upload' "
            "WHERE p.case_id=? AND e.granted=1 AND e.rowid=(SELECT e2.rowid FROM contribution_photo_consent_events e2 "
            "WHERE e2.photo_id=p.photo_id AND e2.purpose='photo_upload' "
            "ORDER BY e2.recorded_at_epoch DESC,e2.rowid DESC LIMIT 1) ORDER BY p.received_at_epoch,p.photo_id",
            (case_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def read_assigned_contribution_photo(
    database: Path, veterinarian_token: str, case_id: str, photo_id: str, upload_directory: Path, *,
    now: int | None = None, max_bytes: int = 8 * 1024 * 1024,
) -> tuple[bytes, str]:
    """Read an assigned contribution photo only while case and photo sharing consent are current."""
    photos = contribution_case_photos(database, veterinarian_token, case_id, now=now)
    photo = next((item for item in photos if item["photo_id"] == photo_id), None)
    if photo is None:
        raise AuthorizationError("This photograph is not currently available for veterinary review.")
    with _database(database) as connection:
        row = connection.execute(
            "SELECT private_relative_path FROM contribution_photos WHERE photo_id=? AND case_id=?", (photo_id, case_id)
        ).fetchone()
    root = upload_directory.resolve()
    try:
        path = (root / row["private_relative_path"]).resolve(strict=True)
        path.relative_to(root)
    except (OSError, ValueError) as error:
        raise ReviewError("The contribution photograph is unavailable.") from error
    if not path.is_file() or path.stat().st_size <= 0 or path.stat().st_size > max_bytes:
        raise ReviewError("The contribution photograph is unavailable or exceeds the review limit.")
    data = path.read_bytes()
    if data.startswith(b"\xff\xd8\xff"):
        return data, "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, "image/png"
    raise ReviewError("The stored photograph format is unsupported.")


def record_contribution_case_review(
    database: Path, veterinarian_token: str, case_id: str, *, decision: str, label_type: str,
    label_code: str | None, visible_findings: str, uncertainty: str, review_notes: str | None = None,
    supersedes_review_id: str | None = None, now: int | None = None,
) -> str:
    """Append a contribution-case review after assignment and current case consent checks."""
    decision_labels = {
        "veterinarian_confirmed": {"healthy_animal", "veterinarian_confirmed"}, "corrected": {"corrected"},
        "inconclusive": {"unknown_or_inconclusive"}, "rejected": {"rejected"},
    }
    if decision not in decision_labels or label_type not in decision_labels[decision]:
        raise ReviewError("Review decision and label type do not match.")
    visible_findings, uncertainty = visible_findings.strip(), uncertainty.strip()
    if not visible_findings or not uncertainty:
        raise ReviewError("Visible findings and uncertainty must both be recorded.")
    at, review_id = int(time.time()) if now is None else int(now), str(uuid.uuid4())
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, veterinarian_token, at)
        if actor.role != "veterinarian":
            raise AuthorizationError("Veterinarian permission is required.")
        assignment = connection.execute(
            "SELECT assignment_id FROM contribution_review_assignments WHERE case_id=? AND reviewer_user_id=? "
            "AND revoked_at_epoch IS NULL ORDER BY assigned_at_epoch DESC LIMIT 1", (case_id, actor.user_id),
        ).fetchone()
        grant = connection.execute(
            "SELECT granted FROM contribution_case_consent_events WHERE case_id=? AND purpose='case_processing' "
            "ORDER BY recorded_at_epoch DESC,rowid DESC LIMIT 1", (case_id,),
        ).fetchone()
        if assignment is None:
            raise AuthorizationError("This case is not assigned to the signed-in veterinarian.")
        if grant is None or not grant["granted"]:
            raise AuthorizationError("Current case-processing consent is not granted.")
        if supersedes_review_id:
            original = connection.execute(
                "SELECT case_id FROM contribution_case_reviews WHERE review_id=?", (supersedes_review_id,)
            ).fetchone()
            if original is None or original["case_id"] != case_id:
                raise ReviewError("A correction must refer to an earlier review of this case.")
        connection.execute(
            "INSERT INTO contribution_case_reviews (review_id,case_id,assignment_id,reviewer_user_id,decision,label_type,"
            "label_code,visible_findings,uncertainty,review_notes,supersedes_review_id,created_at_epoch) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (review_id,case_id,assignment["assignment_id"],actor.user_id,decision,label_type,
             label_code.strip() if label_code else None,visible_findings,uncertainty,
             review_notes.strip() if review_notes else None,supersedes_review_id,at),
        )
        _audit(connection, actor.user_id, "contribution_case_review_recorded", "contribution_case", case_id,
               {"review_id": review_id, "decision": decision, "label_type": label_type})
    return review_id


def contribution_case_review_history(
    database: Path, token: str, case_id: str, *, now: int | None = None,
) -> list[dict[str, Any]]:
    with _database(database) as connection:
        actor = _principal_for_token(connection, token, int(time.time()) if now is None else int(now))
        if actor.role == "veterinarian":
            assigned = connection.execute(
                "SELECT 1 FROM contribution_review_assignments WHERE case_id=? AND reviewer_user_id=? "
                "AND revoked_at_epoch IS NULL LIMIT 1", (case_id, actor.user_id),
            ).fetchone()
            if assigned is None:
                raise AuthorizationError("This case is not assigned to the signed-in veterinarian.")
            grant = connection.execute(
                "SELECT granted FROM contribution_case_consent_events WHERE case_id=? AND purpose='case_processing' "
                "ORDER BY recorded_at_epoch DESC,rowid DESC LIMIT 1", (case_id,),
            ).fetchone()
            if grant is None or not grant["granted"]:
                raise AuthorizationError("Current case-processing consent is not granted.")
        elif actor.role != "administrator":
            raise AuthorizationError("Veterinarian or administrator permission is required.")
        return [dict(row) for row in connection.execute(
            "SELECT review_id,case_id,reviewer_user_id,decision,label_type,label_code,visible_findings,uncertainty,"
            "review_notes,supersedes_review_id,created_at_epoch FROM contribution_case_reviews "
            "WHERE case_id=? ORDER BY created_at_epoch,review_id", (case_id,),
        ).fetchall()]


def administrator_review_case_page(
    database: Path, administrator_token: str, *, query: str = "", page: int = 1, page_size: int = 25,
    assignment: str = "all", review: str = "all", now: int | None = None,
) -> dict[str, Any]:
    """Search and paginate case summaries for an authenticated administrator."""
    if not isinstance(query, str) or len(query) > 200:
        raise ReviewError("Search text must be 200 characters or fewer.")
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise ReviewError("Page must be a positive integer.")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 100:
        raise ReviewError("Page size must be between 1 and 100.")
    if assignment not in {"all", "assigned", "unassigned"} or review not in {"all", "pending", "reviewed"}:
        raise ReviewError("Case filters are invalid.")
    if page > (2**63 - 1) // page_size:
        raise ReviewError("Page is outside the supported range.")
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    with _database(database) as connection:
        actor = _principal_for_token(connection, administrator_token, int(time.time()) if now is None else now)
        if actor.role != "administrator":
            raise AuthorizationError("Administrator permission is required.")
        combined = """
            SELECT 'legacy' AS case_type,CAST(o.observation_id AS TEXT) AS case_ref,
                   COALESCE(o.bird_type,'') AS bird_type,COALESCE(o.visible_symptoms,'') AS visible_symptoms,
                   COALESCE(o.created_at,'') AS created_at,0 AS created_sort,
                   EXISTS(SELECT 1 FROM review_assignments a WHERE a.observation_id=o.observation_id
                          AND a.revoked_at IS NULL) AS is_assigned,
                   (SELECT COUNT(*) FROM veterinary_case_reviews r WHERE r.observation_id=o.observation_id) AS review_count
            FROM image_observations o WHERE o.deleted_at IS NULL
            UNION ALL
            SELECT 'contribution',c.case_id,
                   COALESCE(json_extract(c.case_metadata_json,'$.bird_type'),json_extract(c.case_metadata_json,'$.species'),''),
                   COALESCE(json_extract(c.case_metadata_json,'$.visible_symptoms'),json_extract(c.case_metadata_json,'$.symptoms'),''),
                   CAST(c.created_at_epoch AS TEXT),c.created_at_epoch,
                   EXISTS(SELECT 1 FROM contribution_review_assignments a WHERE a.case_id=c.case_id
                          AND a.revoked_at_epoch IS NULL),
                   (SELECT COUNT(*) FROM contribution_case_reviews r WHERE r.case_id=c.case_id)
            FROM contribution_cases c
        """
        clauses = ["(case_ref LIKE ? ESCAPE '\\' OR bird_type LIKE ? ESCAPE '\\' OR visible_symptoms LIKE ? ESCAPE '\\')"]
        parameters: list[Any] = [pattern, pattern, pattern]
        if assignment != "all":
            clauses.append("is_assigned=?")
            parameters.append(int(assignment == "assigned"))
        if review != "all":
            clauses.append("(review_count>0)" if review == "reviewed" else "(review_count=0)")
        where = " AND ".join(clauses)
        total = int(connection.execute(f"SELECT COUNT(*) FROM ({combined}) cases WHERE {where}", parameters).fetchone()[0])
        offset = (page - 1) * page_size
        rows = connection.execute(
            f"SELECT case_type,case_ref,bird_type,visible_symptoms,created_at,is_assigned,review_count "
            f"FROM ({combined}) cases WHERE {where} ORDER BY created_sort DESC,case_type,case_ref LIMIT ? OFFSET ?",
            [*parameters, page_size, offset],
        ).fetchall()
        return {
            "cases": [dict(row) for row in rows], "page": page, "page_size": page_size,
            "total": total, "pages": (total + page_size - 1) // page_size,
        }


def read_assigned_case_photo(
    database: Path,
    veterinarian_token: str,
    observation_id: int,
    upload_directory: Path,
    *,
    now: int | None = None,
    max_bytes: int = 8 * 1024 * 1024,
) -> tuple[bytes, str]:
    """Read one legacy case image only for its assigned, active veterinarian."""
    with _database(database) as connection:
        actor = _principal_for_token(connection, veterinarian_token, int(time.time()) if now is None else int(now))
        if actor.role != "veterinarian":
            raise AuthorizationError("Veterinarian permission is required.")
        row = connection.execute(
            "SELECT o.image_storage_key FROM image_observations o "
            "JOIN review_assignments a ON a.observation_id=o.observation_id "
            "WHERE o.observation_id=? AND a.reviewer_user_id=? AND a.revoked_at IS NULL "
            "AND o.deleted_at IS NULL ORDER BY a.assigned_at DESC LIMIT 1",
            (observation_id, actor.user_id),
        ).fetchone()
        if row is None:
            raise AuthorizationError("This case is not assigned to the signed-in veterinarian.")
        key = row["image_storage_key"]
    if not key:
        raise ReviewError("This case has no stored photograph.")
    root = upload_directory.resolve()
    try:
        path = (root / key).resolve(strict=True)
        path.relative_to(root)
    except (OSError, ValueError) as error:
        raise ReviewError("The case photograph is unavailable.") from error
    if not path.is_file() or path.stat().st_size <= 0 or path.stat().st_size > max_bytes:
        raise ReviewError("The case photograph is unavailable or exceeds the review limit.")
    data = path.read_bytes()
    if data.startswith(b"\xff\xd8\xff"):
        media_type = "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        media_type = "image/png"
    else:
        raise ReviewError("The stored photograph format is unsupported.")
    return data, media_type


def record_case_review(
    database: Path,
    veterinarian_token: str,
    observation_id: int,
    *,
    decision: str,
    label_type: str,
    label_code: str | None,
    visible_findings: str,
    uncertainty: str,
    review_notes: str | None = None,
    supersedes_review_id: str | None = None,
    now: int | None = None,
) -> str:
    """Append a veterinarian decision for a case currently assigned to them."""
    decision_labels = {
        "veterinarian_confirmed": {"healthy_animal", "veterinarian_confirmed"},
        "corrected": {"corrected"},
        "inconclusive": {"unknown_or_inconclusive"},
        "rejected": {"rejected"},
    }
    if decision not in decision_labels or label_type not in decision_labels[decision]:
        raise ReviewError("Review decision and label type do not match.")
    visible_findings = visible_findings.strip()
    uncertainty = uncertainty.strip()
    if not visible_findings or not uncertainty:
        raise ReviewError("Visible findings and uncertainty must both be recorded.")
    label_code = label_code.strip() if label_code else None
    review_notes = review_notes.strip() if review_notes else None
    at = int(time.time()) if now is None else int(now)
    review_id = str(uuid.uuid4())
    with _database(database) as connection:
        connection.execute("BEGIN IMMEDIATE")
        actor = _principal_for_token(connection, veterinarian_token, at)
        if actor.role != "veterinarian":
            raise AuthorizationError("Veterinarian permission is required.")
        assignment = connection.execute(
            "SELECT a.assignment_id FROM review_assignments a "
            "JOIN image_observations o ON o.observation_id=a.observation_id "
            "WHERE a.observation_id=? AND a.reviewer_user_id=? AND a.revoked_at IS NULL "
            "AND o.deleted_at IS NULL ORDER BY a.assigned_at DESC LIMIT 1",
            (observation_id, actor.user_id),
        ).fetchone()
        if assignment is None:
            raise AuthorizationError("This case is not assigned to the signed-in veterinarian.")
        if supersedes_review_id:
            original = connection.execute(
                "SELECT observation_id FROM veterinary_case_reviews WHERE review_id=?",
                (supersedes_review_id,),
            ).fetchone()
            if original is None or int(original["observation_id"]) != observation_id:
                raise ReviewError("A correction must refer to an earlier review of this case.")
        connection.execute(
            "INSERT INTO veterinary_case_reviews "
            "(review_id, observation_id, assignment_id, reviewer_user_id, decision, label_type, "
            "label_code, visible_findings, uncertainty, review_notes, supersedes_review_id, created_at_epoch) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                review_id, observation_id, assignment["assignment_id"], actor.user_id,
                decision, label_type, label_code, visible_findings, uncertainty,
                review_notes, supersedes_review_id, at,
            ),
        )
        _audit(
            connection, actor.user_id, "veterinary_case_review_recorded", "case",
            str(observation_id), {"review_id": review_id, "decision": decision, "label_type": label_type},
        )
    return review_id


def case_review_history(database: Path, veterinarian_token: str, observation_id: int, *, now: int | None = None) -> list[dict[str, Any]]:
    """Return append-only review events to an assigned veterinarian or administrator."""
    with _database(database) as connection:
        actor = _principal_for_token(connection, veterinarian_token, int(time.time()) if now is None else int(now))
        if actor.role == "veterinarian":
            assigned = connection.execute(
                "SELECT 1 FROM review_assignments WHERE observation_id=? AND reviewer_user_id=? "
                "AND revoked_at IS NULL LIMIT 1",
                (observation_id, actor.user_id),
            ).fetchone()
            if assigned is None:
                raise AuthorizationError("This case is not assigned to the signed-in veterinarian.")
        elif actor.role != "administrator":
            raise AuthorizationError("Veterinarian or administrator permission is required.")
        return [
            dict(row) for row in connection.execute(
                "SELECT review_id, observation_id, reviewer_user_id, decision, label_type, label_code, "
                "visible_findings, uncertainty, review_notes, supersedes_review_id, created_at, created_at_epoch "
                "FROM veterinary_case_reviews WHERE observation_id=? ORDER BY created_at_epoch, review_id",
                (observation_id,),
            ).fetchall()
        ]
