# Poultry vision integration status

Phase 4 now provides the modular integration boundary described in
../docs/VetSense_Phase4_AI_Knowledge_Integration.md. VetSense still has no
connected vision model and does not produce image findings or disease
assessments in its local app today.

## Case flow

1. Store the farmer's case fields and a safe image reference in the existing
   case system. Keep image bytes outside SQLite.
2. Route images using their verified dataset/application image type. Keep
   droppings, whole-body, and lesion/clinical-sign photographs separate.
3. Send only supported, rights-cleared inputs to a future model adapter.
4. Store model output as unverified visual observations or source-label
   categories, with model/version, input image, run time, and review state.
5. Retrieve veterinary references only through the existing
   `approved_knowledge` view and preserve source references.
6. Present model observations, veterinary evidence, and any veterinarian-
   confirmed diagnosis as separate fields. A diagnosis can only be marked
   confirmed through an explicit qualified-veterinarian workflow.

The interface must state when evidence is insufficient and direct farmers to
a registered veterinarian. A model output must not be described as a confirmed
disease, and this project does not use disease probability scores. No treatment
or medication advice is part of this integration contract.

## Data and model boundaries

- Classification and object detection use separate manifests and data
  adapters. Detection requires real, checked annotations; boxes are never
  generated from image-level class labels.
- Preserve the dataset's original labels as source labels and retain licence,
  attribution, dataset version, and group provenance with each sample.
- Split by farm, animal, or case before training. Hash-identical images must
  remain in one split.
- Candidate transfer-learning baselines are Torchvision MobileNetV3-Small and
  EfficientNet-B0. Compare them only after a reviewed audit, using the same
  leakage-safe splits. Verify pretrained-weight terms for the intended use.
- YOLO-compatible manifests are prepared separately. No detection framework
  is selected: Ultralytics licensing has an AGPL-3.0/Enterprise distinction
  that must be assessed for the eventual distribution model.
- A free Colab runtime may be considered if available, but GPU access and
  runtime are not guaranteed. The 4 GB laptop should not be used for local
  model training.

No PyTorch, YOLO package, GPU runtime, or external API has been installed or
connected. Training remains blocked until source rights, file/label integrity,
veterinary label meaning, and group-safe splits are reviewed and approved.
