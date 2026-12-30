import sqlite3
import tempfile
import unittest
from pathlib import Path

import seed
from search import search_approved


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"


class ApprovedSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "test.db"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))
            connection.executemany(
                "INSERT INTO content_items (content_code, title, content_type, body, status) "
                "VALUES (?, ?, 'lesson', ?, ?)",
                [
                    (
                        "DRAFT-SECRET-001",
                        "Unreviewed draft phrase",
                        "uniquehiddenphrase in an unapproved draft",
                        "draft",
                    ),
                    (
                        "APPROVED-001",
                        "Reviewed learning item",
                        "Approved educational material",
                        "draft",
                    ),
                ],
            )
            content_id = connection.execute(
                "SELECT content_id FROM content_items WHERE content_code = 'APPROVED-001'"
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                "VALUES (?, 1, 'PLACEHOLDER reviewer', 'approved')",
                (content_id,),
            )
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (content_id,),
            )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_listing_never_returns_draft_content(self) -> None:
        results = search_approved(self.database)
        codes = {item["content_code"] for item in results}
        self.assertEqual(codes, {"APPROVED-001"})
        self.assertFalse(any("unreviewed draft phrase" in item["title"].lower() for item in results))

    def test_search_for_draft_only_phrase_returns_no_results(self) -> None:
        self.assertEqual(search_approved(self.database, "uniquehiddenphrase"), [])

    def test_approved_content_can_be_found(self) -> None:
        results = search_approved(self.database, "educational material")
        self.assertEqual([item["content_code"] for item in results], ["APPROVED-001"])

    def test_seed_adds_three_draft_lessons_and_is_repeatable(self) -> None:
        seed.seed_database(self.database)
        seed.seed_database(self.database)
        with sqlite3.connect(self.database) as connection:
            rows = connection.execute(
                "SELECT c.status, count(*) FROM lessons l "
                "JOIN content_items c USING (content_id) "
                "WHERE c.content_code LIKE 'PLACEHOLDER-%' GROUP BY c.status"
            ).fetchall()
            source_count = connection.execute(
                "SELECT count(*) FROM sources WHERE title LIKE 'PLACEHOLDER source:%'"
            ).fetchone()[0]
        self.assertEqual(rows, [("draft", 3)])
        self.assertEqual(source_count, 2)


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "workflow.db"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body) "
                "VALUES ('PLACEHOLDER-WORKFLOW', 'PLACEHOLDER title', 'lesson', 'PLACEHOLDER body')"
            )
            self.content_id = connection.execute(
                "SELECT content_id FROM content_items WHERE content_code = 'PLACEHOLDER-WORKFLOW'"
            ).fetchone()[0]

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def add_review(self, version: int, decision: str = "approved") -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                "VALUES (?, ?, 'PLACEHOLDER reviewer', ?)",
                (self.content_id, version, decision),
            )

    def status_and_version(self) -> tuple[str, int]:
        with sqlite3.connect(self.database) as connection:
            return connection.execute(
                "SELECT status, version FROM content_items WHERE content_id = ?",
                (self.content_id,),
            ).fetchone()

    def test_approval_without_review_is_rejected(self) -> None:
        with self.assertRaisesRegex(sqlite3.IntegrityError, "requires an approved review"):
            with sqlite3.connect(self.database) as connection:
                connection.execute(
                    "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                    (self.content_id,),
                )

    def test_valid_current_version_review_allows_approval(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (self.content_id,),
            )
        self.assertEqual(self.status_and_version(), ("approved", 1))

    def test_outdated_review_cannot_approve_edited_content(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (self.content_id,),
            )
            connection.execute(
                "UPDATE content_items SET body = 'PLACEHOLDER revised body' WHERE content_id = ?",
                (self.content_id,),
            )
        self.assertEqual(self.status_and_version(), ("under_review", 2))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "requires an approved review"):
            with sqlite3.connect(self.database) as connection:
                connection.execute(
                    "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                    (self.content_id,),
                )

    def test_editing_approved_content_returns_it_to_under_review(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (self.content_id,),
            )
            connection.execute(
                "UPDATE content_items SET title = 'PLACEHOLDER revised title' WHERE content_id = ?",
                (self.content_id,),
            )
        self.assertEqual(self.status_and_version(), ("under_review", 2))

    def test_editing_published_content_returns_it_to_under_review(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE content_items SET status = 'approved' WHERE content_id = ?",
                (self.content_id,),
            )
            connection.execute(
                "UPDATE content_items SET status = 'published' WHERE content_id = ?",
                (self.content_id,),
            )
            connection.execute(
                "UPDATE content_items SET body = 'PLACEHOLDER published revision' WHERE content_id = ?",
                (self.content_id,),
            )
        self.assertEqual(self.status_and_version(), ("under_review", 2))

    def test_foreign_key_constraints_are_enabled_and_enforced(self) -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                    "VALUES (999999, 1, 'PLACEHOLDER reviewer', 'approved')"
                )


if __name__ == "__main__":
    unittest.main()
