# VetSense source registries

The project keeps veterinary evidence sources and image-training sources in
separate registries because they serve different purposes.

- `knowledge_sources.csv` records places to discover veterinary evidence. The
  `sources` table in SQLite stores this metadata for later content work.
- `../training/dataset_sources.csv` records image datasets and their use
  restrictions for training preparation.

An entry in either registry is not itself approved veterinary content. Adding
or reviewing source metadata does not approve a lesson or change Phase 1
review rules. Content still has to pass the existing veterinarian review and
version workflow before it can appear in `approved_knowledge`.

Registry review status describes metadata and access checks only. It does not
mean the underlying clinical content, image labels, or annotations have been
veterinarian-validated. Review individual items and licences before retrieval,
redistribution, or training use.

Both registries keep access, internal research, ML training, validation/testing,
commercial use of trained models, redistribution of original materials, and
distribution of trained weights as separate permission fields. The dataset
registry also records a preliminary A–E use class and an operational training
gate. See `../training/data_use_policy.md` for definitions and legal-review
limits. These classifications are provisional evidence tracking, not legal
advice or permission.
