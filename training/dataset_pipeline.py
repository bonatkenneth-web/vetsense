"""Audit local poultry images and create leakage-aware dataset manifests.

This module prepares data only. It does not download data or train a model.
Only Python's standard library is used.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import struct
import zlib
from pathlib import Path
from typing import Any


TRAINING_DIR = Path(__file__).resolve().parent
DEFAULT_REGISTRY = TRAINING_DIR / "dataset_sources.csv"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
MAX_IMAGE_BYTES = 128 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
RIGHTS_FIELDS = (
    "access_permission_status", "internal_research_status", "ml_training_status",
    "validation_testing_status", "commercial_model_use_status",
    "original_material_redistribution_status", "trained_weights_distribution_status",
)
RIGHTS_VALUES = {"permitted", "permitted_with_conditions", "permission_required", "not_permitted", "unclear", "not_applicable"}


class PipelineError(ValueError):
    """Raised when source metadata or dataset structure cannot be used safely."""


def load_registry(registry_path: Path = DEFAULT_REGISTRY) -> dict[str, dict[str, str]]:
    with registry_path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    required = {
        "dataset_id", "dataset_name", "original_source_url", "download_location", "licence",
        "attribution_requirements", "commercial_use_permission", "species", "breed",
        "disease_or_visual_category", "image_type", "number_of_images", "labels",
        "label_verification_status", "annotation_format", "collection_location",
        "dataset_version", "date_last_reviewed", "supported_modalities", "training_eligibility", "notes",
        *RIGHTS_FIELDS, "data_use_eligibility_class", "legal_review_required", "rights_terms_url", "rights_review_notes",
    }
    if not rows or not required.issubset(rows[0]):
        raise PipelineError("The source registry is empty or missing required columns.")
    registry: dict[str, dict[str, str]] = {}
    for row in rows:
        dataset_id = (row.get("dataset_id") or "").strip()
        if not dataset_id or dataset_id in registry:
            raise PipelineError("Every registry record needs a unique dataset_id.")
        registry[dataset_id] = {key: (value or "").strip() for key, value in row.items()}
        record = registry[dataset_id]
        if record["data_use_eligibility_class"] not in {"A", "B", "C", "D", "E"}:
            raise PipelineError(f"Invalid data-use eligibility class for {dataset_id}.")
        if record["legal_review_required"] not in {"0", "1"}:
            raise PipelineError(f"legal_review_required must be 0 or 1 for {dataset_id}.")
        if any(record[field] not in RIGHTS_VALUES for field in RIGHTS_FIELDS):
            raise PipelineError(f"Invalid rights status for {dataset_id}.")
    return registry


def _read_jpeg_dimensions(data: bytes) -> tuple[int, int]:
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("JPEG start/end markers are missing")
    offset = 2
    dimensions: tuple[int, int] | None = None
    saw_scan = False
    sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while offset < len(data) - 2:
        if data[offset] != 0xFF:
            raise ValueError("JPEG marker is malformed")
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset >= len(data):
            break
        marker = data[offset]
        offset += 1
        if marker == 0xD9:
            break
        if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(data):
            raise ValueError("JPEG segment length is missing")
        segment_length = int.from_bytes(data[offset : offset + 2], "big")
        if segment_length < 2 or offset + segment_length > len(data):
            raise ValueError("JPEG segment is truncated")
        segment = data[offset + 2 : offset + segment_length]
        if marker in sof_markers:
            if len(segment) < 6:
                raise ValueError("JPEG frame header is incomplete")
            height = int.from_bytes(segment[1:3], "big")
            width = int.from_bytes(segment[3:5], "big")
            dimensions = (width, height)
        if marker == 0xDA:
            saw_scan = True
            break
        offset += segment_length
    if dimensions is None or not saw_scan:
        raise ValueError("JPEG frame or scan header is missing")
    return dimensions


def _read_png_dimensions(data: bytes) -> tuple[int, int]:
    signature = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(signature):
        raise ValueError("PNG signature is missing")
    offset = len(signature)
    width = height = 0
    saw_header = False
    saw_data = False
    saw_end = False
    compressed = bytearray()
    while offset + 12 <= len(data):
        length = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8]
        end = offset + 12 + length
        if length > len(data) or end > len(data):
            raise ValueError("PNG chunk is truncated")
        payload = data[offset + 8 : offset + 8 + length]
        stored_crc = int.from_bytes(data[offset + 8 + length : end], "big")
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != stored_crc:
            raise ValueError("PNG chunk checksum is invalid")
        if not saw_header:
            if kind != b"IHDR" or length != 13:
                raise ValueError("PNG header is missing")
            width, height = struct.unpack(">II", payload[:8])
            saw_header = True
        elif kind == b"IDAT":
            saw_data = True
            compressed.extend(payload)
        elif kind == b"IEND":
            if length != 0 or not saw_data or end != len(data):
                raise ValueError("PNG end chunk is invalid")
            saw_end = True
            break
        offset = end
    if not saw_header or not saw_data or not saw_end:
        raise ValueError("PNG is missing a required chunk")
    try:
        inflater = zlib.decompressobj()
        inflated = inflater.decompress(bytes(compressed), MAX_IMAGE_BYTES + 1)
    except zlib.error as error:
        raise ValueError("PNG image data cannot be decompressed") from error
    if len(inflated) > MAX_IMAGE_BYTES or inflater.unconsumed_tail or inflater.unused_data or not inflater.eof:
        raise ValueError("PNG image data is invalid or too large")
    return width, height


def inspect_image(path: Path) -> dict[str, Any]:
    try:
        size = path.stat().st_size
        if size <= 0 or size > MAX_IMAGE_BYTES:
            raise ValueError("file is empty or exceeds the audit size limit")
        data = path.read_bytes()
        if data.startswith(b"\xff\xd8"):
            image_format = "JPEG"
            width, height = _read_jpeg_dimensions(data)
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            image_format = "PNG"
            width, height = _read_png_dimensions(data)
        else:
            raise ValueError("unsupported or unrecognised image signature")
        if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
            raise ValueError("dimensions are empty or exceed the pixel limit")
        return {"format": image_format, "width": width, "height": height, "error": None}
    except (OSError, ValueError) as error:
        return {"format": None, "width": None, "height": None, "error": str(error)}


def _parse_yolo_file(path: Path, class_names: list[str]) -> tuple[list[int], str | None]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        return [], f"annotation cannot be read: {error}"
    class_ids: list[int] = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        columns = line.split()
        if len(columns) != 5:
            return [], f"line {line_number} must contain class and four box values"
        try:
            class_id = int(columns[0])
            values = [float(value) for value in columns[1:]]
        except ValueError:
            return [], f"line {line_number} has a non-numeric value"
        if class_id < 0 or class_id >= len(class_names):
            return [], f"line {line_number} class_id is outside the source label list"
        if any(value < 0 or value > 1 for value in values):
            return [], f"line {line_number} box values must be normalised from 0 to 1"
        if values[2] <= 0 or values[3] <= 0:
            return [], f"line {line_number} box width and height must be positive"
        x_center, y_center, box_width, box_height = values
        if x_center - box_width / 2 < 0 or x_center + box_width / 2 > 1:
            return [], f"line {line_number} box exceeds image width"
        if y_center - box_height / 2 < 0 or y_center + box_height / 2 > 1:
            return [], f"line {line_number} box exceeds image height"
        class_ids.append(class_id)
    return class_ids, None


def audit_dataset(
    dataset_root: Path,
    source: dict[str, str],
    modality: str,
    labels_root: Path | None = None,
) -> dict[str, Any]:
    if modality not in {"classification", "detection"}:
        raise PipelineError("modality must be classification or detection")
    supported_modalities = {item.strip() for item in source.get("supported_modalities", "").split(";") if item.strip()}
    if modality not in supported_modalities:
        raise PipelineError(f"Source {source.get('dataset_id')} is not registered for {modality}.")
    if not dataset_root.is_dir():
        raise PipelineError(f"Dataset directory not found: {dataset_root}")
    if modality == "detection" and (labels_root is None or not labels_root.is_dir()):
        raise PipelineError("Object detection audit requires an existing --labels-root.")

    class_names = [label.strip() for label in source.get("labels", "").split(";") if label.strip()]
    image_paths = sorted(
        (path for path in dataset_root.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda path: path.as_posix().lower(),
    )
    samples: list[dict[str, Any]] = []
    corrupt_files: list[dict[str, str]] = []
    missing_labels: list[str] = []
    invalid_annotations: list[dict[str, str]] = []
    missing_annotations: list[str] = []
    orphan_annotations: list[str] = []
    unsupported_files = [
        path.relative_to(dataset_root).as_posix()
        for path in dataset_root.rglob("*")
        if path.is_file() and path.suffix.lower() in {".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic"}
    ]
    class_distribution = {name: 0 for name in class_names}
    hashes: dict[str, list[str]] = {}

    for path in image_paths:
        relative = path.relative_to(dataset_root).as_posix()
        image_info = inspect_image(path)
        if image_info["error"]:
            corrupt_files.append({"path": relative, "reason": image_info["error"]})
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        hashes.setdefault(digest, []).append(relative)
        sample: dict[str, Any] = {
            "image_path": relative,
            "sha256": digest,
            "format": image_info["format"],
            "width": image_info["width"],
            "height": image_info["height"],
            "image_type": source.get("image_type", ""),
            "dataset_id": source.get("dataset_id", ""),
            "eligible": False,
        }
        if modality == "classification":
            label = Path(relative).parts[0] if len(Path(relative).parts) > 1 else ""
            sample["label"] = label
            if label not in class_names:
                missing_labels.append(relative)
            else:
                class_distribution[label] += 1
                sample["eligible"] = True
        else:
            annotation_path = labels_root / Path(relative).with_suffix(".txt")  # type: ignore[operator]
            annotation_relative = Path(relative).with_suffix(".txt").as_posix()
            sample["annotation_path"] = annotation_relative
            if not annotation_path.is_file():
                missing_annotations.append(relative)
                sample["object_count"] = None
            else:
                class_ids, annotation_error = _parse_yolo_file(annotation_path, class_names)
                sample["object_count"] = len(class_ids)
                sample["object_labels"] = [class_names[class_id] for class_id in class_ids]
                if annotation_error:
                    invalid_annotations.append({"path": annotation_relative, "reason": annotation_error})
                else:
                    sample["eligible"] = True
                    for class_id in class_ids:
                        class_distribution[class_names[class_id]] += 1
        samples.append(sample)

    if modality == "detection" and labels_root is not None:
        expected = {Path(item["image_path"]).with_suffix(".txt").as_posix() for item in samples}
        orphan_annotations = sorted(
            path.relative_to(labels_root).as_posix()
            for path in labels_root.rglob("*.txt")
            if path.is_file() and path.relative_to(labels_root).as_posix() not in expected
        )

    duplicates = [
        {"sha256": digest, "paths": paths}
        for digest, paths in hashes.items()
        if len(paths) > 1
    ]
    nonzero_counts = [count for count in class_distribution.values() if count]
    if len(class_distribution) >= 2 and any(count == 0 for count in class_distribution.values()):
        imbalance_ratio: float | str | None = "infinite (one or more classes have zero samples)"
    else:
        imbalance_ratio = (max(nonzero_counts) / min(nonzero_counts)) if len(nonzero_counts) >= 2 else None
    registry_license = source.get("licence", "").strip()
    license_status = source.get("licence_status", "").strip() or source.get("training_eligibility", "").strip()
    attribution = source.get("attribution", "").strip() or source.get("attribution_requirements", "").strip()
    licensing_issues: list[str] = []
    commercial_permission = source.get("commercial_use_permission", "").lower()
    if not registry_license or registry_license.lower() in {"unknown", "unclear", "not verified"} or not license_status:
        licensing_issues.append("License or license status is missing from the source registry.")
    elif "unknown" in license_status.lower() or "unclear" in license_status.lower() or "unknown" in commercial_permission or "unclear" in commercial_permission:
        licensing_issues.append("License permission is unclear; do not download or redistribute this source.")
    verification = source.get("verification_status", "").strip() or source.get("label_verification_status", "").strip()
    verification_gaps = []
    if "not audited" in verification.lower() or "not independently checked" in verification.lower() or "not verified" in verification.lower():
        verification_gaps.append("Dataset files and annotations have not been inspected.")
    if "blocked" in source.get("training_eligibility", "").lower():
        verification_gaps.append("Dataset is blocked from manifest generation until its recorded review gates are cleared.")
    if not attribution:
        verification_gaps.append("Attribution details are missing.")

    labels_are_diagnoses = False
    audit = {
        "dataset_id": source.get("dataset_id", ""),
        "dataset_name": source.get("dataset_name", ""),
        "dataset_url": source.get("original_source_url", ""),
        "modality": modality,
        "image_type": source.get("image_type", ""),
        "species": source.get("species", ""),
        "attribution": attribution,
        "class_names": class_names,
        "labels_are_diagnoses": labels_are_diagnoses,
        "label_interpretation": "Dataset labels are recorded as supplied and are not confirmed veterinary diagnoses.",
        "licence": registry_license,
        "licence_status": license_status,
        "licensing_issues": licensing_issues,
        "verification_status": verification,
        "training_eligibility": source.get("training_eligibility", "unreviewed"),
        "data_use_eligibility_class": source.get("data_use_eligibility_class", "E"),
        "legal_review_required": source.get("legal_review_required", "1") == "1",
        "rights_terms_url": source.get("rights_terms_url", ""),
        "rights_review_notes": source.get("rights_review_notes", ""),
        "permissions_by_use": {field: source.get(field, "unclear") for field in RIGHTS_FIELDS},
        "verification_gaps": verification_gaps,
        "source_notes": source.get("notes", ""),
        "image_count_found": len(image_paths),
        "valid_image_count": len(samples),
        "eligible_image_count": sum(1 for sample in samples if sample["eligible"]),
        "formats": _count_values(sample["format"] for sample in samples),
        "dimensions": _count_values(f"{sample['width']}x{sample['height']}" for sample in samples),
        "corrupt_files": corrupt_files,
        "unsupported_files": sorted(unsupported_files),
        "missing_labels": missing_labels,
        "missing_annotations": missing_annotations,
        "orphan_annotations": orphan_annotations,
        "invalid_annotations": invalid_annotations,
        "duplicate_groups": duplicates,
        "class_distribution": class_distribution,
        "class_imbalance_ratio": imbalance_ratio,
        "samples": samples,
        "grouping_status": "not_checked; provide a trusted group map before splitting",
    }
    return audit


def _count_values(values: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[str(value)] = counts.get(str(value), 0) + 1
    return dict(sorted(counts.items()))


def _markdown_report(audit: dict[str, Any]) -> str:
    distribution = audit["class_distribution"]
    rows = "\n".join(f"| {name} | {count} |" for name, count in distribution.items()) or "| (none) | 0 |"
    licensing = audit["licensing_issues"] or ["No missing or explicitly unclear license fields were found in the registry."]
    gaps = audit["verification_gaps"] or ["No registry verification gaps were recorded."]
    return (
        f"# Dataset audit: {audit['dataset_name']}\n\n"
        f"- Dataset ID: `{audit['dataset_id']}`\n"
        f"- Modality: `{audit['modality']}`\n"
        f"- Image type: `{audit['image_type']}`\n"
        f"- License: {audit['licence']} ({audit['licence_status']})\n"
        f"- Data-use eligibility: `{audit['data_use_eligibility_class']}`; legal review required: `{audit['legal_review_required']}`\n"
        f"- Images found / structurally valid / eligible: {audit['image_count_found']} / "
        f"{audit['valid_image_count']} / {audit['eligible_image_count']}\n"
        f"- Duplicate groups: {len(audit['duplicate_groups'])}\n"
        f"- Class imbalance ratio: {audit['class_imbalance_ratio']}\n"
        f"- Grouping: {audit['grouping_status']}\n\n"
        "## Class distribution\n\n| Label | Image/object count |\n|---|---:|\n"
        f"{rows}\n\n"
        "## Permissions by use\n\n" + "\n".join(
            f"- {field.replace('_', ' ')}: `{status}`"
            for field, status in audit["permissions_by_use"].items()
        ) + "\n\n"
        f"- Rights review: {audit['rights_review_notes']}\n\n"
        "## Licensing issues\n\n" + "\n".join(f"- {item}" for item in licensing) + "\n\n"
        "## Verification gaps\n\n" + "\n".join(f"- {item}" for item in gaps) + "\n\n"
        f"- Corrupt/unreadable files: {len(audit['corrupt_files'])}\n"
        f"- Missing labels: {len(audit['missing_labels'])}\n"
        f"- Missing detection annotations: {len(audit['missing_annotations'])}\n"
        f"- Invalid detection annotations: {len(audit['invalid_annotations'])}\n\n"
        f"- Unsupported image-format files: {len(audit['unsupported_files'])}\n\n"
        "Healthy/non-healthy class names are source labels only; they do not confirm a disease.\n"
    )


def write_audit(audit: dict[str, Any], output_directory: Path) -> None:
    output_directory.mkdir(parents=True, exist_ok=True)
    public_audit = {key: value for key, value in audit.items() if key != "samples"}
    (output_directory / "audit.json").write_text(
        json.dumps(public_audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_directory / "audit.md").write_text(_markdown_report(audit), encoding="utf-8")


def _read_group_map(path: Path) -> dict[str, str]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"relative_path", "group_id"}.issubset(reader.fieldnames or []):
            raise PipelineError("Group map must have relative_path and group_id columns.")
        result: dict[str, str] = {}
        for row in reader:
            relative = (row.get("relative_path") or "").strip().replace("\\", "/")
            group_id = (row.get("group_id") or "").strip()
            if not relative or not group_id:
                raise PipelineError("Every group-map row needs a relative_path and group_id.")
            if relative in result:
                raise PipelineError(f"Duplicate group-map path: {relative}")
            result[relative] = group_id
    return result


class _DisjointGroups:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        if item not in self.parent:
            self.parent[item] = item
        if self.parent[item] != item:
            self.parent[item] = self.find(self.parent[item])
        return self.parent[item]

    def union(self, left: str, right: str) -> None:
        left_root = self.find(left)
        right_root = self.find(right)
        if left_root != right_root:
            first, second = sorted((left_root, right_root))
            self.parent[second] = first


def _effective_groups(samples: list[dict[str, Any]], group_map: dict[str, str]) -> dict[str, str]:
    eligible = [sample for sample in samples if sample["eligible"]]
    missing = [sample["image_path"] for sample in eligible if not group_map.get(sample["image_path"], "").strip()]
    if missing:
        raise PipelineError(f"Group IDs are missing for {len(missing)} eligible images; splitting is blocked.")
    disjoint = _DisjointGroups()
    for sample in eligible:
        disjoint.union("group:" + group_map[sample["image_path"]], "sha256:" + sample["sha256"])
    members: dict[str, list[str]] = {}
    roots: dict[str, str] = {}
    for sample in eligible:
        path = sample["image_path"]
        root = disjoint.find("group:" + group_map[path])
        roots[path] = root
        members.setdefault(root, []).append(path)
    labels: dict[str, str] = {}
    for root, paths in members.items():
        label = "group-" + hashlib.sha256("\n".join(sorted(paths)).encode("utf-8")).hexdigest()[:16]
        labels[root] = label
    return {path: labels[root] for path, root in roots.items()}


def _assign_splits(
    group_sizes: dict[str, int], seed: int, ratios: tuple[float, float, float]
) -> dict[str, str]:
    if len(group_sizes) < 3:
        raise PipelineError("At least three independent groups are required for train/validation/test splits.")
    split_names = ("train", "validation", "test")
    total = sum(group_sizes.values())
    targets = {name: total * ratio for name, ratio in zip(split_names, ratios)}
    randomizer = random.Random(seed)
    groups = sorted(group_sizes)
    randomizer.shuffle(groups)
    assignment = {groups[index]: split_names[index] for index in range(3)}
    counts = {name: 0 for name in split_names}
    for group in groups[:3]:
        counts[assignment[group]] += group_sizes[group]
    for group in groups[3:]:
        candidates = list(split_names)
        randomizer.shuffle(candidates)
        split = min(
            candidates,
            key=lambda name: ((counts[name] + group_sizes[group] - targets[name]) ** 2) / max(targets[name], 1),
        )
        assignment[group] = split
        counts[split] += group_sizes[group]
    return assignment


def generate_manifests(
    audit: dict[str, Any], group_map_path: Path, output_directory: Path, seed: int = 42,
    ratios: tuple[float, float, float] = (0.70, 0.15, 0.15),
) -> dict[str, Any]:
    if audit.get("training_eligibility") != "cleared":
        raise PipelineError("Dataset is not cleared for manifest generation; complete and review its licence, label, and file audit first.")
    permissions = audit.get("permissions_by_use", {})
    required_rights = (
        "access_permission_status", "ml_training_status", "validation_testing_status",
        "commercial_model_use_status",
    )
    if any(permissions.get(field) not in {"permitted", "permitted_with_conditions"} for field in required_rights):
        raise PipelineError("Dataset lacks explicit access, ML training, validation/testing, or commercial model-use permission.")
    if audit.get("data_use_eligibility_class") in {"C", "D", "E"}:
        raise PipelineError("Dataset eligibility class does not permit this training manifest.")
    if audit.get("legal_review_required"):
        raise PipelineError("Dataset requires legal review before manifest generation.")
    if audit.get("modality") == "detection" and (
        audit.get("missing_annotations") or audit.get("invalid_annotations") or audit.get("orphan_annotations")
    ):
        raise PipelineError("Detection annotations are incomplete or invalid; resolve image/annotation mismatches first.")
    if any(ratio <= 0 for ratio in ratios) or abs(sum(ratios) - 1.0) > 1e-9:
        raise PipelineError("Split ratios must all be positive and sum to 1.")
    group_map = _read_group_map(group_map_path)
    eligible = [sample for sample in audit["samples"] if sample["eligible"]]
    unknown_paths = sorted(set(group_map) - {sample["image_path"] for sample in audit["samples"]})
    if unknown_paths:
        raise PipelineError(f"Group map contains paths not found in this dataset: {unknown_paths[:3]}")
    effective = _effective_groups(audit["samples"], group_map)
    group_sizes: dict[str, int] = {}
    for sample in eligible:
        group_id = effective[sample["image_path"]]
        group_sizes[group_id] = group_sizes.get(group_id, 0) + 1
    assignment = _assign_splits(group_sizes, seed, ratios)

    modality = audit["modality"]
    output_directory.mkdir(parents=True, exist_ok=True)
    headers = (
        ["dataset_id", "image_type", "image_path", "group_id", "sha256", "label", "split"]
        if modality == "classification"
        else ["dataset_id", "image_type", "image_path", "annotation_path", "group_id", "sha256", "object_count", "split"]
    )
    rows_by_split: dict[str, list[dict[str, Any]]] = {name: [] for name in ("train", "validation", "test")}
    for sample in eligible:
        group_id = effective[sample["image_path"]]
        row = {
            "dataset_id": sample["dataset_id"],
            "image_type": sample["image_type"],
            "image_path": sample["image_path"],
            "group_id": group_id,
            "sha256": sample["sha256"],
            "split": assignment[group_id],
        }
        if modality == "classification":
            row["label"] = sample["label"]
        else:
            row["annotation_path"] = sample["annotation_path"]
            row["object_count"] = sample["object_count"]
        rows_by_split[row["split"]].append(row)

    for split_name, rows in rows_by_split.items():
        with (output_directory / f"{split_name}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
    split_counts = {name: len(rows) for name, rows in rows_by_split.items()}
    samples_by_path = {sample["image_path"]: sample for sample in eligible}
    split_label_counts: dict[str, dict[str, int]] = {}
    for split_name, rows in rows_by_split.items():
        counts: dict[str, int] = {}
        for row in rows:
            sample = samples_by_path[row["image_path"]]
            labels = [sample["label"]] if modality == "classification" else sample["object_labels"]
            for label in labels:
                counts[label] = counts.get(label, 0) + 1
        split_label_counts[split_name] = dict(sorted(counts.items()))
    split_summary = {
        "dataset_id": audit["dataset_id"],
        "modality": modality,
        "image_type": audit["image_type"],
        "seed": seed,
        "ratios": dict(zip(("train", "validation", "test"), ratios)),
        "sample_counts": split_counts,
        "group_counts": {name: len({row["group_id"] for row in rows}) for name, rows in rows_by_split.items()},
        "label_or_object_counts_by_split": split_label_counts,
        "groups_do_not_cross_splits": True,
        "duplicate_hashes_tied": True,
    }
    (output_directory / "split_summary.json").write_text(
        json.dumps(split_summary, indent=2) + "\n", encoding="utf-8"
    )
    return split_summary


def _write_registry_only_report(source: dict[str, str], output_directory: Path) -> None:
    output_directory.mkdir(parents=True, exist_ok=True)
    audit = {
        "dataset_id": source["dataset_id"],
        "dataset_name": source["dataset_name"],
        "dataset_url": source["original_source_url"],
        "modality": "classification (repository metadata; local files not inspected)",
        "image_type": source["image_type"],
        "class_names": [item.strip() for item in source["labels"].split(";") if item.strip()],
        "labels_are_diagnoses": False,
        "licence": source["licence"],
        "licence_status": source["training_eligibility"],
        "attribution": source["attribution_requirements"],
        "verification_status": source["label_verification_status"],
        "training_eligibility": source["training_eligibility"],
        "data_use_eligibility_class": source["data_use_eligibility_class"],
        "legal_review_required": source["legal_review_required"] == "1",
        "rights_terms_url": source["rights_terms_url"],
        "rights_review_notes": source["rights_review_notes"],
        "permissions_by_use": {field: source[field] for field in RIGHTS_FIELDS},
        "dataset_files_present": False,
        "image_count_found": None,
        "valid_image_count": None,
        "eligible_image_count": None,
        "class_distribution": {item.strip(): None for item in source["labels"].split(";") if item.strip()},
        "class_imbalance_ratio": None,
        "corrupt_files": None,
        "duplicate_groups": None,
        "missing_labels": None,
        "licensing_issues": [],
        "missing_annotations": None,
        "verification_gaps": [
            "Dataset files were not downloaded or inspected.",
            "Per-image farm/animal/case group identifiers were not verified.",
            "Image integrity, duplicates, class counts, and file-level labels remain unaudited.",
            "Confirm dataset-specific license notices and retain required CC BY 4.0 attribution before reuse.",
            "Healthy/non-healthy labels have not been validated and are not diagnoses.",
        ],
        "grouping_status": "blocked until a trusted per-image group map is available",
        "notes": source["notes"],
    }
    (output_directory / "audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bullets = "\n".join(f"- {gap}" for gap in audit["verification_gaps"])
    report = (
        f"# Registry audit: {source['dataset_name']}\n\n"
        f"- Dataset: [{source['dataset_id']}]({source['original_source_url']})\n"
        f"- Image type: `{source['image_type']}` (kept separate from whole-body and lesion photographs)\n"
        f"- Repository-listed license: {source['licence']}\n"
        f"- Data-use eligibility: `{source['data_use_eligibility_class']}`; legal review required: `{source['legal_review_required']}`\n"
        f"- Attribution recorded: {source['attribution_requirements']}\n"
        f"- Source labels: {source['labels']} (not confirmed disease diagnoses)\n"
        "- Local files inspected: no\n"
        "- Actual class distribution and imbalance: not available\n"
        "- Missing file-level labels: not audited\n"
        "- Actual classification manifests: not generated\n\n"
        "## Permissions by use\n\n" + "\n".join(
            f"- {field.replace('_', ' ')}: `{source[field]}`"
            for field in RIGHTS_FIELDS
        ) + "\n\n"
        f"## Rights review\n\n{source['rights_review_notes']}\n\n"
        "## Verification gaps\n\n" + bullets + "\n\n"
        "The dataset was not downloaded. The repository record states 14,618 100×100 JPEG images; these counts and properties have not been independently checked against the files.\n"
    )
    (output_directory / "audit.md").write_text(report, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("audit", "split", "registry-audit"))
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--dataset-id")
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--labels-root", type=Path)
    parser.add_argument("--group-map", type=Path)
    parser.add_argument("--modality", choices=("classification", "detection"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    registry = load_registry(args.registry)
    if not args.dataset_id or args.dataset_id not in registry:
        raise SystemExit("Provide a --dataset-id present in the source registry.")
    source = registry[args.dataset_id]
    if args.command == "registry-audit":
        _write_registry_only_report(source, args.output)
        return
    if args.dataset_root is None or args.modality is None:
        raise SystemExit("audit/split require --dataset-root and --modality.")
    audit = audit_dataset(args.dataset_root, source, args.modality, args.labels_root)
    write_audit(audit, args.output)
    if args.command == "split":
        if args.group_map is None:
            raise SystemExit("split requires --group-map; image-level splitting is not allowed.")
        generate_manifests(audit, args.group_map, args.output / "manifests", seed=args.seed)


if __name__ == "__main__":
    main()
