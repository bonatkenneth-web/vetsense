# VetSense Phase 4: AI and veterinary knowledge integration

## Current state

Phase 4 connects the existing case submission and approved-knowledge paths
through a modular analysis service. The service accepts a submitted image,
species and poultry type, retrieved approved content, and an optional vision
adapter. No vision adapter is connected in the local app today, so submitted
cases continue to say analysis is unavailable and never invent a finding.

## Component flow

1. The upload module checks JPEG/PNG integrity and stores the image under a
   generated private filename.
2. The quality module checks the supported file and basic pixel dimensions.
   Images with an edge below 256 pixels or an aspect ratio above 4:1 are
   flagged for retake by prototype heuristics. Blur, lighting,
   occlusion, and whether the target area is visible are not measured, so a
   usable result means only that basic technical checks passed.
3. Case submission validates consent and case fields, retrieves content
   through approved knowledge search, and preserves registered source links.
4. The analysis service builds one result structure and calls an optional
   vision adapter. Poor-detail and unsupported files do not reach the model.
   An adapter can identify unsupported-input failures and return possible
   visual findings, model identity, and uncertainty.
5. The local app displays quality status, possible findings, limitations, next
   steps, and approved learning material. Model scores are described as
   uncalibrated visual-pattern scores, never disease probabilities.
6. SQLite stores the case and image references, image-quality state, model
   name/version, and serialized analysis result. Image bytes remain in the
   private upload directory; no schema change was required.

## Result contract

The JSON result includes a case reference, species, poultry type, image-quality
status and checks, model name/version when supplied, possible visual findings,
per-finding confidence scores and uncertainty, approved knowledge and source
references, limitations, recommended next steps, referral status, and
diagnosis_status=not_confirmed.

Each confidence value is an adapter-provided score for a possible visual
pattern. It is not a disease probability and is not assumed to be calibrated.
Legacy disease fields remain null. Model labels are not veterinarian-confirmed
diagnoses. The service does not create a diagnosis field from model output.

Recommendations from knowledge are taken only from approved content's
seek_vet_guidance field. A registered-veterinarian referral is retained as a
safety next step. The service does not generate medication, dosage, treatment,
or vaccination instructions.

## Model adapter boundary

An adapter implements model_name, model_version, and an analyze method that
receives image_path, species, and poultry_type, then returns an object with:

    supported_input: true
    findings: [{label, confidence, uncertainty}]
    uncertainty: explanatory text
    limitations: [reviewed limitations]

This is an interface only. A future adapter must load a reviewed model,
validate supported species/image type, reject unfamiliar inputs, and return
only reviewed visual categories. Do not attach the Phase 3 classification
trainer or YOLO preparation pipeline as an inference model; neither provides
clinical validation or a connected production adapter.

## Limitations and next steps before live inference

- All Phase 3 datasets are still blocked in the Phase 3 readiness audit.
  Rights, local files, labels, and group-safe splits must be reviewed before
  model training.
- The current image-quality checks do not assess blur, lighting, occlusion, or
  content. Add and validate those checks before relying on image quality to
  authorize model inference.
- No calibrated uncertainty method, out-of-distribution detector, clinical
  validation, or veterinarian-reviewed model output vocabulary exists.
- Approved veterinary content must be reviewed through the existing review
  workflow. Only approved/published content is retrievable.
- Keep veterinarian-confirmed diagnoses in the explicit qualified-veterinarian
  review workflow, separate from model output.
- Test a future adapter with veterinarians and representative independent
  farms before any public or clinical use. Do not claim diagnostic performance.
