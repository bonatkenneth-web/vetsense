"""Optional PyTorch/Torchvision trainer for cleared classification manifests.

This is an explicit training entry point. It is never invoked by dataset
audits or tests. Do not run until data rights and the local manifest are cleared.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

from training.classification import (
    checkpoint_metadata,
    classification_metrics,
    load_config,
    reproducibility_digest,
    validate_classification_manifests,
    write_evaluation_report,
)
from training.dataset_pipeline import PipelineError, load_registry


def _check_training_rights(manifests: dict[str, list[dict[str, str]]], registry_path: Path) -> list[str]:
    registry = load_registry(registry_path)
    ids = sorted({row["dataset_id"] for rows in manifests.values() for row in rows})
    for dataset_id in ids:
        if dataset_id not in registry:
            raise PipelineError(f"Manifest dataset is not in the source registry: {dataset_id}")
        source = registry[dataset_id]
        if source["training_eligibility"] != "cleared" or source["data_use_eligibility_class"] not in {"A", "B"}:
            raise PipelineError(f"Dataset is not cleared for training: {dataset_id}")
        if source["legal_review_required"] == "1":
            raise PipelineError(f"Dataset still requires legal review: {dataset_id}")
        for field in ("access_permission_status", "ml_training_status", "validation_testing_status", "commercial_model_use_status"):
            if source[field] not in {"permitted", "permitted_with_conditions"}:
                raise PipelineError(f"Dataset has no explicit {field}: {dataset_id}")
    return ids


def run_training(config_path: Path, manifest_dir: Path, dataset_root: Path, output_dir: Path, registry_path: Path) -> None:
    try:
        import torch
        from PIL import Image
        from torch import nn
        from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
        from torchvision import models, transforms
    except ImportError as error:
        raise PipelineError("Training requires separately installed PyTorch, Torchvision, and Pillow.") from error

    config = load_config(config_path)
    manifests = validate_classification_manifests(manifest_dir, config["class_labels"])
    dataset_ids = _check_training_rights(manifests, registry_path)
    registry = load_registry(registry_path)
    random.seed(config["seed"])
    torch.manual_seed(config["seed"])
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(config["seed"])
    torch.use_deterministic_algorithms(True, warn_only=True)

    class_labels = config["class_labels"]
    class_index = {label: index for index, label in enumerate(class_labels)}
    train_transform = transforms.Compose([
        transforms.Resize(config["image_size"]),
        transforms.CenterCrop(config["image_size"]),
        transforms.RandomHorizontalFlip(),
        transforms.ColorJitter(brightness=0.08, contrast=0.08, saturation=0.05),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    eval_transform = transforms.Compose([
        transforms.Resize(config["image_size"]),
        transforms.CenterCrop(config["image_size"]),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    class ManifestImages(Dataset):
        def __init__(self, rows: list[dict[str, str]], transform: Any):
            self.rows, self.transform = rows, transform

        def __len__(self) -> int:
            return len(self.rows)

        def __getitem__(self, index: int):
            row = self.rows[index]
            path = (dataset_root / row["image_path"]).resolve()
            if not path.is_relative_to(dataset_root.resolve()):
                raise PipelineError("Image path escapes the dataset root.")
            with Image.open(path) as image:
                tensor = self.transform(image.convert("RGB"))
            return tensor, class_index[row["label"]]

    train_ds = ManifestImages(manifests["train"], train_transform)
    loader_generator = torch.Generator().manual_seed(config["seed"])
    loaders = {
        "train": DataLoader(train_ds, batch_size=config["batch_size"], shuffle=True, num_workers=config["num_workers"], generator=loader_generator),
        "validation": DataLoader(ManifestImages(manifests["validation"], eval_transform), batch_size=config["batch_size"], shuffle=False, num_workers=config["num_workers"]),
        "test": DataLoader(ManifestImages(manifests["test"], eval_transform), batch_size=config["batch_size"], shuffle=False, num_workers=config["num_workers"]),
    }
    if config["imbalance_strategy"] == "weighted_sampler":
        counts = [sum(row["label"] == label for row in manifests["train"]) for label in class_labels]
        if any(count == 0 for count in counts):
            raise PipelineError("Weighted sampling requires every configured class in the training split.")
        weights = [1.0 / counts[class_index[row["label"]]] for row in manifests["train"]]
        sampler = WeightedRandomSampler(weights, len(weights), replacement=True)
        loaders["train"] = DataLoader(train_ds, batch_size=config["batch_size"], sampler=sampler, num_workers=config["num_workers"], generator=loader_generator)

    if config["model"] == "mobilenet_v3_small":
        model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT if config["pretrained"] else None)
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(class_labels))
    else:
        model = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.DEFAULT if config["pretrained"] else None)
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(class_labels))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    criterion = nn.CrossEntropyLoss()
    if config["imbalance_strategy"] == "class_weights":
        counts = torch.tensor([sum(row["label"] == label for row in manifests["train"]) for label in class_labels], dtype=torch.float32)
        if bool((counts == 0).any()):
            raise PipelineError("Class weighting requires each configured class in the training split.")
        criterion = nn.CrossEntropyLoss(weight=(counts.sum() / (len(class_labels) * counts)).to(device))
    optimizer = torch.optim.AdamW(model.parameters(), lr=config["learning_rate"])
    history = []

    def epoch(loader, training: bool):
        model.train(training)
        loss_sum = correct = total = 0
        for inputs, targets in loader:
            inputs, targets = inputs.to(device), targets.to(device)
            if training:
                optimizer.zero_grad(set_to_none=True)
            with torch.set_grad_enabled(training):
                logits = model(inputs)
                loss = criterion(logits, targets)
                if training:
                    loss.backward()
                    optimizer.step()
            loss_sum += loss.item() * targets.size(0)
            correct += (logits.argmax(1) == targets).sum().item()
            total += targets.size(0)
        return {"loss": loss_sum / total, "accuracy": correct / total}

    for number in range(config["epochs"]):
        train_metrics = epoch(loaders["train"], True)
        validation_metrics = epoch(loaders["validation"], False)
        history.append({"epoch": number + 1, "train": train_metrics, "validation": validation_metrics})

    model.eval()
    truth, predicted = [], []
    with torch.no_grad():
        for inputs, targets in loaders["test"]:
            outputs = model(inputs.to(device)).argmax(1).cpu().tolist()
            truth.extend(class_labels[index] for index in targets.tolist())
            predicted.extend(class_labels[index] for index in outputs)
    report = classification_metrics(class_labels, truth, predicted)
    digest = reproducibility_digest(config, list(manifest_dir.glob("*.csv")))
    provenance = [
        {
            "dataset_id": dataset_id,
            "dataset_name": registry[dataset_id]["dataset_name"],
            "original_source_url": registry[dataset_id]["original_source_url"],
            "dataset_version": registry[dataset_id]["dataset_version"],
            "licence": registry[dataset_id]["licence"],
            "attribution_requirements": registry[dataset_id]["attribution_requirements"],
        }
        for dataset_id in dataset_ids
    ]
    metadata = checkpoint_metadata(config, dataset_ids, digest, config["seed"], provenance)
    metadata["pytorch_version"] = torch.__version__
    metadata["torchvision_version"] = __import__("torchvision").__version__
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    torch.save({"state_dict": model.cpu().state_dict(), "metadata": metadata}, output_dir / "model.pt")
    (output_dir / "training_history.json").write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    (output_dir / "checkpoint_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    write_evaluation_report(report, output_dir / "evaluation_report.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--manifests", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=Path(__file__).with_name("dataset_sources.csv"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run_training(args.config, args.manifests, args.dataset_root, args.output, args.registry)


if __name__ == "__main__":
    main()
