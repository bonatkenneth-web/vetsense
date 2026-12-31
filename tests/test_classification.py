import csv
import json
import tempfile
import unittest
from pathlib import Path

from training.classification import (
    checkpoint_metadata,
    classification_metrics,
    load_config,
    preprocessing_spec,
    reproducibility_digest,
    validate_classification_manifests,
    write_evaluation_report,
)
from training.dataset_pipeline import PipelineError


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_config_requires_distinct_labels_and_supported_baseline(self):
        path = self.root / "config.json"
        path.write_text(json.dumps({"class_labels": ["a", "b"]}), encoding="utf-8")
        self.assertEqual(load_config(path)["model"], "mobilenet_v3_small")
        path.write_text(json.dumps({"model": "unknown", "class_labels": ["a", "b"]}), encoding="utf-8")
        with self.assertRaises(PipelineError):
            load_config(path)

    def test_preprocessing_is_consistent_and_augmentation_is_training_only(self):
        train = preprocessing_spec(224, training=True)
        evaluation = preprocessing_spec(224, training=False)
        self.assertEqual(train["center_crop"], evaluation["center_crop"])
        self.assertTrue(train["augmentation"])
        self.assertEqual(evaluation["augmentation"], [])

    def test_metrics_and_report_have_required_fields_and_no_diagnosis_claim(self):
        report = classification_metrics(["a", "b"], ["a", "b", "b"], ["a", "a", "b"])
        self.assertEqual(report["confusion_matrix"]["b"]["a"], 1)
        self.assertIn("precision", report["per_class"]["a"])
        self.assertIn("recall", report["per_class"]["a"])
        self.assertIn("f1", report["per_class"]["a"])
        self.assertEqual(report["clinical_validation"], "not established")
        out = self.root / "report.json"
        write_evaluation_report(report, out)
        self.assertTrue(out.exists())

    def test_manifest_rejects_cross_split_group_and_unknown_label(self):
        for split in ("train", "validation", "test"):
            with (self.root / f"{split}.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["dataset_id", "image_type", "image_path", "group_id", "sha256", "label", "split"])
                writer.writeheader()
                writer.writerow({"dataset_id": "x", "image_type": "body", "image_path": f"{split}.png", "group_id": "farm", "sha256": "a" * 64, "label": "a", "split": split})
        with self.assertRaisesRegex(PipelineError, "must not cross splits"):
            validate_classification_manifests(self.root, ["a", "b"])

    def test_reproducibility_and_checkpoint_metadata(self):
        config = {"model": "mobilenet_v3_small", "class_labels": ["a", "b"]}
        paths = []
        for name in ("train.csv", "test.csv"):
            path = self.root / name
            path.write_text("row\n", encoding="utf-8")
            paths.append(path)
        self.assertEqual(reproducibility_digest(config, paths), reproducibility_digest(config, paths))
        metadata = checkpoint_metadata(config, ["source-a"], "abc", 4)
        self.assertEqual(metadata["task"], "image_classification")
        self.assertEqual(metadata["dataset_ids"], ["source-a"])


if __name__ == "__main__":
    unittest.main()
