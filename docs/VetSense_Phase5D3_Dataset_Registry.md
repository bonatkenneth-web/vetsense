# VetSense Phase 5D.3 — Veterinary image dataset registry

**Status:** IMPLEMENTED; external rights and veterinary review remain pending  
**Date:** 2 January 2027

## Implemented

- Added an image dataset source registry separate from the veterinary knowledge-source registry.
- Added image asset records with origin, private relative path, SHA-256, species, breed/age fields, modality, provenance, case/group identifier, location-use status, source label and review state.
- Added append-only source-rights and asset veterinary-review histories.
- Added per-asset, per-purpose consent history. Farmer contributions are owned by the authenticated farmer; future training permission is independently recorded and defaults to no event/denied.
- Added repeatable import of `training/dataset_sources.csv`. Re-import updates descriptive source metadata but preserves all operational rights decisions. New rows start unreviewed; the current six candidates remain blocked from use.
- Added strict source-rights decisions requiring an authenticated administrator or dataset reviewer, evidence reference, notes and explicit access, training, validation, commercial-use, original-material redistribution and trained-weights distribution permissions. Clearance is rejected while legal review or licence conditions remain outstanding.
- Added a current-state eligibility report. It checks rights, required permissions, legal review, condition completion, file containment and existence, SHA-256, grouping/provenance, species/modality, quality, veterinarian review, and latest future-training consent for farmer contributions. Reports are evaluated on demand; no training export or job is started.
- Added database append-only protections for rights, consent and asset-review history.

## Verification

- `python3 -m unittest tests.test_dataset_registry -v`: 6 passed using synthetic temporary records and files.
- Full Python suite: 89 tests discovered; 86 passed; 3 HTTP tests errored before request execution because this environment denies loopback socket creation. These are not counted as passed.
- Applied the complete additive schema to a temporary copy of `data/vetsense.db`: integrity check `ok`, zero foreign-key errors, and existing database untouched.
- No external image datasets were downloaded or imported. No source was cleared, no real farmer contribution or reviewer account was created, and no AI model was trained.
- Android build/instrumented testing remains blocked at Gradle startup by its wildcard-IP detection error; no APK was produced. Physical camera testing remains pending.

## Boundaries and remaining work

This is a SQLite service foundation, not an HTTP API or dashboard. Roles are authenticated locally, but no remote identity proof, HTTPS deployment or reviewer onboarding has occurred. Dataset candidates need asset/file-level provenance, licence and label checks by appropriate reviewers. No dataset is established as suitable for model training or clinical use. Training remains prohibited and was not attempted.

Next: finish 5D.4 by adding an authenticated HTTPS adapter and Android durable outbox/WorkManager contract. Local ownership, consent and idempotent-storage primitives now exist, but the existing browser sync remains its separate legacy path. Then continue 5E.
