"""Back up and migrate an existing VetSense SQLite database."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "vetsense.db"
SCHEMA = ROOT / "db" / "schema.sql"


def migrate_database(database: Path = DEFAULT_DB) -> Path | None:
    """Add review versioning and current-version approval/edit rules.

    A timestamped SQLite backup is created before any database changes. The
    schema migration itself runs in a transaction and can safely be repeated.
    """
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")

    backup = database.with_name(
        f"{database.name}.{datetime.now().strftime('%Y%m%d%H%M%S')}.bak"
    )
    suffix = 1
    while backup.exists():
        backup = database.with_name(
            f"{database.name}.{datetime.now().strftime('%Y%m%d%H%M%S')}.{suffix}.bak"
        )
        suffix += 1

    with sqlite3.connect(database) as source, sqlite3.connect(backup) as target:
        source.backup(target)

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
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    return backup


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    args = parser.parse_args()
    backup = migrate_database(args.db)
    print(f"Migrated {args.db}; backup saved to {backup}")


if __name__ == "__main__":
    main()
