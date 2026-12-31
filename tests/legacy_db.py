"""Build the pre-migration SQLite shape used by migration tests."""

from __future__ import annotations

import sqlite3
from pathlib import Path


LEGACY_SCHEMA = """
CREATE TABLE sources (
    source_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    organisation_or_author TEXT,
    url TEXT,
    publication_date TEXT,
    access_date TEXT,
    region_relevance TEXT,
    licence_notes TEXT,
    source_quality_notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE content_items (
    content_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    content_type TEXT NOT NULL,
    audience TEXT,
    region_relevance TEXT,
    summary TEXT,
    body TEXT NOT NULL,
    visible_features TEXT,
    limitations TEXT,
    seek_vet_guidance TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','under_review','approved','published','outdated','withdrawn')),
    version INTEGER NOT NULL DEFAULT 1,
    author TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    next_review_date TEXT
);
CREATE TABLE reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id INTEGER NOT NULL,
    reviewer_name TEXT NOT NULL,
    credentials TEXT,
    review_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decision TEXT NOT NULL CHECK(decision IN ('approved','changes_required','rejected')),
    comments TEXT,
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE CASCADE
);
CREATE TABLE image_observations (
    observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_reference TEXT,
    animal_group TEXT NOT NULL DEFAULT 'poultry',
    bird_type TEXT,
    image_category TEXT,
    image_storage_key TEXT,
    consent_to_process INTEGER NOT NULL DEFAULT 0 CHECK(consent_to_process IN (0,1)),
    consent_to_retain INTEGER NOT NULL DEFAULT 0 CHECK(consent_to_retain IN (0,1)),
    image_quality_status TEXT CHECK(image_quality_status IN ('pending','usable','retake_needed','unsupported','uncertain')),
    visible_observations TEXT,
    educational_context TEXT,
    limitations_shown TEXT,
    escalation_message TEXT,
    model_name TEXT,
    model_version TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);
"""


def create_legacy_database(database: Path) -> None:
    """Create the old schema shape that migrate_database is meant to upgrade."""
    with sqlite3.connect(database) as connection:
        connection.executescript(LEGACY_SCHEMA)
