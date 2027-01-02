# VetSense Phase 5C — Camera and image contribution foundation

**Status:** Local Android foundation implemented; server contribution workflow not implemented.
**Date:** 31 December 2026

## What exists

The repository keeps its Python standard-library HTTP server, server SQLite database, and browser IndexedDB offline workflow. The browser sync endpoint is `POST /api/sync`; it creates or acknowledges one case with one optional image and uses a client case ID plus payload fingerprint for idempotency. The legacy `/submit` route remains a browser form path. The existing database `image_observations` row has processing and retention consent flags, but it has no distinct training-consent record, child-photo table, farmer photo review history, or per-photo upload API. The existing server is a local prototype without production authentication/TLS and must not be exposed publicly.

The Android camera prototype is an independent Kotlin/Compose application. Camera capture, brightness/blur guidance, private photo files, and Room metadata are local Android functions and do not need internet. Android does not yet call the Python server.

## Local Android data

- A Room `local_cases` record stores a device case ID, poultry species, optional type/age, farmer observations, and timestamps.
- A `case_photos` row stores the local relative file path, capture time, dimensions, byte count, SHA-256, quality status, source/provenance, separate sync state, review status, and dataset eligibility. Image bytes stay in app-private files, not Room.
- Camera captures have GPS EXIF tags removed before the digest is calculated. The original JPEG is otherwise retained; orientation is read and applied to previews/dimension reporting.
- `photo_consent_records` stores separate case-processing, photo-upload, and future-training choices, policy version, and timestamp. Training and upload are unchecked initially. Saving the permissions dialog writes case-scoped choices; each accepted photo stores a photo-scoped snapshot of upload and training choices. The choices reload after app restart. Withdrawing from a photo appends case-level denials (so later photos do not inherit old permission) and photo-level denials for the selected photo. Server propagation is not implemented.
- An interrupted capture can leave a file that was never accepted into Room. On the next case-screen start, the app removes only unreferenced capture files older than 24 hours; newer files are left in place as a recovery safety window.
- `photo_review_history` is a local snapshot table for server-sourced review events. Its fields include a server event ID, reviewer references, decision status, reason, veterinarian-authored label category/code, and timestamp. Categories can represent healthy, veterinarian-confirmed, corrected, unknown/inconclusive, or rejected records. The farmer-facing camera does not create veterinarian review events or advance review status.
- Initial photo state is local-only, not submitted, and not reviewed. Only a future authorized server workflow can record `Received`, `Awaiting veterinary review`, `Under review`, `Veterinarian verified`, `Approved for training`, or `Excluded from training`.
- Room migrations `1 -> 2 -> 3 -> 4` add image contribution fields and consent/review tables, the local case table, and nullable veterinarian-authored label fields. All migrations are additive and registered explicitly. No destructive fallback is configured.

## Consent and use boundaries

Submitting a case does not grant permission to use an image for AI training. The camera screen exposes separate, initially unchecked choices for case processing, photo upload, and future AI training. The farmer must explicitly save choices; dismissing the dialog cancels unsaved edits. Case-level choices persist locally with policy version `camera-consent-prototype-v1`, and accepted photos receive their own upload/training consent snapshots. This is a development marker, not a reviewed legal notice. This prototype makes no upload, analysis, training, or veterinarian-review claim.

The Nigeria Data Protection Act, 2023 establishes rights and obligations for personal-data processing, including withdrawal of consent where consent is the applicable basis. Before a farmer pilot, VetSense needs a qualified Nigerian privacy review of its lawful bases, notice wording, retention/deletion policy, withdrawal handling, access controls, and whether farm/location/image context can identify a person. See the [Nigeria Data Protection Act, 2023, published by the NDPC](https://ndpc.gov.ng/wp-content/uploads/2024/03/Nigeria_Data_Protection_Act_2023.pdf).

## Server work required before contributions can sync

Do not send multiple photos by repeating `/api/sync`: that endpoint is case-idempotent and accepts one image as part of case submission, so repeated photo requests could create case conflicts or duplicate observations. A compatible server addition needs:

1. An authenticated, HTTPS-only, versioned child-photo upload endpoint bound to an already acknowledged case and authorized farmer.
2. A distinct server photo record with unique client photo ID, parent case ID, checksum, dimensions, capture time, source/provenance, consent snapshots, upload state, and safe private storage key.
3. Idempotent photo upload semantics: same photo ID and checksum returns the existing acknowledgement; same ID and changed checksum returns conflict. File write and metadata commit must recover safely from interruption.
4. Separate processing, upload, and model-training consent records with policy versions and withdrawal/deletion propagation. Training consent must never be inferred from case consent.
5. An authenticated veterinary review workflow and append-only audit events. A reviewer must be authorized and identified; labels may be healthy, veterinarian-confirmed, corrected, unknown/inconclusive, or rejected with a reason. Farmer-reported symptoms remain distinct from verified labels.
6. A server-only training eligibility gate. An image is eligible only after explicit training consent, rights/quality checks, and recorded veterinary approval. Nothing in the Android client can mark an image approved for training.
7. Retention/deletion rules, private image access, request/file size limits, MIME/content validation, checksums, and access/audit logging.

Until those pieces and deployment security exist, Android photos remain on the device. There is no WorkManager upload job in this phase; adding a retrying worker without a compatible authenticated API would create unsafe or misleading behavior. The browser Phase 5A sync path is unchanged.

## AI and dataset boundary

This work adds no computer-vision model, disease label, disease probability, language model, or training pipeline. Image quality is a capture-quality signal only. Farmer-reported symptoms are observations and do not become confirmed diagnoses. Future image datasets must be separate from the approved veterinary knowledge database, versioned with provenance and permissions, and built only from explicitly consented, independently reviewed records.

## Verification limits

The Android project includes the Gradle 8.13 wrapper and targets JDK 17 bytecode / Android SDK 36. Build and unit-test commands are in `android/README.md`. A successful APK build and local unit tests do not validate the camera sensor, permission UX, OEM-specific CameraX behavior, or Room migrations on a real installation. Emulator migration tests and physical Android camera/offline tests remain release gates. Server-side contribution sync, reviewer authentication, and training eligibility enforcement remain explicitly out of scope until a secure compatible API is designed and implemented.
