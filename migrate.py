"""Back up and migrate an existing VetSense SQLite database."""

from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "vetsense.db"
SCHEMA = ROOT / "db" / "schema.sql"


def check_database_integrity(database: Path) -> None:
    """Raise if SQLite integrity or declared foreign-key relationships fail."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")
    with sqlite3.connect(database) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise sqlite3.DatabaseError(f"Database integrity check failed: {result}")
        foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_key_errors:
            raise sqlite3.IntegrityError(
                f"Database has foreign-key violations: {foreign_key_errors[:5]}"
            )


def restore_backup(backup: Path, destination: Path) -> Path:
    """Restore a verified backup to a new path without overwriting any file."""
    if not backup.is_file():
        raise FileNotFoundError(f"Backup not found: {backup}")
    if destination.exists():
        raise FileExistsError(f"Restore destination already exists: {destination}")
    if not destination.parent.is_dir():
        raise FileNotFoundError(f"Restore directory does not exist: {destination.parent}")
    check_database_integrity(backup)

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".restore", dir=destination.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with sqlite3.connect(backup) as source, sqlite3.connect(temporary) as target:
            source.backup(target)
        check_database_integrity(temporary)
        # link() fails atomically if another process created destination meanwhile.
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def migrate_database(database: Path = DEFAULT_DB) -> Path:
    """Add review versioning and current-version approval/edit rules.

    A timestamped SQLite backup is created before any database changes. The
    schema migration itself runs in a transaction and can safely be repeated.
    """
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")

    suffix = 0
    while True:
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        suffix_text = f".{suffix}" if suffix else ""
        backup = database.with_name(f"{database.name}.{timestamp}{suffix_text}.bak")
        try:
            # Reserve atomically so concurrent migrations cannot select and
            # overwrite the same backup name.
            descriptor = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(descriptor)
            break
        except FileExistsError:
            suffix += 1

    with sqlite3.connect(database) as source, sqlite3.connect(backup) as target:
        source.backup(target)
    try:
        os.chmod(backup, 0o600)
    except OSError:
        # Permission semantics differ on some platforms; integrity verification
        # still runs and the limitation is documented for non-POSIX systems.
        pass
    check_database_integrity(backup)

    schema = SCHEMA.read_text(encoding="utf-8")
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(reviews)")
        }
        try:
            connection.execute("BEGIN")
            if "content_version" not in columns:
                connection.execute(
                    "ALTER TABLE reviews ADD COLUMN content_version "
                    "INTEGER NOT NULL DEFAULT 0"
                )
            source_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(sources)")
            }
            new_source_columns = {
                "source_category": "TEXT",
                "species_covered": "TEXT",
                "diseases_covered": "TEXT",
                "information_type": "TEXT",
                "access_restrictions": "TEXT",
                "verification_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "last_reviewed_at": "TEXT",
                "access_permission_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "internal_research_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "ml_training_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "validation_testing_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "commercial_model_use_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "original_material_redistribution_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "trained_weights_distribution_status": "TEXT NOT NULL DEFAULT 'unreviewed'",
                "data_use_eligibility_class": "TEXT NOT NULL DEFAULT 'E'",
                "legal_review_required": "INTEGER NOT NULL DEFAULT 1 CHECK(legal_review_required IN (0,1))",
                "rights_terms_url": "TEXT",
                "rights_review_notes": "TEXT",
            }
            for name, definition in new_source_columns.items():
                if name not in source_columns:
                    connection.execute(
                        f"ALTER TABLE sources ADD COLUMN {name} {definition}"
                    )
            observation_columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(image_observations)")
            }
            new_observation_columns = {
                "visible_symptoms": "TEXT",
                "affected_duration": "TEXT",
                "analysis_status": (
                    "TEXT NOT NULL DEFAULT 'pending' "
                    "CHECK(analysis_status IN ('pending','analysis_unavailable','completed'))"
                ),
                "analysis_result_json": "TEXT",
                "client_case_id": "TEXT",
                "sync_payload_sha256": "TEXT",
            }
            for name, definition in new_observation_columns.items():
                if name not in observation_columns:
                    connection.execute(
                        f"ALTER TABLE image_observations ADD COLUMN {name} {definition}"
                    )
            # CREATE TABLE / index / trigger statements in schema.sql are
            # idempotent. Existing tables are retained; triggers and views are added.
            statement = ""
            for line in schema.splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    if statement.strip() and not statement.lstrip().upper().startswith("PRAGMA"):
                        connection.execute(statement)
                    statement = ""
            if statement.strip():
                raise sqlite3.OperationalError("Incomplete SQL statement in schema")
            invalid_active_content = connection.execute(
                "SELECT c.content_id FROM content_items c "
                "WHERE c.status IN ('approved','published') AND NOT EXISTS ("
                "SELECT 1 FROM reviews r WHERE r.content_id = c.content_id "
                "AND r.content_version = c.version AND r.decision = 'approved' "
                "AND trim(r.reviewer_name) <> '' AND r.review_date IS NOT NULL "
                "AND trim(r.review_date) <> '' AND r.review_id = ("
                "SELECT MAX(latest.review_id) FROM reviews latest "
                "WHERE latest.content_id = c.content_id AND latest.content_version = c.version)) LIMIT 1"
            ).fetchone()
            if invalid_active_content:
                raise sqlite3.IntegrityError(
                    "Existing approved/published content has no approved current-version review; "
                    "reconcile content_id " + str(invalid_active_content[0]) + " before migration."
                )
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise sqlite3.DatabaseError(f"Migration integrity check failed: {integrity}")
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_key_errors:
                raise sqlite3.IntegrityError(
                    f"Migration created foreign-key violations: {foreign_key_errors[:5]}"
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    check_database_integrity(database)
    try:
        os.chmod(database, 0o600)
    except OSError:
        pass
    return backup


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    parser.add_argument("--restore-from", type=Path, help="Restore a verified backup to --db (destination must not exist)")
    args = parser.parse_args()
    if args.restore_from:
        restored = restore_backup(args.restore_from, args.db)
        print(f"Restored verified backup to {restored}")
        return
    backup = migrate_database(args.db)
    print(f"Migrated {args.db}; backup saved to {backup}")


if __name__ == "__main__":
    main()
