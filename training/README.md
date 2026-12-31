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

## Phase 3 model development status

See [the per-source readiness audit](phase3_readiness_audit.md) for the
provenance, recorded rights, label coverage, and unresolved file-level checks
for all six registered candidates.

Classification and object detection remain separate tasks. The registry still
blocks all six candidate datasets, so no current dataset can produce a model
manifest or be used for training. In addition to `training_eligibility`,
manifest creation now requires recorded access, ML training, validation/testing,
and commercial model-use permission, a class A or B decision, and completed
legal review. Conditions must be resolved and recorded by the project reviewer;
changing only the eligibility field is insufficient.

`classification.py` provides validated JSON configuration, manifest checks,
reproducibility digests, preprocessing specifications, classification metrics
(including confusion matrix, precision, recall and F1), evaluation report
writing, and checkpoint metadata. `train_classification.py` is a separate,
explicit PyTorch/Torchvision training entry point. It checks registry
permissions again before training, uses grouped train/validation/test
manifests, applies augmentation to training images only, handles class
imbalance, and writes checkpoint metadata, training history and a test report.
It was not run during Phase 3. Start from
`classification_config.example.json` after a reviewed dataset is cleared.
Original labels must be configured exactly as reviewed; for example,
`healthy`/`non-healthy` remain source labels and are not diagnoses. Use the
existing grouped split output. Keep all images from a farm, animal, or case in
one split. The Torchvision runner resizes and normalizes consistently for
evaluation, with random horizontal flips and mild color jitter only on the
training split. It does not augment validation or test images. Use a weighted
sampler or class weights when the training split is imbalanced, and report
per-class metrics.

The detection configuration example is separate and deliberately does not
select a training framework. YOLO annotations must be real and audited. The
dataset audit checks image/annotation matching, class IDs, normalized boxes,
missing annotations, and orphan annotation files. It never creates boxes from
classification labels. Review the separate framework licence before choosing
one. Detection training has not been started; no detection trainer is supplied.

The audit and evaluation helpers work with Python 3.10 and SQLite 3.37 using
the standard library. The classification trainer additionally requires
PyTorch, Torchvision and Pillow. Install versions compatible with the chosen
Python 3.10 CPU/GPU runtime, and record exact versions in the run environment;
they are intentionally not installed by this project. Run only after the
registry and all three manifests are cleared:

```bash
python3 training/train_classification.py \
  --config training/classification_config.example.json \
  --manifests /path/to/cleared/classification/manifests \
  --dataset-root /path/to/cleared/classification/images \
  --output /path/to/private/model-output
```

For Google Colab, select a free GPU runtime when offered, place only
permission-cleared images and manifests in that runtime, install the reviewed
Python 3.10-compatible PyTorch/Torchvision/Pillow versions, and run the same
command with the runtime's paths. GPU access and free runtime availability are
not guaranteed. Pretrained Torchvision weights also require a separate terms
review before `pretrained` is enabled. No training run was started in Phase 3,
and no model weights, accuracy claims, or clinical validation results exist.

The existing SQLite schema stores image observation references and model
version fields; it does not store training datasets or weights. Phase 3 does
not change the schema. Any future app integration must show possible findings,
uncertainty, image-quality limitations, and veterinary escalation. Unsupported
or unfamiliar inputs must be rejected or marked uncertain. Keep model outputs
separate from veterinarian-confirmed diagnoses.
