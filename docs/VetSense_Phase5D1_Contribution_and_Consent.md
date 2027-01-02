# Phase 5D.1 — Farmer image contribution and consent

**Status:** IMPLEMENTED; Android build and emulator/device tests NOT VERIFIED in this environment  
**Updated:** 2 January 2027

## Implemented foundation

- Added a Room-backed saved-case home screen with explicit new-case and reopen-case actions. Existing cases are retained and ordered by last update.
- Kept multiple photographs associated with one case. Original JPEGs stay under app-private `filesDir/case-photos/<case-id>/`; Room contains metadata and relative paths.
- Saved capture time, dimensions, size, SHA-256, poultry species/type/age slots, farmer-observed symptoms, provenance, quality state, local sync state, review state and training eligibility.
- Cleared GPS coordinates and related GPS EXIF fields (including destination coordinates, direction, track, positioning error and processing method) before calculating SHA-256. Device make/model, timestamps and free-text image description/comment metadata are also removed. Orientation needed for display remains.
- Retain accepted photo rows/files during retakes. Accepted-photo removal requires a confirmation dialog. Unreferenced capture files are considered for cleanup only after a 24-hour safety window.
- Keep case-processing, photo-upload and future-AI-training decisions independent. Training remains unchecked on first use. Case recording/photo saving does not depend on granting training consent.
- Store timestamped, versioned case consent events; store upload and training snapshots for every accepted photo. Negative decisions are stored as events, not translated into permissions. Withdrawal appends denials while retaining earlier grant history.
- Display saved photos as “On this phone · Not uploaded” in the current local-only state. Review labels remain explicitly not submitted/not reviewed; no server acknowledgement or veterinarian review is fabricated.
- Room migrations remain additive through version 4; no migration was needed for the saved-case list or display update. Destructive fallback remains disabled.

## Verification performed

- Repository and project docs/source/tests were inspected before code changes. No database was modified.
- Existing Python suite executed: 76 tests discovered; 73 passed and 3 HTTP tests errored before their request assertions because socket creation is denied by the execution environment (`PermissionError: Operation not permitted` while binding loopback). These are environment-limited, not reported as passing.
- Android Gradle test/build attempted using cached Gradle/dependencies from a writable temporary Gradle home. Gradle failed at startup with “Could not determine a usable wildcard IP for this machine”; no compilation or tests ran.
- JDK 17, Android SDK 36 and the cached Gradle 8.13 distribution are present. No emulator/device was identified or used.
- Created `vetsense-phase5d1.zip` and ran `unzip -t`; archive integrity passed. The archive excludes the local SQLite database/backups and build/cache output.
- No APK can be reported as built until Gradle can start and the project compiles.

## Remaining limits and handoff

- Case/photo sync is not implemented. The Python browser endpoint remains a distinct one-photo API; Android photos are local and remain unsent.
- Server-side consent enforcement, withdrawal propagation, authentication, veterinary review, role controls and private remote storage belong to later phases.
- Consent wording/policy version `camera-consent-prototype-v1` is a development notice, not legal approval. Obtain qualified Nigerian privacy/legal and veterinary review before a farmer pilot.
- Run `cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug`, then `./gradlew :app:connectedDebugAndroidTest` in an environment where Gradle can create local sockets and use a configured emulator/device. Review compilation output and fix any errors before marking 5D.1 TESTED.
- A physical device still needs camera, retake, multi-photo, restart, private-file and offline acceptance testing.
