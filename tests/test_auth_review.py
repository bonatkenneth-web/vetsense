import sqlite3
import tempfile
import unittest
from pathlib import Path

from auth_review import (
    AuthenticationError,
    AuthorizationError,
    ReviewError,
    assign_case_for_review,
    assign_contribution_case_for_review,
    administrator_review_case_page,
    authenticate,
    bootstrap_administrator,
    case_review_history,
    contribution_case_photos,
    contribution_case_review_history,
    create_account,
    list_assigned_cases,
    login,
    logout,
    record_case_review,
    read_assigned_case_photo,
    read_assigned_contribution_photo,
    record_contribution_case_review,
    revoke_contribution_case_assignment,
    revoke_case_assignment,
    set_account_active,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
ADMIN_PASSWORD = "valid-test-admin-password-25"
VET_PASSWORD = "valid-test-vet-password-25"
FARMER_PASSWORD = "valid-test-farmer-password-25"


class AuthenticatedVeterinaryReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "review.db"
        self.uploads = Path(self.temp_dir.name) / "uploads"
        self.uploads.mkdir()
        (self.uploads / "case.jpg").write_bytes(b"\xff\xd8\xffsynthetic-photo")
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO image_observations (animal_group, bird_type, visible_symptoms, image_storage_key, consent_to_process, consent_to_retain) "
                "VALUES ('poultry', 'PLACEHOLDER broiler', 'PLACEHOLDER farmer-reported visible change', 'case.jpg', 1, 1)"
            )
            self.observation_id = int(connection.execute("SELECT last_insert_rowid()").fetchone()[0])
        self.admin_id = bootstrap_administrator(self.database, "local.admin", ADMIN_PASSWORD)
        self.admin_token, admin = login(self.database, "local.admin", ADMIN_PASSWORD, now=1000)
        self.assertEqual(admin.role, "administrator")
        self.vet_id = create_account(
            self.database, self.admin_token, "vet.reviewer", VET_PASSWORD, "veterinarian", now=1001
        )
        self.farmer_id = create_account(
            self.database, self.admin_token, "farmer.one", FARMER_PASSWORD, "farmer", now=1001
        )
        self.vet_token, vet = login(self.database, "vet.reviewer", VET_PASSWORD, now=1002)
        self.farmer_token, farmer = login(self.database, "farmer.one", FARMER_PASSWORD, now=1002)
        self.assertEqual(vet.user_id, self.vet_id)
        self.assertEqual(farmer.role, "farmer")
        self.assignment_id = assign_case_for_review(
            self.database, self.admin_token, self.observation_id, self.vet_id, now=1003
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_sessions_store_only_token_hash_and_reject_expired_or_revoked_tokens(self) -> None:
        with sqlite3.connect(self.database) as connection:
            saved = connection.execute("SELECT token_sha256 FROM auth_sessions WHERE user_id=?", (self.vet_id,)).fetchone()[0]
            self.assertNotEqual(saved, self.vet_token)
            self.assertEqual(len(saved), 64)
        self.assertEqual(authenticate(self.database, self.vet_token, now=1003).role, "veterinarian")
        with self.assertRaises(AuthenticationError):
            authenticate(self.database, self.vet_token, now=1002 + 8 * 60 * 60)
        logout(self.database, self.vet_token, now=1004)
        with self.assertRaises(AuthenticationError):
            authenticate(self.database, self.vet_token, now=1005)

    def test_disabling_account_revokes_all_existing_sessions(self) -> None:
        set_account_active(self.database, self.admin_token, self.vet_id, False, now=1004)
        with self.assertRaises(AuthenticationError):
            authenticate(self.database, self.vet_token, now=1005)
        with self.assertRaises(AuthenticationError):
            login(self.database, "vet.reviewer", VET_PASSWORD, now=1005)

    def test_only_administrator_can_assign_and_only_assigned_vet_can_read_or_review(self) -> None:
        with self.assertRaises(AuthorizationError):
            assign_case_for_review(self.database, self.farmer_token, self.observation_id, self.vet_id, now=1004)
        with self.assertRaises(AuthorizationError):
            list_assigned_cases(self.database, self.farmer_token, now=1004)
        cases = list_assigned_cases(self.database, self.vet_token, now=1004)
        self.assertEqual([row["observation_id"] for row in cases], [self.observation_id])
        photo_bytes, media_type = read_assigned_case_photo(
            self.database, self.vet_token, self.observation_id, self.uploads, now=1004
        )
        self.assertEqual(photo_bytes, b"\xff\xd8\xffsynthetic-photo")
        self.assertEqual(media_type, "image/jpeg")
        with self.assertRaises(AuthorizationError):
            read_assigned_case_photo(self.database, self.farmer_token, self.observation_id, self.uploads, now=1004)
        review_id = record_case_review(
            self.database, self.vet_token, self.observation_id,
            decision="inconclusive", label_type="unknown_or_inconclusive", label_code=None,
            visible_findings="PLACEHOLDER feather condition visible in photo",
            uncertainty="The image does not support a specific conclusion.", now=1005,
        )
        history = case_review_history(self.database, self.vet_token, self.observation_id, now=1006)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["review_id"], review_id)
        self.assertEqual(history[0]["decision"], "inconclusive")

    def test_review_requires_findings_uncertainty_and_consistent_veterinary_label(self) -> None:
        with self.assertRaises(ReviewError):
            record_case_review(
                self.database, self.vet_token, self.observation_id,
                decision="veterinarian_confirmed", label_type="unknown_or_inconclusive", label_code="x",
                visible_findings="a visible finding", uncertainty="sufficient evidence", now=1004,
            )
        with self.assertRaises(ReviewError):
            record_case_review(
                self.database, self.vet_token, self.observation_id,
                decision="inconclusive", label_type="unknown_or_inconclusive", label_code=None,
                visible_findings="a visible finding", uncertainty="", now=1004,
            )
        with self.assertRaises(AuthorizationError):
            record_case_review(
                self.database, self.farmer_token, self.observation_id,
                decision="inconclusive", label_type="unknown_or_inconclusive", label_code=None,
                visible_findings="PLACEHOLDER", uncertainty="PLACEHOLDER", now=1004,
            )

    def test_corrections_append_history_and_reviews_cannot_be_updated_or_deleted(self) -> None:
        original = record_case_review(
            self.database, self.vet_token, self.observation_id,
            decision="inconclusive", label_type="unknown_or_inconclusive", label_code=None,
            visible_findings="PLACEHOLDER first reading", uncertainty="PLACEHOLDER limited photo", now=1004,
        )
        correction = record_case_review(
            self.database, self.vet_token, self.observation_id,
            decision="corrected", label_type="corrected", label_code="PLACEHOLDER-CODE",
            visible_findings="PLACEHOLDER corrected visible findings", uncertainty="PLACEHOLDER still needs context",
            supersedes_review_id=original, now=1005,
        )
        history = case_review_history(self.database, self.admin_token, self.observation_id, now=1006)
        self.assertEqual([row["review_id"] for row in history], [original, correction])
        self.assertEqual(history[-1]["supersedes_review_id"], original)
        with sqlite3.connect(self.database) as connection:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                connection.execute("UPDATE veterinary_case_reviews SET review_notes='changed' WHERE review_id=?", (original,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                connection.execute("DELETE FROM veterinary_case_reviews WHERE review_id=?", (original,))

    def test_contribution_case_assignment_photo_consent_and_review_history(self) -> None:
        case_id = "c1111111-1111-4111-8111-111111111111"
        photo_id = "p1111111-1111-4111-8111-111111111111"
        (self.uploads / "contribution.jpg").write_bytes(b"\xff\xd8\xffcontribution")
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO contribution_cases VALUES (?,?,?,?,?,?)",
                (case_id, self.farmer_id, "client-case-1", "a" * 64,
                 '{"bird_type":"PLACEHOLDER broiler","symptoms":"PLACEHOLDER farmer report"}', 1003),
            )
            connection.execute(
                "INSERT INTO contribution_case_consent_events VALUES (?,?,?,?,?,?)",
                ("case-consent-1", case_id, "case_processing", 1, "v1", 1003),
            )
            connection.execute(
                "INSERT INTO contribution_photos VALUES (?,?,?,?,?,?,?,?)",
                (photo_id, case_id, self.farmer_id, "client-photo-1", "b" * 64,
                 "contribution.jpg", "{}", 1003),
            )
            connection.execute(
                "INSERT INTO contribution_photo_consent_events VALUES (?,?,?,?,?,?)",
                ("photo-consent-1", photo_id, "photo_upload", 1, "v1", 1003),
            )
        assignment_id = assign_contribution_case_for_review(
            self.database, self.admin_token, case_id, self.vet_id, now=1004
        )
        cases = list_assigned_cases(self.database, self.vet_token, now=1005)
        contribution = next(item for item in cases if item["case_type"] == "contribution")
        self.assertEqual(contribution["case_ref"], case_id)
        self.assertEqual(contribution["bird_type"], "PLACEHOLDER broiler")
        self.assertEqual([item["photo_id"] for item in contribution_case_photos(
            self.database, self.vet_token, case_id, now=1005
        )], [photo_id])
        image, media_type = read_assigned_contribution_photo(
            self.database, self.vet_token, case_id, photo_id, self.uploads, now=1005
        )
        self.assertEqual((image, media_type), (b"\xff\xd8\xffcontribution", "image/jpeg"))
        review_id = record_contribution_case_review(
            self.database, self.vet_token, case_id, decision="inconclusive",
            label_type="unknown_or_inconclusive", label_code=None,
            visible_findings="PLACEHOLDER visible observation",
            uncertainty="Insufficient evidence for a specific conclusion.", now=1006,
        )
        self.assertEqual(contribution_case_review_history(
            self.database, self.vet_token, case_id, now=1007
        )[0]["review_id"], review_id)
        with self.assertRaises(AuthorizationError):
            contribution_case_photos(self.database, self.farmer_token, case_id, now=1007)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO contribution_photo_consent_events VALUES (?,?,?,?,?,?)",
                ("photo-consent-2", photo_id, "photo_upload", 0, "v1", 1008),
            )
        self.assertEqual(contribution_case_photos(self.database, self.vet_token, case_id, now=1009), [])
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO contribution_case_consent_events VALUES (?,?,?,?,?,?)",
                ("case-consent-2", case_id, "case_processing", 0, "v1", 1009),
            )
        with self.assertRaises(AuthorizationError):
            contribution_case_review_history(self.database, self.vet_token, case_id, now=1009)
        with self.assertRaises(AuthorizationError):
            record_contribution_case_review(
                self.database, self.vet_token, case_id, decision="inconclusive",
                label_type="unknown_or_inconclusive", label_code=None,
                visible_findings="PLACEHOLDER finding", uncertainty="Insufficient evidence.", now=1009,
            )
        revoke_contribution_case_assignment(self.database, self.admin_token, assignment_id, now=1010)
        with self.assertRaises(AuthorizationError):
            contribution_case_review_history(self.database, self.vet_token, case_id, now=1011)

    def test_administrator_case_search_filters_and_paginates(self) -> None:
        contribution_ids = [
            "c2222222-2222-4222-8222-222222222221",
            "c2222222-2222-4222-8222-222222222222",
        ]
        with sqlite3.connect(self.database) as connection:
            for index, case_id in enumerate(contribution_ids):
                connection.execute(
                    "INSERT INTO contribution_cases VALUES (?,?,?,?,?,?)",
                    (case_id, self.farmer_id, f"search-case-{index}", str(index) * 64,
                     '{"bird_type":"PLACEHOLDER layer","symptoms":"PLACEHOLDER green droppings"}', 1100 + index),
                )
        first_page = administrator_review_case_page(
            self.database, self.admin_token, query="green", page=1, page_size=1, now=1200
        )
        second_page = administrator_review_case_page(
            self.database, self.admin_token, query="green", page=2, page_size=1, now=1200
        )
        self.assertEqual((first_page["total"], first_page["pages"], len(first_page["cases"])), (2, 2, 1))
        self.assertNotEqual(first_page["cases"][0]["case_ref"], second_page["cases"][0]["case_ref"])
        unassigned = administrator_review_case_page(
            self.database, self.admin_token, query="green", assignment="unassigned", page_size=10, now=1200
        )
        self.assertEqual(unassigned["total"], 2)
        self.assertEqual(administrator_review_case_page(
            self.database, self.admin_token, query="green%", page_size=10, now=1200
        )["total"], 0)
        with self.assertRaises(AuthorizationError):
            administrator_review_case_page(self.database, self.vet_token, now=1200)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                connection.execute("DELETE FROM security_audit_events")

    def test_revoked_assignment_stops_access_and_wrong_case_correction_is_rejected(self) -> None:
        original = record_case_review(
            self.database, self.vet_token, self.observation_id,
            decision="inconclusive", label_type="unknown_or_inconclusive", label_code=None,
            visible_findings="PLACEHOLDER", uncertainty="PLACEHOLDER", now=1004,
        )
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO image_observations (animal_group, consent_to_process, consent_to_retain) VALUES ('poultry',1,1)"
            )
            other_case_id = int(connection.execute("SELECT last_insert_rowid()").fetchone()[0])
        with self.assertRaises(ReviewError):
            record_case_review(
                self.database, self.vet_token, self.observation_id,
                decision="corrected", label_type="corrected", label_code=None,
                visible_findings="PLACEHOLDER", uncertainty="PLACEHOLDER",
                supersedes_review_id="not-a-review-of-this-case", now=1005,
            )
        revoke_case_assignment(self.database, self.admin_token, self.assignment_id, now=1006)
        self.assertEqual(list_assigned_cases(self.database, self.vet_token, now=1007), [])
        with self.assertRaises(AuthorizationError):
            record_case_review(
                self.database, self.vet_token, self.observation_id,
                decision="corrected", label_type="corrected", label_code=None,
                visible_findings="PLACEHOLDER", uncertainty="PLACEHOLDER",
                supersedes_review_id=original, now=1007,
            )
        self.assertNotEqual(other_case_id, self.observation_id)

    def test_first_administrator_is_one_time_and_failed_login_locks_account(self) -> None:
        with self.assertRaises(AuthorizationError):
            bootstrap_administrator(self.database, "second.admin", "valid-second-admin-password")
        for index in range(8):
            with self.assertRaises(AuthenticationError):
                login(self.database, "farmer.one", "wrong-password-xxxxxxxx", now=2000 + index)
        with self.assertRaises(AuthenticationError):
            login(self.database, "farmer.one", FARMER_PASSWORD, now=2008)
        with sqlite3.connect(self.database) as connection:
            failures, lock_until = connection.execute(
                "SELECT failed_login_count, locked_until_epoch FROM user_accounts WHERE user_id=?", (self.farmer_id,)
            ).fetchone()
        self.assertEqual(failures, 8)
        self.assertEqual(lock_until, 2000 + 7 + 15 * 60)


if __name__ == "__main__":
    unittest.main()
