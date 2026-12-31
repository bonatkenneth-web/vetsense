"""Dependency-light configuration and evaluation helpers for classification.

This module does not train models and does not load image files.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from training.dataset_pipeline import PipelineError


DEFAULT_CONFIG: dict[str, Any] = {
    "model": "mobilenet_v3_small",
    "image_size": 224,
    "batch_size": 16,
    "epochs": 20,
    "learning_rate": 0.001,
    "seed": 42,
    "num_workers": 0,
    "class_labels": [],
    "imbalance_strategy": "weighted_sampler",
    "pretrained": True,
}


def preprocessing_spec(image_size: int, training: bool) -> dict[str, Any]:
    """Return the shared resize/normalization plan and train-only augmentation."""
    if image_size < 32:
        raise PipelineError("image_size must be at least 32 pixels.")
    return {
        "resize_shortest_edge": image_size,
        "center_crop": [image_size, image_size],
        "color_mode": "RGB",
        "tensor_scale": "0_to_1",
        "normalize_mean": [0.485, 0.456, 0.406],
        "normalize_std": [0.229, 0.224, 0.225],
        "augmentation": (["random_horizontal_flip", "mild_color_jitter"] if training else []),
    }


def load_config(path: Path) -> dict[str, Any]:
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(f"Cannot read classification config: {error}") from error
    if not isinstance(config, dict):
        raise PipelineError("Classification config must be a JSON object.")
    result = {**DEFAULT_CONFIG, **config}
    if result["model"] not in {"mobilenet_v3_small", "efficientnet_b0"}:
        raise PipelineError("model must be mobilenet_v3_small or efficientnet_b0.")
    labels = result["class_labels"]
    if not isinstance(labels, list) or len(labels) < 2 or any(not isinstance(x, str) or not x.strip() for x in labels):
        raise PipelineError("class_labels must contain at least two non-empty strings.")
    if len(set(labels)) != len(labels):
        raise PipelineError("class_labels must be unique and ordered.")
    if result["image_size"] < 32 or result["batch_size"] < 1 or result["epochs"] < 1:
        raise PipelineError("image_size, batch_size, and epochs must be positive and usable.")
    if result["imbalance_strategy"] not in {"weighted_sampler", "class_weights", "none"}:
        raise PipelineError("Unsupported imbalance_strategy.")
    return result


def validate_classification_manifests(directory: Path, class_labels: list[str]) -> dict[str, list[dict[str, str]]]:
    if len(class_labels) < 2 or len(set(class_labels)) != len(class_labels):
        raise PipelineError("Configured class labels must be unique and contain at least two labels.")
    manifests: dict[str, list[dict[str, str]]] = {}
    required = {"dataset_id", "image_type", "image_path", "group_id", "sha256", "label", "split"}
    groups: dict[str, str] = {}
    hashes: dict[str, str] = {}
    for split in ("train", "validation", "test"):
        file_path = directory / f"{split}.csv"
        try:
            with file_path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                if not required.issubset(reader.fieldnames or []):
                    raise PipelineError(f"{file_path} is missing required classification columns.")
                rows = list(reader)
        except OSError as error:
            raise PipelineError(f"Cannot read manifest {file_path}: {error}") from error
        if not rows:
            raise PipelineError(f"{split} manifest is empty.")
        for row in rows:
            if row["split"] != split:
                raise PipelineError(f"Row in {split}.csv declares a different split.")
            if row["label"] not in class_labels:
                raise PipelineError(f"Unknown classification label: {row['label']}")
            if not row["image_path"] or not row["dataset_id"] or not row["group_id"]:
                raise PipelineError("Manifest rows require dataset_id, image_path, and group_id.")
            image_hash = row["sha256"]
            if len(image_hash) != 64 or any(char not in "0123456789abcdef" for char in image_hash.lower()):
                raise PipelineError("Manifest rows require a valid SHA-256 image digest.")
            for key, value in ((row["group_id"], split), ("sha256:" + row["sha256"], split)):
                if key in groups and groups[key] != value:
                    raise PipelineError("Farm/animal/case groups and duplicate images must not cross splits.")
                groups[key] = value
        manifests[split] = rows
    return manifests


def reproducibility_digest(config: dict[str, Any], manifest_paths: Iterable[Path]) -> str:
    digest = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode())
    for path in sorted(manifest_paths, key=lambda item: item.name):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def classification_metrics(labels: list[str], truth: list[str], predicted: list[str]) -> dict[str, Any]:
    if len(truth) != len(predicted) or not truth:
        raise PipelineError("Evaluation needs equally sized, non-empty truth and prediction lists.")
    if any(item not in labels for item in truth + predicted):
        raise PipelineError("Evaluation contains an unsupported label.")
    matrix = {actual: {guess: 0 for guess in labels} for actual in labels}
    for actual, guess in zip(truth, predicted):
        matrix[actual][guess] += 1
    per_class = {}
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in labels if other != label)
        fn = sum(matrix[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1, "support": sum(matrix[label].values())}
    total = len(truth)
    report = {
        "sample_count": total,
        "accuracy": sum(truth[i] == predicted[i] for i in range(total)) / total,
        "class_labels": labels,
        "confusion_matrix": matrix,
        "per_class": per_class,
        "macro_precision": sum(row["precision"] for row in per_class.values()) / len(labels),
        "macro_recall": sum(row["recall"] for row in per_class.values()) / len(labels),
        "macro_f1": sum(row["f1"] for row in per_class.values()) / len(labels),
        "clinical_validation": "not established",
        "interpretation": "Possible visual category only; not a diagnosis.",
    }
    return report


def write_evaluation_report(report: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def checkpoint_metadata(
    config: dict[str, Any], dataset_ids: list[str], manifest_digest: str, seed: int,
    dataset_provenance: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "model_version": "0.1.0",
        "task": "image_classification",
        "architecture": config["model"],
        "class_labels": config["class_labels"],
        "dataset_ids": sorted(set(dataset_ids)),
        "dataset_provenance": dataset_provenance or [],
        "manifest_sha256": manifest_digest,
        "seed": seed,
        "clinical_validation": "not established",
        "safety": "Possible findings only; no diagnosis from image alone.",
    }
