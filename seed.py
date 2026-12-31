"""Add clearly marked placeholder sources and lessons to a VetSense database."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path


DEFAULT_DB = Path(__file__).parent / "data" / "vetsense.db"

SOURCES = (
    {
        "title": "PLACEHOLDER source: poultry biosecurity",
        "organisation_or_author": "PLACEHOLDER — source details not yet researched",
        "url": None,
        "region_relevance": "PLACEHOLDER — confirm Nigeria relevance",
        "licence_notes": "PLACEHOLDER — verify permitted use before publication",
        "source_quality_notes": "PLACEHOLDER — not a real citation; replace before review",
    },
    {
        "title": "PLACEHOLDER source: chick brooding education",
        "organisation_or_author": "PLACEHOLDER — source details not yet researched",
        "url": None,
        "region_relevance": "PLACEHOLDER — confirm Nigeria relevance",
        "licence_notes": "PLACEHOLDER — verify permitted use before publication",
        "source_quality_notes": "PLACEHOLDER — not a real citation; replace before review",
    },
)

LESSONS = (
    {
        "content_code": "PLACEHOLDER-BIOSECURITY-001",
        "title": "PLACEHOLDER lesson: poultry biosecurity basics",
        "content_type": "lesson",
        "audience": "PLACEHOLDER — general poultry audience",
        "region_relevance": "PLACEHOLDER — confirm Nigeria relevance",
        "summary": "PLACEHOLDER — educational outline; veterinary review required.",
        "body": "PLACEHOLDER. Add original, sourced educational content after research and review.",
        "limitations": "PLACEHOLDER. This sample is not guidance for managing a flock.",
        "seek_vet_guidance": "PLACEHOLDER. Add reviewed escalation guidance before publication.",
        "author": "PLACEHOLDER",
        "lesson_level": "introductory",
        "estimated_minutes": 5,
        "learning_objectives": "PLACEHOLDER — add reviewed learning objectives",
        "source_title": "PLACEHOLDER source: poultry biosecurity",
    },
    {
        "content_code": "PLACEHOLDER-BROODING-001",
        "title": "PLACEHOLDER lesson: brooding foundations",
        "content_type": "lesson",
        "audience": "PLACEHOLDER — chick keepers",
        "region_relevance": "PLACEHOLDER — confirm Nigeria relevance",
        "summary": "PLACEHOLDER — educational outline; veterinary review required.",
        "body": "PLACEHOLDER. Add original, sourced educational content after research and review.",
        "limitations": "PLACEHOLDER. This sample is not husbandry instructions.",
        "seek_vet_guidance": "PLACEHOLDER. Add reviewed escalation guidance before publication.",
        "author": "PLACEHOLDER",
        "lesson_level": "introductory",
        "estimated_minutes": 5,
        "learning_objectives": "PLACEHOLDER — add reviewed learning objectives",
        "source_title": "PLACEHOLDER source: chick brooding education",
    },
    {
        "content_code": "PLACEHOLDER-OBSERVATION-001",
        "title": "PLACEHOLDER lesson: describing visible observations",
        "content_type": "lesson",
        "audience": "PLACEHOLDER — general poultry audience",
        "region_relevance": "PLACEHOLDER — confirm Nigeria relevance",
        "summary": "PLACEHOLDER — educational outline; veterinary review required.",
        "body": "PLACEHOLDER. Add reviewed guidance on neutral visible descriptions and image limits.",
        "visible_features": "PLACEHOLDER — no real observation supplied",
        "limitations": "An ordinary photo cannot confirm a disease. PLACEHOLDER sample only.",
        "seek_vet_guidance": "PLACEHOLDER. Add reviewed escalation guidance before publication.",
        "author": "PLACEHOLDER",
        "lesson_level": "introductory",
        "estimated_minutes": 5,
        "learning_objectives": "PLACEHOLDER — add reviewed learning objectives",
        "source_title": "PLACEHOLDER source: poultry biosecurity",
    },
)


def seed_database(database: Path = DEFAULT_DB) -> None:
    """Insert placeholder sources and three draft lessons, safely repeatable."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        source_ids: dict[str, int] = {}
        for source in SOURCES:
            row = connection.execute(
                "SELECT source_id FROM sources WHERE title = ?", (source["title"],)
            ).fetchone()
            if row is None:
                columns = ", ".join(source)
                placeholders = ", ".join("?" for _ in source)
                cursor = connection.execute(
                    f"INSERT INTO sources ({columns}) VALUES ({placeholders})",
                    tuple(source.values()),
                )
                source_ids[source["title"]] = int(cursor.lastrowid)
            else:
                source_ids[source["title"]] = int(row[0])

        for lesson in LESSONS:
            existing = connection.execute(
                "SELECT content_id FROM content_items WHERE content_code = ?",
                (lesson["content_code"],),
            ).fetchone()
            if existing is None:
                content_fields = {
                    key: value
                    for key, value in lesson.items()
                    if key not in {"lesson_level", "estimated_minutes", "learning_objectives", "source_title"}
                }
                content_fields["status"] = "draft"
                columns = ", ".join(content_fields)
                placeholders = ", ".join("?" for _ in content_fields)
                cursor = connection.execute(
                    f"INSERT INTO content_items ({columns}) VALUES ({placeholders})",
                    tuple(content_fields.values()),
                )
                content_id = int(cursor.lastrowid)
                connection.execute(
                    "INSERT INTO lessons (content_id, lesson_level, estimated_minutes, learning_objectives) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        content_id,
                        lesson["lesson_level"],
                        lesson["estimated_minutes"],
                        lesson["learning_objectives"],
                    ),
                )
            else:
                content_id = int(existing[0])

            source_id = source_ids[lesson["source_title"]]
            connection.execute(
                "INSERT OR IGNORE INTO content_sources (content_id, source_id, note) VALUES (?, ?, ?)",
                (content_id, source_id, "PLACEHOLDER association; replace with verified source mapping"),
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    args = parser.parse_args()
    seed_database(args.db)
    print(f"Seeded placeholder records in {args.db}")


if __name__ == "__main__":
    main()
