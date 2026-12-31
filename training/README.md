# VetSense dataset preparation and audit

This folder contains dataset metadata and preparation tools only. It does not
contain downloaded images, redistribute datasets, train models, or imply that
an image label is a veterinary diagnosis.

## Source registry

`dataset_sources.csv` is separate from the veterinary evidence registry in
`../registries/knowledge_sources.csv`. It records six candidate image sources.
Every current candidate is blocked from training/manifests. Do not download or
use blocked sources until rights and label/file checks are documented.
The per-source rights columns distinguish access, research, ML training,
validation/testing, commercial model use, source-material redistribution, and
trained-weight distribution. See [data use policy](data_use_policy.md) for
the A–E classes and legal-review rules. A dataset may have a provisional legal
class while remaining operationally blocked for file, provenance, or split
checks.

The Mendeley Nigerian poultry droppings record is kept separately as
`image_type=droppings`. Do not place its images in whole-body or lesion-photo
collections. Its repository page lists CC BY 4.0, but this project has not
downloaded or independently inspected the files. Keep it blocked until file
contents, attribution, and farm/animal/case group metadata are checked.

The source labels `healthy` and `non-healthy` are only the dataset's labels.
They must not be described as confirmed disease diagnoses.
Its registry entry supports classification only: the repository describes
health-status folders, not lesion-location boxes. The pipeline rejects using
this source in object-detection mode.

## Folder expectations

Classification data uses one class folder under the dataset root:

```text
some_dataset/
  healthy/
    image_a.jpg
  non-healthy/
    image_b.jpg
```

Object detection data uses images and YOLO text annotations in parallel trees:

```text
lesion_dataset/
  images/
    case_a/photo.jpg
  labels/
    case_a/photo.txt
```

Every file in `group_map.csv` must have a real `group_id` representing the
highest available shared farm, animal, or case identity. Do not make up IDs.
All images and annotations for a group stay in one split. Byte-identical images
are tied into the same split even if their supplied group IDs differ.

## Commands

Audit an available dataset (this inspects local files only):

```bash
python3 training/dataset_pipeline.py audit \
  --dataset-id mendeley_poultry_droppings_v1 \
  --dataset-root /path/to/local/droppings \
  --modality classification \
  --output training/audits/mendeley_poultry_droppings_v1
```

Create grouped train, validation, and test manifests only after the registry
record is changed to `training_eligibility=cleared` by a reviewed audit and a
complete group map is prepared. The command refuses every currently blocked
candidate:

```bash
python3 training/dataset_pipeline.py split \
  --dataset-id mendeley_poultry_droppings_v1 \
  --dataset-root /path/to/local/droppings \
  --modality classification \
  --group-map /path/to/group_map.csv \
  --output training/manifests/mendeley_poultry_droppings_v1
```

For object detection, use `--modality detection` and provide `--labels-root`.
YOLO rows must contain `class_id x_center y_center width height`, with
normalised box values in the 0–1 range. Source registry labels define class ID
order. No model training command is provided.

Audit creates JSON and Markdown reports. Split creates one CSV per split and
modality. Missing labels, unreadable files, unclear licensing, incomplete
verification, missing group IDs, and class imbalance are reported. Splitting
fails if the registry is blocked, sample group identity is incomplete, or
there are fewer than three independent groups.

## Current source status

No dataset files are present in this repository. Therefore no real-image
integrity, duplicate, class-count, annotation, or group-leakage audit has been
completed, and no real manifests have been generated. The current Mendeley
report is based on repository metadata only. Review the source review and
candidate audits before acquiring or preparing data. No training command is
included.
