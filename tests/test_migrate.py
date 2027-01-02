import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import migrate
from migrate import check_database_integrity, migrate_database, restore_backup
from legacy_db import create_legacy_database


class MigrationAndRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = self.root / "working.db"
        create_legacy_database(self.database)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO sources (title, organisation_or_author) VALUES (?, ?)",
                ("PLACEHOLDER preservation test source", "PLACEHOLDER"),
            )
            connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body) "
                "VALUES ('PLACEHOLDER-MIGRATION', 'PLACEHOLDER migration item', 'lesson', 'PLACEHOLDER body')"
            )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_migration_backup_precedes_changes_and_migration_is_repeatable(self) -> None:
        first_backup = migrate_database(self.database)
        second_backup = migrate_database(self.database)
        self.assertNotEqual(first_backup, second_backup)
        self.assertTrue(first_backup.is_file())
        self.assertTrue(second_backup.is_file())
        self.assertEqual(stat.S_IMODE(first_backup.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.database.stat().st_mode), 0o600)
        check_database_integrity(first_backup)
        with sqlite3.connect(first_backup) as connection:
            before_fields = {row[1] for row in connection.execute("PRAGMA table_info(sources)")}
            before_review_fields = {row[1] for row in connection.execute("PRAGMA table_info(reviews)")}
            before_observation_fields = {row[1] for row in connection.execute("PRAGMA table_info(image_observations)")}
        with sqlite3.connect(self.database) as connection:
            after_fields = {row[1] for row in connection.execute("PRAGMA table_info(sources)")}
            after_review_fields = {row[1] for row in connection.execute("PRAGMA table_info(reviews)")}
            after_observation_fields = {row[1] for row in connection.execute("PRAGMA table_info(image_observations)")}
            indexes = {row[1] for row in connection.execute("PRAGMA index_list(reviews)")}
            observation_indexes = {row[1] for row in connection.execute("PRAGMA index_list(image_observations)")}
            contribution_review_tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
                    "('contribution_review_assignments','contribution_case_reviews')"
                )
            }
            source_count = connection.execute("SELECT count(*) FROM sources").fetchone()[0]
            content = connection.execute(
                "SELECT title, status FROM content_items WHERE content_code='PLACEHOLDER-MIGRATION'"
            ).fetchone()
        self.assertNotIn("source_category", before_fields)
        self.assertNotIn("content_version", before_review_fields)
        self.assertNotIn("client_case_id", before_observation_fields)
        self.assertIn("source_category", after_fields)
        self.assertIn("content_version", after_review_fields)
        self.assertIn("client_case_id", after_observation_fields)
        self.assertIn("sync_payload_sha256", after_observation_fields)
        self.assertIn("idx_observation_client_case_id", observation_indexes)
        self.assertIn("idx_reviews_content_version_decision", indexes)
        self.assertEqual(contribution_review_tables, {"contribution_review_assignments", "contribution_case_reviews"})
        self.assertEqual(source_count, 1)
        self.assertEqual(content, ("PLACEHOLDER migration item", "draft"))
        check_database_integrity(self.database)

    def test_failed_migration_rolls_back_schema_and_data(self) -> None:
        bad_schema = self.root / "broken_schema.sql"
        bad_schema.write_text(
            "CREATE TABLE migration_should_rollback (value TEXT);\n"
            "CREATE TABLE incomplete (\n",
            encoding="utf-8",
        )
        with patch.object(migrate, "SCHEMA", bad_schema):
            with self.assertRaisesRegex(sqlite3.OperationalError, "Incomplete SQL statement"):
                migrate_database(self.database)
        with sqlite3.connect(self.database) as connection:
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='migration_should_rollback'"
            ).fetchone()
            source_fields = {row[1] for row in connection.execute("PRAGMA table_info(sources)")}
            content = connection.execute(
                "SELECT title FROM content_items WHERE content_code='PLACEHOLDER-MIGRATION'"
            ).fetchone()
        self.assertIsNone(table)
        self.assertNotIn("source_category", source_fields)
        self.assertEqual(content, ("PLACEHOLDER migration item",))
        backups = sorted(self.root.glob("working.db.*.bak"))
        self.assertEqual(len(backups), 1)
        check_database_integrity(backups[0])

    def test_backup_restore_recovers_data_and_refuses_overwrite(self) -> None:
        backup = migrate_database(self.database)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE content_items SET title='PLACEHOLDER changed after backup' "
                "WHERE content_code='PLACEHOLDER-MIGRATION'"
            )
        restored = self.root / "restored.db"
        self.assertEqual(restore_backup(backup, restored), restored)
        with sqlite3.connect(restored) as connection:
            title = connection.execute(
                "SELECT title FROM content_items WHERE content_code='PLACEHOLDER-MIGRATION'"
            ).fetchone()[0]
        self.assertEqual(title, "PLACEHOLDER migration item")
        check_database_integrity(restored)
        with self.assertRaises(FileExistsError):
            restore_backup(backup, restored)

    def test_corrupt_backup_is_not_restored(self) -> None:
        corrupt = self.root / "corrupt.bak"
        corrupt.write_bytes(b"not sqlite")
        with self.assertRaises(sqlite3.DatabaseError):
            restore_backup(corrupt, self.root / "bad_restore.db")
        self.assertFalse((self.root / "bad_restore.db").exists())


if __name__ == "__main__":
    unittest.main()
