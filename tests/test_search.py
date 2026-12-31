import sqlite3
import tempfile
import unittest
from pathlib import Path

import seed
from review_workflow import ReviewWorkflowError, record_review, submit_for_review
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
                "UPDATE content_items SET status = 'under_review' "
                "WHERE content_code = 'APPROVED-001'"
            )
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

    def test_under_review_and_rejected_items_are_not_searchable(self) -> None:
        with sqlite3.connect(self.database) as connection:
            cursor = connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body, status) "
                "VALUES ('REJECTED-001', 'PLACEHOLDER rejected phrase', 'lesson', 'PLACEHOLDER', 'under_review')"
            )
            connection.execute(
                "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                "VALUES (?, 1, 'PLACEHOLDER reviewer', 'rejected')",
                (cursor.lastrowid,),
            )
        self.assertEqual(search_approved(self.database, "rejected phrase"), [])

    def test_approved_content_can_be_found(self) -> None:
        results = search_approved(self.database, "educational material")
        self.assertEqual([item["content_code"] for item in results], ["APPROVED-001"])

    def test_empty_and_whitespace_search_lists_only_active_approved_content(self) -> None:
        self.assertEqual(
            {item["content_code"] for item in search_approved(self.database, "   ")},
            {"APPROVED-001"},
        )

    def test_sql_injection_text_is_literal_and_does_not_change_query(self) -> None:
        self.assertEqual(search_approved(self.database, "' OR 1=1 --"), [])
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM content_items").fetchone()[0], 2)

    def test_like_wildcards_are_searched_literally(self) -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body, status) "
                "VALUES ('PERCENT-001', 'PLACEHOLDER 100%_visible', 'lesson', 'PLACEHOLDER', 'draft')"
            )
            content_id = connection.execute(
                "SELECT content_id FROM content_items WHERE content_code='PERCENT-001'"
            ).fetchone()[0]
            connection.execute("UPDATE content_items SET status='under_review' WHERE content_id=?", (content_id,))
            connection.execute(
                "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                "VALUES (?, 1, 'PLACEHOLDER reviewer', 'approved')", (content_id,)
            )
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (content_id,))
        self.assertEqual([row["content_code"] for row in search_approved(self.database, "%_")], ["PERCENT-001"])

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
                "UPDATE content_items SET status = 'under_review' WHERE content_id = ? AND status = 'draft'",
                (self.content_id,),
            )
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

    def test_published_content_without_current_review_is_rejected(self) -> None:
        with self.assertRaisesRegex(sqlite3.IntegrityError, "requires an approved review"):
            with sqlite3.connect(self.database) as connection:
                connection.execute(
                    "UPDATE content_items SET status = 'published' WHERE content_id = ?",
                    (self.content_id,),
                )

    def test_invalid_review_version_is_rejected_by_database(self) -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='under_review' WHERE content_id=?", (self.content_id,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "current content version"):
                connection.execute(
                    "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                    "VALUES (?, 2, 'PLACEHOLDER reviewer', 'approved')", (self.content_id,)
                )

    def test_active_review_cannot_be_changed_or_deleted(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "review records are immutable"):
                connection.execute("DELETE FROM reviews WHERE content_id=?", (self.content_id,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "review records are immutable"):
                connection.execute("UPDATE reviews SET reviewer_name='changed' WHERE content_id=?", (self.content_id,))

    def test_later_non_approval_review_overrides_older_approval(self) -> None:
        self.add_review(1, "approved")
        self.add_review(1, "changes_required")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "requires an approved review"):
            with sqlite3.connect(self.database) as connection:
                connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))

    def test_active_version_cannot_be_changed_without_review_reset(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "version cannot change"):
                connection.execute("UPDATE content_items SET version=2 WHERE content_id=?", (self.content_id,))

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

    def test_content_version_cannot_be_rewound_to_reuse_old_review(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            connection.execute("UPDATE content_items SET body='PLACEHOLDER revision' WHERE content_id=?", (self.content_id,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "version must increase"):
                connection.execute("UPDATE content_items SET version=1 WHERE content_id=?", (self.content_id,))
        self.assertEqual(self.status_and_version(), ("under_review", 2))

    def test_combined_edit_and_approve_update_cannot_bypass_version_reset(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            connection.execute(
                "UPDATE content_items SET body='PLACEHOLDER simultaneous edit', status='approved' "
                "WHERE content_id=?", (self.content_id,)
            )
        self.assertEqual(self.status_and_version(), ("under_review", 2))

    def test_unpublishing_before_edit_does_not_preserve_old_approval(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            connection.execute("UPDATE content_items SET status='under_review' WHERE content_id=?", (self.content_id,))
            connection.execute("UPDATE content_items SET body='PLACEHOLDER edit after unpublish' WHERE content_id=?", (self.content_id,))
        self.assertEqual(self.status_and_version(), ("under_review", 2))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "requires an approved review"):
            with sqlite3.connect(self.database) as connection:
                connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))

    def test_lesson_quiz_and_source_link_edits_invalidate_approval(self) -> None:
        self.add_review(1)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO lessons (content_id, learning_objectives) VALUES (?, 'PLACEHOLDER objective')",
                (self.content_id,),
            )
            lesson_id = connection.execute("SELECT lesson_id FROM lessons WHERE content_id=?", (self.content_id,)).fetchone()[0]
        self.assertEqual(self.status_and_version(), ("under_review", 2))

        self.add_review(2)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            connection.execute("UPDATE lessons SET learning_objectives='PLACEHOLDER revised objective' WHERE lesson_id=?", (lesson_id,))
        self.assertEqual(self.status_and_version(), ("under_review", 3))

        self.add_review(3)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            connection.execute(
                "INSERT INTO quizzes (content_id, question) VALUES (?, 'PLACEHOLDER question')",
                (self.content_id,),
            )
            quiz_id = connection.execute("SELECT quiz_id FROM quizzes WHERE content_id=?", (self.content_id,)).fetchone()[0]
        self.assertEqual(self.status_and_version(), ("under_review", 4))

        self.add_review(4)
        with sqlite3.connect(self.database) as connection:
            source_id = connection.execute(
                "INSERT INTO sources (title) VALUES ('PLACEHOLDER workflow source')"
            ).lastrowid
            connection.execute("UPDATE content_items SET status='approved' WHERE content_id=?", (self.content_id,))
            connection.execute(
                "INSERT INTO content_sources (content_id, source_id, note) VALUES (?, ?, 'PLACEHOLDER link')",
                (self.content_id, source_id),
            )
        self.assertEqual(self.status_and_version(), ("under_review", 5))


class ReviewServiceWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "service.db"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))
            self.content_id = connection.execute(
                "INSERT INTO content_items (content_code, title, content_type, body) "
                "VALUES ('SERVICE-001','PLACEHOLDER service title','lesson','PLACEHOLDER draft body')"
            ).lastrowid

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def add_review(self, version: int, decision: str = "approved") -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET status='under_review' WHERE content_id=?", (self.content_id,))
            connection.execute(
                "INSERT INTO reviews (content_id, content_version, reviewer_name, decision) "
                "VALUES (?, ?, 'PLACEHOLDER reviewer', ?)",
                (self.content_id, version, decision),
            )

    def status_and_version(self) -> tuple[str, int]:
        with sqlite3.connect(self.database) as connection:
            return connection.execute(
                "SELECT status, version FROM content_items WHERE content_id=?", (self.content_id,)
            ).fetchone()

    def test_complete_review_edit_and_stale_review_workflow(self) -> None:
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET body='PLACEHOLDER edited draft' WHERE content_id=?", (self.content_id,))
        version = submit_for_review(self.database, int(self.content_id))
        self.assertEqual(version, 1)
        record_review(
            self.database, int(self.content_id), version, "PLACEHOLDER reviewer",
            "approved", credentials="PLACEHOLDER credentials", comments="PLACEHOLDER approved current version",
        )
        self.assertEqual([row["content_code"] for row in search_approved(self.database, "edited draft")], ["SERVICE-001"])
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE content_items SET body='PLACEHOLDER changed after approval' WHERE content_id=?", (self.content_id,))
            row = connection.execute("SELECT status, version FROM content_items WHERE content_id=?", (self.content_id,)).fetchone()
            review = connection.execute(
                "SELECT reviewer_name, credentials, review_date, content_version, decision, comments "
                "FROM reviews WHERE content_id=?", (self.content_id,)
            ).fetchone()
        self.assertEqual(row, ("under_review", 2))
        self.assertEqual(review[0:2], ("PLACEHOLDER reviewer", "PLACEHOLDER credentials"))
        self.assertTrue(review[2])
        self.assertEqual(review[3:], (1, "approved", "PLACEHOLDER approved current version"))
        self.assertEqual(search_approved(self.database, "changed approval"), [])
        with self.assertRaisesRegex(ReviewWorkflowError, "version does not match"):
            record_review(self.database, int(self.content_id), 1, "PLACEHOLDER reviewer", "approved")

    def test_service_rejects_empty_reviewer_identity(self) -> None:
        submit_for_review(self.database, int(self.content_id))
        with self.assertRaisesRegex(ReviewWorkflowError, "identity is required"):
            record_review(self.database, int(self.content_id), 1, "  ", "approved")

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
