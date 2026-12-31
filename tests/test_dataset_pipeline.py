import csv
import json
import tempfile
import unittest
import zlib
from pathlib import Path

from training.dataset_pipeline import (
    PipelineError,
    audit_dataset,
    generate_manifests,
    load_registry,
    write_audit,
)


def png_bytes(pixel: int = 0) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        checksum = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return len(payload).to_bytes(4, "big") + kind + payload + checksum.to_bytes(4, "big")

    ihdr = (1).to_bytes(4, "big") + (1).to_bytes(4, "big") + b"\x08\x02\x00\x00\x00"
    idat = zlib.compress(bytes((0, pixel, 0, 0)))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def jpeg_bytes(pixel: int = 0) -> bytes:
    frame = b"\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    scan = b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00"
    return b"\xff\xd8" + frame + scan + bytes((pixel,)) + b"\xff\xd9"


SOURCE = {
    "dataset_id": "test_droppings",
    "dataset_name": "PLACEHOLDER test dataset",
    "url": "https://example.invalid/test",
    "licence": "CC BY 4.0",
    "attribution": "PLACEHOLDER test attribution",
    "species": "chicken",
    "image_type": "droppings",
    "labels": "healthy;non-healthy",
    "supported_modalities": "classification",
    "verification_status": "metadata_reviewed",
    "training_eligibility": "cleared",
    "data_use_eligibility_class": "A",
    "legal_review_required": "0",
    "access_permission_status": "permitted",
    "ml_training_status": "permitted",
    "validation_testing_status": "permitted",
    "commercial_model_use_status": "permitted",
    "notes": "PLACEHOLDER test source only",
}


class DatasetPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _group_map(self, rows: list[tuple[str, str]], path: Path | None = None) -> Path:
        output = path or self.root / "group_map.csv"
        with output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["relative_path", "group_id"])
            writer.writerows(rows)
        return output

    def test_registry_records_mendeley_separately_as_droppings(self) -> None:
        registry = load_registry(Path(__file__).resolve().parents[1] / "training" / "dataset_sources.csv")
        source = registry["mendeley_poultry_droppings_v1"]
        self.assertEqual(source["image_type"], "droppings")
        self.assertIn("CC BY 4.0", source["licence"])
        self.assertIn("not independently checked", source["label_verification_status"])
        self.assertEqual(source["supported_modalities"], "classification")
        self.assertEqual(source["data_use_eligibility_class"], "B")
        self.assertEqual(source["ml_training_status"], "permitted_with_conditions")
        self.assertEqual(source["trained_weights_distribution_status"], "unclear")
        self.assertEqual(source["legal_review_required"], "1")

    def test_public_candidate_sources_are_blocked_until_review(self) -> None:
        registry = load_registry(Path(__file__).resolve().parents[1] / "training" / "dataset_sources.csv")
        self.assertGreaterEqual(len(registry), 6)
        self.assertTrue(all(row["training_eligibility"].startswith("blocked") for row in registry.values()))
        self.assertTrue(all(row["data_use_eligibility_class"] in {"A", "B", "C", "D", "E"} for row in registry.values()))

    def test_audit_report_keeps_each_permission_separate(self) -> None:
        registry = load_registry(Path(__file__).resolve().parents[1] / "training" / "dataset_sources.csv")
        source = registry["mendeley_poultry_droppings_v1"]
        data = self.root / "empty_dataset"
        data.mkdir()
        audit = audit_dataset(data, source, "classification")
        self.assertEqual(audit["data_use_eligibility_class"], "B")
        self.assertEqual(audit["permissions_by_use"]["ml_training_status"], "permitted_with_conditions")
        self.assertEqual(audit["permissions_by_use"]["trained_weights_distribution_status"], "unclear")
        report_dir = self.root / "rights_report"
        write_audit(audit, report_dir)
        report = (report_dir / "audit.md").read_text(encoding="utf-8")
        self.assertIn("Permissions by use", report)
        self.assertIn("trained weights distribution status: `unclear`", report)

    def test_blocked_source_cannot_generate_manifests(self) -> None:
        blocked_source = dict(SOURCE, training_eligibility="blocked_pending_license_review")
        data = self.root / "dataset"
        (data / "healthy").mkdir(parents=True)
        for index in range(3):
            (data / "healthy" / f"{index}.png").write_bytes(png_bytes(index))
        audit = audit_dataset(data, blocked_source, "classification")
        groups = self._group_map([(f"healthy/{index}.png", f"farm-{index}") for index in range(3)])
        with self.assertRaisesRegex(PipelineError, "not cleared for manifest generation"):
            generate_manifests(audit, groups, self.root / "blocked_manifests")
        self.assertFalse((self.root / "blocked_manifests").exists())

    def test_manifest_requires_explicit_rights_even_if_registry_says_cleared(self) -> None:
        source = dict(SOURCE, ml_training_status="unclear")
        data = self.root / "dataset"
        (data / "healthy").mkdir(parents=True)
        for index in range(3):
            (data / "healthy" / f"{index}.png").write_bytes(png_bytes(index))
        audit = audit_dataset(data, source, "classification")
        groups = self._group_map([(f"healthy/{index}.png", f"farm-{index}") for index in range(3)])
        with self.assertRaisesRegex(PipelineError, "explicit access, ML training"):
            generate_manifests(audit, groups, self.root / "blocked_rights")

    def test_classification_audit_checks_format_duplicates_labels_and_imbalance(self) -> None:
        data = self.root / "dataset"
        (data / "healthy").mkdir(parents=True)
        (data / "non-healthy").mkdir()
        (data / "unlabelled").mkdir()
        (data / "healthy" / "h1.png").write_bytes(png_bytes())
        (data / "healthy" / "h2.png").write_bytes(png_bytes())
        (data / "healthy" / "h3.jpg").write_bytes(jpeg_bytes(1))
        (data / "non-healthy" / "n1.jpg").write_bytes(jpeg_bytes())
        (data / "unlabelled" / "u.png").write_bytes(png_bytes(2))
        (data / "healthy" / "bad.png").write_bytes(b"not png")
        (data / "healthy" / "ignored.webp").write_bytes(b"not inspected")

        audit = audit_dataset(data, SOURCE, "classification")
        self.assertEqual(audit["class_distribution"], {"healthy": 3, "non-healthy": 1})
        self.assertEqual(len(audit["corrupt_files"]), 1)
        self.assertEqual(len(audit["missing_labels"]), 1)
        self.assertEqual(len(audit["duplicate_groups"]), 1)
        self.assertEqual(len(audit["unsupported_files"]), 1)
        self.assertFalse(audit["labels_are_diagnoses"])
        self.assertEqual(audit["class_imbalance_ratio"], 3)
        out = self.root / "report"
        write_audit(audit, out)
        self.assertTrue((out / "audit.json").is_file())
        self.assertIn("do not confirm a disease", (out / "audit.md").read_text())

    def test_grouped_manifests_keep_groups_and_duplicates_in_one_split(self) -> None:
        data = self.root / "dataset"
        (data / "healthy").mkdir(parents=True)
        (data / "non-healthy").mkdir()
        files = [
            ("healthy/a.png", png_bytes(), "farm-a"),
            ("healthy/a-copy.png", png_bytes(), "farm-b"),
            ("healthy/b.png", png_bytes(1), "farm-c"),
            ("non-healthy/c.jpg", jpeg_bytes(), "farm-d"),
            ("non-healthy/d.jpg", jpeg_bytes(1), "farm-e"),
            ("non-healthy/e.png", png_bytes(2), "farm-f"),
        ]
        for relative, contents, _ in files:
            path = data / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
        audit = audit_dataset(data, SOURCE, "classification")
        groups = self._group_map([(relative, group) for relative, _, group in files])
        output = self.root / "manifests"
        summary = generate_manifests(audit, groups, output, seed=17)
        self.assertEqual(set(summary["sample_counts"]), {"train", "validation", "test"})
        self.assertTrue(all(count > 0 for count in summary["sample_counts"].values()))
        rows = []
        for split in ("train", "validation", "test"):
            with (output / f"{split}.csv").open(encoding="utf-8", newline="") as stream:
                rows.extend(csv.DictReader(stream))
        group_splits: dict[str, set[str]] = {}
        hash_splits: dict[str, set[str]] = {}
        for row in rows:
            group_splits.setdefault(row["group_id"], set()).add(row["split"])
            hash_splits.setdefault(row["sha256"], set()).add(row["split"])
            self.assertEqual(row["image_type"], "droppings")
        self.assertTrue(all(len(splits) == 1 for splits in group_splits.values()))
        self.assertTrue(all(len(splits) == 1 for splits in hash_splits.values()))
        self.assertTrue((output / "split_summary.json").is_file())

    def test_split_refuses_missing_group_ids(self) -> None:
        data = self.root / "dataset"
        (data / "healthy").mkdir(parents=True)
        for index in range(3):
            (data / "healthy" / f"{index}.png").write_bytes(png_bytes(index))
        audit = audit_dataset(data, SOURCE, "classification")
        groups = self._group_map([("healthy/0.png", "farm-a"), ("healthy/1.png", "farm-b")])
        with self.assertRaisesRegex(PipelineError, "Group IDs are missing"):
            generate_manifests(audit, groups, self.root / "manifests")

    def test_detection_audit_uses_yolo_annotations_separately(self) -> None:
        detection_source = dict(SOURCE, supported_modalities="detection", image_type="lesion_photograph", labels="visible feature")
        data = self.root / "images"
        labels = self.root / "labels"
        data.mkdir()
        labels.mkdir()
        for index in range(3):
            (data / f"case-{index}.jpg").write_bytes(jpeg_bytes(index))
            (labels / f"case-{index}.txt").write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")
        audit = audit_dataset(data, detection_source, "detection", labels)
        self.assertEqual(audit["class_distribution"], {"visible feature": 3})
        self.assertTrue(all(sample["eligible"] for sample in audit["samples"]))
        groups = self._group_map([(f"case-{index}.jpg", f"case-{index}") for index in range(3)])
        output = self.root / "detection_manifests"
        generate_manifests(audit, groups, output, seed=2)
        with (output / "train.csv").open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            self.assertIn("annotation_path", reader.fieldnames)

    def test_detection_audit_reports_orphan_annotations(self) -> None:
        source = dict(SOURCE, supported_modalities="detection", image_type="lesion_photograph", labels="visible feature")
        images, labels = self.root / "images", self.root / "labels"
        images.mkdir()
        labels.mkdir()
        (images / "case.jpg").write_bytes(jpeg_bytes())
        (labels / "case.txt").write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        (labels / "orphan.txt").write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
        audit = audit_dataset(images, source, "detection", labels)
        self.assertEqual(audit["orphan_annotations"], ["orphan.txt"])

    def test_droppings_source_cannot_be_used_as_detection_data(self) -> None:
        data = self.root / "images"
        labels = self.root / "labels"
        data.mkdir()
        labels.mkdir()
        with self.assertRaisesRegex(PipelineError, "not registered for detection"):
            audit_dataset(data, SOURCE, "detection", labels)


if __name__ == "__main__":
    unittest.main()
