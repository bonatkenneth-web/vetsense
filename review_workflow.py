"""Transaction-safe helpers for the versioned veterinary content review flow."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path


class ReviewWorkflowError(ValueError):
    """Raised when a review action does not match the current content state."""


def submit_for_review(database: Path, content_id: int) -> int:
    """Move a draft to under_review and return the version being submitted."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT status, version FROM content_items WHERE content_id = ?",
            (content_id,),
        ).fetchone()
        if row is None:
            raise ReviewWorkflowError("Content item was not found.")
        status, version = row
        if status == "draft":
            connection.execute(
                "UPDATE content_items SET status = 'under_review' WHERE content_id = ?",
                (content_id,),
            )
        elif status != "under_review":
            raise ReviewWorkflowError("Only draft or under-review content can be submitted for review.")
        return int(version)


def record_review(
    database: Path,
    content_id: int,
    reviewed_version: int,
    reviewer_name: str,
    decision: str,
    *,
    credentials: str | None = None,
    comments: str | None = None,
    review_date: str | None = None,
) -> int:
    """Record a current-version decision and atomically apply approval if granted."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")
    reviewer_name = reviewer_name.strip()
    if not reviewer_name:
        raise ReviewWorkflowError("Reviewer identity is required.")
    if decision not in {"approved", "changes_required", "rejected"}:
        raise ReviewWorkflowError("Review decision is not supported.")
    if reviewed_version < 1:
        raise ReviewWorkflowError("Reviewed version must be a positive integer.")
    decision_date = review_date or date.today().isoformat()
    if not decision_date.strip():
        raise ReviewWorkflowError("Review date is required.")

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT status, version FROM content_items WHERE content_id = ?",
            (content_id,),
        ).fetchone()
        if row is None:
            raise ReviewWorkflowError("Content item was not found.")
        status, current_version = row
        if status != "under_review":
            raise ReviewWorkflowError("Content must be under review before a decision is recorded.")
        if int(current_version) != reviewed_version:
            raise ReviewWorkflowError("Review version does not match the current content version.")
        cursor = connection.execute(
            "INSERT INTO reviews (content_id, content_version, reviewer_name, credentials, "
            "review_date, decision, comments) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                content_id,
                reviewed_version,
                reviewer_name,
                credentials.strip() if credentials else None,
                decision_date,
                decision,
                comments.strip() if comments else None,
            ),
        )
        if decision == "approved":
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (content_id,),
            )
        return int(cursor.lastrowid)
