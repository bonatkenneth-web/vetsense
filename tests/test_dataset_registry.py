import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from auth_review import AuthorizationError, bootstrap_administrator, create_account, login
from dataset_registry import (
    RegistryError,
    asset_eligibility,
    import_source_csv,
    record_asset_consent,
    record_asset_review,
    register_asset,
    review_source_rights,
)


ROOT = Path(__file__).resolve().parents[1]
RIGHTS = ("access", "training", "validation", "commercial", "original_redistribution", "trained_weights_distribution")


class DatasetRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.database = base / "registry.db"
        self.root = base / "private"
        self.root.mkdir()
        with sqlite3.connect(self.database) as connection:
            connection.executescript((ROOT / "db/schema.sql").read_text(encoding="utf-8"))
        bootstrap_administrator(self.database, "admin.one", "valid-test-admin-password-25")
        self.admin_token, _ = login(self.database, "admin.one", "valid-test-admin-password-25", now=100)
        self.farmer_id = create_account(self.database, self.admin_token, "farmer.one", "valid-test-farmer-password-25", "farmer", now=101)
        self.vet_id = create_account(self.database, self.admin_token, "vet.one", "valid-test-vet-password-25", "veterinarian", now=101)
        self.reviewer_id = create_account(self.database, self.admin_token, "data.review", "valid-test-reviewer-password-25", "dataset_reviewer", now=101)
        self.farmer_token, _ = login(self.database, "farmer.one", "valid-test-farmer-password-25", now=102)
        self.vet_token, _ = login(self.database, "vet.one", "valid-test-vet-password-25", now=102)
        self.reviewer_token, _ = login(self.database, "data.review", "valid-test-reviewer-password-25", now=102)
        self.csv_path = ROOT / "training/dataset_sources.csv"
        self.asset_file = self.root / "bird.jpg"
        self.asset_file.write_bytes(b"synthetic-placeholder-image-content")
        self.digest = hashlib.sha256(self.asset_file.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def _farmer_asset(self, *, path="bird.jpg", group="case-1"):
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO image_dataset_sources (dataset_id,dataset_name,rights_review_status) VALUES ('farmer-cases','Farmer contributions','unreviewed')"
            )
        return register_asset(
            self.database, self.farmer_token, "farmer-cases", origin_kind="farmer_contribution",
            private_relative_path=path, sha256=self.digest, species="chicken", image_modality="ordinary photo",
            group_id=group, provenance="synthetic test case", now=103,
        )

    def test_import_is_repeatable_and_does_not_clear_any_source(self):
        count = import_source_csv(self.database, self.csv_path)
        self.assertEqual(count, 6)
        self.assertEqual(import_source_csv(self.database, self.csv_path), 6)
        with sqlite3.connect(self.database) as connection:
            sources = connection.execute("SELECT rights_review_status,legal_review_required FROM image_dataset_sources").fetchall()
        self.assertEqual(len(sources), 6)
        self.assertTrue(all(status == "unreviewed" and legal for status, legal in sources))

    def test_import_does_not_overwrite_existing_rights_review(self):
        import_source_csv(self.database, self.csv_path)
        dataset_id = "kaggle_allandclive_chicken_disease_1"
        review_source_rights(
            self.database, self.reviewer_token, dataset_id, decision="blocked", rights_evidence_reference="owner page",
            conditions_and_notes="Still blocked", permissions={k: "permitted" for k in RIGHTS},
            legal_review_required=True, conditions_satisfied=False, eligibility_class="E", now=110,
        )
        import_source_csv(self.database, self.csv_path)
        with sqlite3.connect(self.database) as connection:
            row = connection.execute("SELECT rights_review_status,legal_review_required FROM image_dataset_sources WHERE dataset_id=?", (dataset_id,)).fetchone()
        self.assertEqual(row, ("blocked", 1))

    def test_source_clearance_requires_reviewer_evidence_and_all_rights(self):
        import_source_csv(self.database, self.csv_path)
        dataset_id = "kaggle_allandclive_chicken_disease_1"
        with self.assertRaises(AuthorizationError):
            review_source_rights(
                self.database, self.farmer_token, dataset_id, decision="cleared", rights_evidence_reference="evidence",
                conditions_and_notes="notes", permissions={k: "permitted" for k in RIGHTS},
                legal_review_required=False, conditions_satisfied=True, eligibility_class="A", now=110,
            )
        with self.assertRaises(RegistryError):
            review_source_rights(
                self.database, self.reviewer_token, dataset_id, decision="cleared", rights_evidence_reference="evidence",
                conditions_and_notes="notes", permissions={**{k: "permitted" for k in RIGHTS}, "training": "unclear"},
                legal_review_required=False, conditions_satisfied=True, eligibility_class="A", now=110,
            )
        with self.assertRaises(RegistryError):
            review_source_rights(
                self.database, self.reviewer_token, dataset_id, decision="cleared", rights_evidence_reference="evidence",
                conditions_and_notes="notes", permissions={k: "permitted" for k in RIGHTS},
                legal_review_required=True, conditions_satisfied=True, eligibility_class="A", now=110,
            )

    def test_farmer_owns_asset_and_consent_is_independent_and_withdrawable(self):
        asset = self._farmer_asset()
        with self.assertRaises(AuthorizationError):
            record_asset_consent(self.database, self.admin_token, asset, purpose="future_ai_training", granted=True, policy_version="v1", now=104)
        record_asset_consent(self.database, self.farmer_token, asset, purpose="case_processing", granted=True, policy_version="v1", now=104)
        record_asset_consent(self.database, self.farmer_token, asset, purpose="future_ai_training", granted=False, policy_version="v1", now=105)
        report = asset_eligibility(self.database, asset, self.root)
        self.assertIn("future_ai_training_consent_not_currently_granted", report["failures"])
        record_asset_consent(self.database, self.farmer_token, asset, purpose="future_ai_training", granted=True, policy_version="v2", now=106)
        self.assertNotIn("future_ai_training_consent_not_currently_granted", asset_eligibility(self.database, asset, self.root)["failures"])
        record_asset_consent(self.database, self.farmer_token, asset, purpose="future_ai_training", granted=False, policy_version="v3", now=107)
        self.assertIn("future_ai_training_consent_not_currently_granted", asset_eligibility(self.database, asset, self.root)["failures"])
        with sqlite3.connect(self.database) as connection:
            events = connection.execute("SELECT purpose,granted,policy_version FROM dataset_asset_consent_events ORDER BY recorded_at_epoch").fetchall()
        self.assertEqual(events, [("case_processing", 1, "v1"), ("future_ai_training", 0, "v1"), ("future_ai_training", 1, "v2"), ("future_ai_training", 0, "v3")])

    def test_eligibility_fails_closed_for_group_label_review_checksum_and_path(self):
        asset = self._farmer_asset(group=None)
        self.assertFalse(asset_eligibility(self.database, asset, self.root)["eligible"])
        with self.assertRaises(RegistryError):
            register_asset(self.database, self.farmer_token, "farmer-cases", origin_kind="farmer_contribution",
                           private_relative_path="../outside", sha256=self.digest, species="chicken",
                           image_modality="ordinary photo", group_id="case-2", provenance="test", now=104)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE dataset_assets SET sha256=? WHERE asset_id=?", ("0" * 64, asset))
        self.assertIn("checksum_mismatch", asset_eligibility(self.database, asset, self.root)["failures"])

    def test_only_veterinarian_can_verify_and_only_verified_assets_can_pass_checks(self):
        asset = self._farmer_asset()
        with self.assertRaises(AuthorizationError):
            record_asset_review(self.database, self.reviewer_token, asset, decision="verified", label_type="healthy_animal",
                                label_code="healthy", visible_findings="PLACEHOLDER", uncertainty="limited photo",
                                quality_status="acceptable", review_reference="record-1", now=110)
        review_source_rights(
            self.database, self.reviewer_token, "farmer-cases", decision="cleared", rights_evidence_reference="consent and policy record",
            conditions_and_notes="Synthetic test source only", permissions={k: "permitted" for k in RIGHTS},
            legal_review_required=False, conditions_satisfied=True, eligibility_class="A", now=111,
        )
        record_asset_consent(self.database, self.farmer_token, asset, purpose="future_ai_training", granted=True, policy_version="test-v1", now=112)
        record_asset_review(self.database, self.vet_token, asset, decision="verified", label_type="healthy_animal",
                            label_code="healthy", visible_findings="PLACEHOLDER synthetic visible example",
                            uncertainty="Synthetic test only; not a real clinical finding.", quality_status="acceptable",
                            review_reference="synthetic-test-review-1", now=113)
        result = asset_eligibility(self.database, asset, self.root)
        self.assertTrue(result["eligible"], result["failures"])
        self.assertFalse(result["training_started"])
        with sqlite3.connect(self.database) as connection:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                connection.execute("DELETE FROM dataset_asset_reviews")


if __name__ == "__main__":
    unittest.main()
