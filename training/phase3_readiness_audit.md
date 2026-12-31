# VetSense Phase 3 dataset readiness audit

Reviewed from the existing source registry and its recorded source notes on
2026-12-31. No dataset was downloaded or inspected locally. All six sources
remain excluded from training and manifest generation. Counts, duplicate and
near-duplicate rates, label quality, annotation correspondence, and independent
farm/animal/case counts therefore remain unverified for every source.

| Dataset | Source and recorded rights | Coverage / labels | Readiness and decision |
|---|---|---|---|
| `mendeley_poultry_droppings_v1` | Mendeley Data, record 8pnbzpt2k9/1. CC BY 4.0 is listed; access, ML training, validation, and commercial model-use are conditional. Weight distribution is unclear; legal review is required. | Chicken broiler/layer droppings; `healthy`, `non-healthy`, repository labels only. No boxes. | Class B, operationally blocked. Reported 14,618 images are 100x100 JPEGs, but files and attribution chain are not inspected. No per-image farm/animal/case groups. Classification only; not suitable for lesion detection. |
| `zenodo_poultry_fecal_2021_v3_pcr` | Zenodo record 5801834. CC BY 4.0 listed; use is conditional, weight distribution unclear, legal review required. | Chicken droppings; healthy, Coccidiosis, Salmonella, Newcastle disease labels described as PCR-associated. No boxes reported. | Class B, operationally blocked. File-to-sample label mapping, image content, attribution, and independent groups are not audited. Classification only; droppings do not represent body or lesion photographs. |
| `zenodo_poultry_fecal_2021_v2` | Zenodo record 4628934. CC BY 4.0 listed; use is conditional, weight distribution unclear, legal review required. | Chicken droppings; `healthy`, `cocci`, `salmo`, `ncd` repository folder labels. Separate YOLO/JSON archives are listed, target meaning unverified. | Class B, operationally blocked. Reported archive size is 11.3 GB; archive contents and annotations are not inspected. Do not treat the listed YOLO archive as lesion boxes. No group provenance checked. |
| `kaggle_allandclive_chicken_disease_1` | Kaggle owner page; exact licence and underlying image permissions not verified. Access, training, testing, commercial use, and weights are unclear. | Chicken; third-party reports mention healthy, Coccidiosis, Salmonella, Newcastle, not verified from owner materials. | Class E, blocked. Reported 8,067 images are secondary-source metadata only. No files, labels, image quality, provenance, or groups audited. |
| `roboflow_poultrydisease_v1` | Roboflow Universe project. CC BY 4.0 display conflicts with non-commercial and original-author-rights language; upstream Kaggle rights unresolved. | Healthy, Coccidiosis, New Castle, Salmonella project classes; detection task reported. | Class E, blocked. Reported 7,455 images and annotations are uninspected. Source chain, actual box quality, class mapping, and farm/animal/case groups unknown. No commercial training or weight distribution clearance. |
| `evet_africa_poultry_disease_hf` | Hugging Face dataset card displays AGPL-3.0, but scope over images and upstream rights are unclear. Commercial model use and weight distribution unclear. | Poultry; 26 generic class IDs; card describes YOLO annotations and lesion/clinical-sign categories including Newcastle, Coccidiosis, Fowlpox. | Class E, blocked. About 406 images reported, not verified. Class meanings, source images, boxes, split metadata, and independent groups are not inspected. Generic class IDs are placeholders, not usable labels. |

## Readiness conclusions

- **Original source and provenance:** registry URLs are recorded for all six;
  underlying image rights are unresolved for Kaggle, Roboflow, and Evet-Africa.
- **Training and commercial permission:** none is operationally cleared. The
  three CC BY candidates have conditional terms and unresolved weight/legal
  questions. No candidate currently satisfies the application gate.
- **Species and disease coverage:** registry descriptions are preliminary.
  Three sources contain droppings imagery; they cannot be substituted for
  whole-body or lesion photographs. The other three are not file-verified.
- **Image quality, quantity, and labels:** reported counts are repository
  metadata and not independently confirmed. No local quality, label, or class
  balance audit exists.
- **Duplicates and independence:** no exact or near-duplicate scan was run.
  No trusted per-image farm, animal, or case map is available; leakage-safe
  splits cannot be made for these sources yet.
- **Detection annotations:** only Roboflow and Evet-Africa are described as
  detection sources, and both are blocked. Annotation files, class mappings,
  missing/orphan files, and box accuracy were not inspected.

No dataset should be downloaded or moved into a training run until source
permissions, intended commercial use, asset provenance, and the applicable
rights for local/hosted processing and weights are reviewed. After permission,
run the existing local-only audit, confirm image/label contents, and build a
trusted group map. Only then may a reviewer update the registry clearance
fields. This document records no clinical validation or model performance.
