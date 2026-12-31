"""Import the reviewed knowledge-source registry into the existing SQLite sources table."""

from __future__ import annotations

import argparse
import csv
import sqlite3
from pathlib import Path

from migrate import DEFAULT_DB, ROOT, migrate_database


DEFAULT_REGISTRY = ROOT / "registries" / "knowledge_sources.csv"
REQUIRED_FIELDS = {
    "source_id", "source_name", "url", "source_category", "region_relevance",
    "species_covered", "diseases_covered", "information_type",
    "licence_or_access_restrictions", "verification_status", "date_added",
    "date_last_reviewed", "source_notes", "access_permission_status",
    "internal_research_status", "ml_training_status", "validation_testing_status",
    "commercial_model_use_status", "original_material_redistribution_status",
    "trained_weights_distribution_status", "data_use_eligibility_class",
    "legal_review_required", "rights_terms_url", "rights_review_notes",
}


def read_registry(path: Path = DEFAULT_REGISTRY) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not REQUIRED_FIELDS.issubset(reader.fieldnames or []):
            raise ValueError("Knowledge source registry is missing required columns.")
        rows = []
        seen_ids: set[str] = set()
        for row in reader:
            cleaned = {key: (value or "").strip() for key, value in row.items()}
            if not cleaned["source_id"] or not cleaned["source_name"] or not cleaned["url"]:
                raise ValueError("Every knowledge source needs an ID, name, and URL.")
            if cleaned["source_id"] in seen_ids:
                raise ValueError(f"Duplicate source_id: {cleaned['source_id']}")
            seen_ids.add(cleaned["source_id"])
            rows.append(cleaned)
    return rows


def register_sources(database: Path, registry_path: Path = DEFAULT_REGISTRY) -> tuple[int, int]:
    """Idempotently upsert registry metadata without linking or approving content."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")
    records = read_registry(registry_path)
    inserted = 0
    updated = 0
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        table_columns = {row[1] for row in connection.execute("PRAGMA table_info(sources)")}
        needed = {
            "source_category", "species_covered", "diseases_covered", "information_type",
            "access_restrictions", "verification_status", "last_reviewed_at",
            "access_permission_status", "internal_research_status", "ml_training_status",
            "validation_testing_status", "commercial_model_use_status",
            "original_material_redistribution_status", "trained_weights_distribution_status",
            "data_use_eligibility_class", "legal_review_required", "rights_terms_url",
            "rights_review_notes",
        }
        if not needed.issubset(table_columns):
            raise RuntimeError("Source metadata columns are missing. Run python3 migrate.py first.")
        for record in records:
            values = (
                record["source_name"],
                record["source_name"],
                record["url"],
                record["date_last_reviewed"],
                record["region_relevance"],
                record["licence_or_access_restrictions"],
                record["source_category"],
                record["species_covered"],
                record["diseases_covered"],
                record["information_type"],
                record["licence_or_access_restrictions"],
                record["verification_status"],
                record["date_last_reviewed"],
                record["source_notes"],
                record["access_permission_status"], record["internal_research_status"],
                record["ml_training_status"], record["validation_testing_status"],
                record["commercial_model_use_status"],
                record["original_material_redistribution_status"],
                record["trained_weights_distribution_status"],
                record["data_use_eligibility_class"], int(record["legal_review_required"]),
                record["rights_terms_url"], record["rights_review_notes"],
            )
            existing = connection.execute(
                "SELECT source_id FROM sources WHERE url = ? ORDER BY source_id LIMIT 1",
                (record["url"],),
            ).fetchone()
            if existing:
                connection.execute(
                    "UPDATE sources SET title=?, organisation_or_author=?, access_date=?, "
                    "region_relevance=?, licence_notes=?, source_category=?, species_covered=?, "
                    "diseases_covered=?, information_type=?, access_restrictions=?, "
                    "verification_status=?, last_reviewed_at=?, source_quality_notes=?, "
                    "access_permission_status=?, internal_research_status=?, ml_training_status=?, "
                    "validation_testing_status=?, commercial_model_use_status=?, "
                    "original_material_redistribution_status=?, trained_weights_distribution_status=?, "
                    "data_use_eligibility_class=?, legal_review_required=?, rights_terms_url=?, rights_review_notes=? "
                    "WHERE source_id=?",
                    (*values[:2], *values[3:], int(existing[0])),
                )
                updated += 1
            else:
                connection.execute(
                    "INSERT INTO sources (title, organisation_or_author, url, access_date, "
                    "region_relevance, licence_notes, source_category, species_covered, "
                    "diseases_covered, information_type, access_restrictions, verification_status, "
                    "last_reviewed_at, source_quality_notes, access_permission_status, "
                    "internal_research_status, ml_training_status, validation_testing_status, "
                    "commercial_model_use_status, original_material_redistribution_status, "
                    "trained_weights_distribution_status, data_use_eligibility_class, "
                    "legal_review_required, rights_terms_url, rights_review_notes) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    values,
                )
                inserted += 1
    return inserted, updated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    args = parser.parse_args()
    backup = migrate_database(args.db)
    inserted, updated = register_sources(args.db, args.registry)
    print(f"Registered {inserted} source rows and refreshed {updated}; database backup: {backup}")


if __name__ == "__main__":
    main()
