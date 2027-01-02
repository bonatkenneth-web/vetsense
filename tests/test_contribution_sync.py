import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from auth_review import AuthorizationError, bootstrap_administrator, create_account, login
from contribution_sync import (ContributionConflict, ContributionError, accept_case, accept_photo,
                               withdraw_case_processing_consent, withdraw_photo_consent)


ROOT = Path(__file__).resolve().parents[1]


def jpeg_bytes():
    frame = b"\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    scan = b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00"
    return b"\xff\xd8" + frame + scan + b"\x00\xff\xd9"


class ContributionSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.database = base / "sync.db"
        self.uploads = base / "private-uploads"
        with sqlite3.connect(self.database) as connection:
            connection.executescript((ROOT / "db/schema.sql").read_text())
        bootstrap_administrator(self.database, "admin.one", "valid-test-admin-password-25")
        self.admin_token, _ = login(self.database, "admin.one", "valid-test-admin-password-25", now=100)
        self.farmer_id = create_account(self.database, self.admin_token, "farmer.one", "valid-test-farmer-password-25", "farmer", now=101)
        self.other_farmer_id = create_account(self.database, self.admin_token, "farmer.two", "valid-test-farmer-password-25", "farmer", now=101)
        self.vet_id = create_account(self.database, self.admin_token, "vet.one", "valid-test-vet-password-25", "veterinarian", now=101)
        self.farmer_token, _ = login(self.database, "farmer.one", "valid-test-farmer-password-25", now=102)
        self.other_token, _ = login(self.database, "farmer.two", "valid-test-farmer-password-25", now=102)
        self.vet_token, _ = login(self.database, "vet.one", "valid-test-vet-password-25", now=102)

    def tearDown(self):
        self.temp.cleanup()

    def _case(self, token=None):
        return accept_case(self.database, token or self.farmer_token, client_case_id="case-device-1",
                           metadata={"species": "chicken", "symptoms": "PLACEHOLDER"},
                           case_processing_consent=True, policy_version="consent-v1", now=103)

    def test_case_requires_processing_consent_and_ack_is_idempotent(self):
        with self.assertRaises(ContributionError):
            accept_case(self.database, self.farmer_token, client_case_id="case-denied", metadata={},
                        case_processing_consent=False, policy_version="consent-v1", now=103)
        first = self._case()
        again = self._case()
        self.assertFalse(first["duplicate"])
        self.assertTrue(again["duplicate"])
        self.assertEqual(first["case_id"], again["case_id"])
        with self.assertRaises(ContributionConflict):
            accept_case(self.database, self.farmer_token, client_case_id="case-device-1", metadata={"changed": True},
                        case_processing_consent=True, policy_version="consent-v1", now=104)

    def test_photo_upload_requires_ownership_checksum_and_independent_share_consent(self):
        case = self._case()
        data = jpeg_bytes()
        digest = hashlib.sha256(data).hexdigest()
        args = dict(case_id=case["case_id"], client_photo_id="photo-one", photo_data=data,
                    expected_sha256=digest, metadata={"species": "chicken", "provenance": "camera"},
                    photo_upload_consent=True, policy_version="consent-v2", now=104)
        with self.assertRaises(ContributionError):
            accept_photo(self.database, self.farmer_token, self.uploads, **{**args, "photo_upload_consent": False})
        with self.assertRaises(ContributionError):
            accept_photo(self.database, self.farmer_token, self.uploads, **{**args, "expected_sha256": "0" * 64})
        with self.assertRaises(AuthorizationError):
            accept_photo(self.database, self.other_token, self.uploads, **args)
        with self.assertRaises(AuthorizationError):
            accept_photo(self.database, self.vet_token, self.uploads, **args)
        result = accept_photo(self.database, self.farmer_token, self.uploads, **args)
        duplicate = accept_photo(self.database, self.farmer_token, self.uploads, **args)
        self.assertEqual(result["status"], "acknowledged")
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(result["photo_id"], duplicate["photo_id"])
        self.assertEqual(len(list(self.uploads.iterdir())), 1)
        with sqlite3.connect(self.database) as connection:
            consents = connection.execute("SELECT purpose,granted FROM contribution_photo_consent_events WHERE photo_id=? ORDER BY purpose", (result["photo_id"],)).fetchall()
        self.assertEqual(consents, [("future_ai_training", 0), ("photo_upload", 1)])

    def test_training_withdrawal_is_appended_and_does_not_delete_photo(self):
        case = self._case()
        data = jpeg_bytes()
        photo = accept_photo(
            self.database, self.farmer_token, self.uploads, case_id=case["case_id"], client_photo_id="photo-one",
            photo_data=data, expected_sha256=hashlib.sha256(data).hexdigest(), metadata={},
            photo_upload_consent=True, future_ai_training_consent=True, policy_version="consent-v2", now=104,
        )
        with self.assertRaises(AuthorizationError):
            withdraw_photo_consent(self.database, self.other_token, photo["photo_id"], purpose="future_ai_training", policy_version="consent-v3", now=105)
        withdraw_photo_consent(self.database, self.farmer_token, photo["photo_id"], purpose="future_ai_training", policy_version="consent-v3", now=105)
        with sqlite3.connect(self.database) as connection:
            events = connection.execute("SELECT granted,policy_version FROM contribution_photo_consent_events WHERE photo_id=? AND purpose='future_ai_training' ORDER BY recorded_at_epoch", (photo["photo_id"],)).fetchall()
            saved = connection.execute("SELECT private_relative_path FROM contribution_photos WHERE photo_id=?", (photo["photo_id"],)).fetchone()
        self.assertEqual(events, [(1, "consent-v2"), (0, "consent-v3")])
        self.assertTrue((self.uploads / saved[0]).is_file())

    def test_case_processing_withdrawal_blocks_later_photo_sync_and_is_history(self):
        case = self._case()
        withdraw_case_processing_consent(self.database, self.farmer_token, case["case_id"], policy_version="consent-v2", now=104)
        data = jpeg_bytes()
        with self.assertRaises(ContributionError):
            accept_photo(self.database, self.farmer_token, self.uploads, case_id=case["case_id"],
                         client_photo_id="photo-after-withdrawal", photo_data=data,
                         expected_sha256=hashlib.sha256(data).hexdigest(), metadata={},
                         photo_upload_consent=True, policy_version="consent-v3", now=105)
        with sqlite3.connect(self.database) as connection:
            grants = connection.execute("SELECT granted,policy_version FROM contribution_case_consent_events WHERE case_id=? ORDER BY recorded_at_epoch", (case["case_id"],)).fetchall()
        self.assertEqual(grants, [(1, "consent-v1"), (0, "consent-v2")])


if __name__ == "__main__":
    unittest.main()
