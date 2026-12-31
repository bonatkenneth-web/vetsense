import sqlite3
import tempfile
import unittest
from pathlib import Path

from migrate import migrate_database
from register_knowledge_sources import read_registry, register_sources


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
REGISTRY = ROOT / "registries" / "knowledge_sources.csv"


class KnowledgeSourceRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "sources.db"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_registry_has_required_metadata_and_explicit_review_states(self) -> None:
        records = read_registry(REGISTRY)
        self.assertGreaterEqual(len(records), 10)
        self.assertTrue(all(row["date_added"] and row["date_last_reviewed"] for row in records))
        self.assertTrue(all(row["licence_or_access_restrictions"] for row in records))
        self.assertTrue(any(row["source_id"] == "nvri" for row in records))
        self.assertTrue(any(row["source_id"] == "fmld_nigeria" for row in records))
        self.assertTrue(all(row["data_use_eligibility_class"] in {"A", "B", "C", "D", "E"} for row in records))
        self.assertTrue(all(row["legal_review_required"] in {"0", "1"} for row in records))
        self.assertTrue(all(row["trained_weights_distribution_status"] for row in records))

    def test_source_rows_register_idempotently_without_approving_content(self) -> None:
        self.assertEqual(register_sources(self.database, REGISTRY), (11, 0))
        self.assertEqual(register_sources(self.database, REGISTRY), (0, 11))
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM sources").fetchone()[0], 11)
            self.assertEqual(connection.execute("SELECT count(*) FROM content_items").fetchone()[0], 0)
            woah = connection.execute(
                "SELECT source_category, verification_status, access_restrictions, "
                "ml_training_status, data_use_eligibility_class, legal_review_required "
                "FROM sources WHERE url LIKE '%woah.org/en/disease/avian-influenza%'"
            ).fetchone()
            self.assertEqual(woah[0], "Intergovernmental animal-health standards and reporting")
            self.assertIn("prior written permission", woah[2])
            self.assertEqual(woah[3], "permission_required")
            self.assertEqual(woah[4], "D")
            self.assertEqual(woah[5], 1)

    def test_repeatable_migration_adds_source_metadata_and_preserves_review_rules(self) -> None:
        legacy = ROOT / "db" / "vetsense_starter.db"
        target = Path(self.temp_dir.name) / "legacy-copy.db"
        with sqlite3.connect(legacy) as source, sqlite3.connect(target) as destination:
            source.backup(destination)
        first_backup = migrate_database(target)
        with sqlite3.connect(target) as connection:
            source_fields = {row[1] for row in connection.execute("PRAGMA table_info(sources)")}
            review_fields = {row[1] for row in connection.execute("PRAGMA table_info(reviews)")}
            triggers = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
        self.assertTrue(first_backup and first_backup.is_file())
        self.assertTrue({"source_category", "species_covered", "diseases_covered", "information_type", "verification_status", "last_reviewed_at", "ml_training_status", "data_use_eligibility_class", "trained_weights_distribution_status"}.issubset(source_fields))
        self.assertIn("content_version", review_fields)
        self.assertIn("trg_content_requires_review_on_approval", triggers)
        self.assertIn("trg_content_edit_requires_new_review", triggers)
        self.assertEqual(foreign_key_errors, [])
        second_backup = migrate_database(target)
        self.assertTrue(second_backup and second_backup.is_file())


if __name__ == "__main__":
    unittest.main()
