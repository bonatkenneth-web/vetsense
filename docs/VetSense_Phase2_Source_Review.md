# VetSense Phase 2 source review

Review date: 2026-12-31. This is a source-metadata and rights review, not a
veterinary validation of any article or dataset label.

## Veterinary evidence leads

The separate registry at `registries/knowledge_sources.csv` covers WOAH, FAO,
MSD Veterinary Manual, PubMed, Google Scholar, ScienceDirect, NVRI, ABU,
University of Ibadan, University of Nigeria Nsukka, and the Federal Ministry
of Livestock Development / ARIS lead.

Access and reuse require item-level checking. WOAH places limits on reuse and
retrieval-system storage; FAO permissions vary by item and use; MSD requires a
permission check for reuse; PubMed is a citation index and publisher rights
govern linked full text; ScienceDirect rights vary by article; Google Scholar
is discovery only. The reviewed Nigerian institutional and government pages
did not establish a blanket reuse licence or open case-level surveillance
access. The registry does not copy their veterinary content into VetSense or
approve any lesson.

## Image dataset candidates

| Candidate | Repository metadata reviewed | Rights / status | Image type and limitations |
|---|---|---|---|
| [Mendeley Nigeria poultry droppings v1](https://data.mendeley.com/datasets/8pnbzpt2k9/1) | Record reports 14,618 100×100 JPEGs, broiler/layer, healthy/non-healthy folders, and animal-scientist quality checking. | CC BY 4.0 is listed. Attribute named authors and dataset; dataset files and per-image group identifiers were not inspected. Blocked pending file and group audit. | Droppings only. Source labels are not confirmed disease diagnoses and must not be mixed with whole-body or lesion photos. |
| [Zenodo poultry fecal v3 PCR](https://zenodo.org/records/5801834) | Record reports 1,255 images, four categories, PCR-associated labels, Tanzania collection. | CC BY 4.0 listed; files and image-to-sample mapping not audited. Blocked. | Droppings only; PCR-associated dataset labels do not mean an ordinary photo confirms disease. |
| [Zenodo poultry fecal v2](https://zenodo.org/records/4628934) | Record reports 6,812 images and separate YOLO/JSON archives. | CC BY 4.0 listed; annotation target semantics and files not audited. Blocked. | Droppings only. Do not treat the uninspected annotation archive as lesion boxes. |
| [Kaggle Chicken Disease Image Classification](https://www.kaggle.com/datasets/allandclive/chicken-disease-1) | Owner page metadata was not readable in this review; counts and labels found elsewhere are secondary reports only. | Licence unknown; blocked. | Image type, labels, source chain, and files unverified. |
| [Roboflow PoultryDisease](https://universe.roboflow.com/poultrydisease/poultrydisease) | Project page reports 7,455 images, four labels, and object-detection task. | Page displays CC BY 4.0 while also describing academic/non-commercial use and original-author rights. Conflict; upstream Kaggle rights unresolved; blocked. | Claimed detection data; boxes and provenance not inspected. |
| [Evet-Africa Hugging Face poultry dataset](https://huggingface.co/datasets/Evet-Africa/poultry-disease-dataset) | Dataset card reports about 406 images and 26 YOLO clinical-sign/lesion classes; viewer preview failed. | AGPL-3.0 shown, but coverage of image assets and upstream permissions unclear; blocked. | Lesion/clinical-sign photos, not whole-body classification by default. Class IDs in the registry are placeholders and must not be interpreted. |

The dataset registry is `training/dataset_sources.csv`. No dataset archive was
downloaded, so **zero images were obtained or file-audited**. The generated
Mendeley registry report records page metadata and explicitly marks file-level
integrity, actual class counts, duplicates, attribution notices, labels, and
grouping as unaudited. No real train/validation/test manifests exist.

Use rights are recorded independently for access/download, internal research,
ML training, validation/testing, commercial use of trained models,
redistribution of original material, and distribution of trained weights. The
three CC BY 4.0 records are provisionally class B with attribution and other
conditions; their weight-distribution and image-level authority still need
review. Kaggle, Roboflow, and Evet-Africa are class E until rights gaps are
resolved. Class does not clear a dataset for manifests. See
[`training/data_use_policy.md`](../training/data_use_policy.md) for the
jurisdiction notes and class definitions.

## Model and compute planning

Torchvision documents MobileNetV3 and EfficientNet model families. These are
future lightweight classification candidates only; pretrained-weight terms
must be checked before use. Colab free GPU availability is variable and not
guaranteed. Ultralytics YOLO has AGPL-3.0 and Enterprise terms, so the intended
deployment model must be resolved before choosing it. See
[`training/model_integration_plan.md`](../training/model_integration_plan.md).

## Sources consulted

- [WOAH terms](https://www.woah.org/en/terms-and-conditions/)
- [FAO publication permissions](https://www.fao.org/publications/about-fao-publishing/permissions/en)
- [MSD permissions](https://www.msdvetmanual.com/content/permissions)
- [PubMed help](https://pubmed.ncbi.nlm.nih.gov/help/)
- [Elsevier text and data mining policy](https://www.elsevier.com/about/policies-and-standards/text-and-data-mining)
- [NVRI](https://nvri.gov.ng/), [ABU Faculty of Veterinary Medicine](https://veterinarymedicine.abu.edu.ng/), [University of Ibadan Veterinary Medicine](https://vet.ui.edu.ng/), [UNN Faculty of Veterinary Medicine](https://vetmed.unn.edu.ng/), and [FMLD Nigerian PPR strategy / ARIS reference](https://fmld.gov.ng/media/documents/National_Strategy_for_the_Control_of_PPR_Stategy_in_Nigeria_2017.pdf)
- [Torchvision model catalogue](https://docs.pytorch.org/vision/stable/models.html), [Colab FAQ](https://research.google.com/colaboratory/faq.html), and [Ultralytics licensing](https://www.ultralytics.com/license)
