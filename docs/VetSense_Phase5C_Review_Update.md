# VetSense Phase 5C review update

**Date:** 1 January 2027  
**Scope:** Review and hardening of the existing Android CameraX/offline photo prototype. This update does not add network sync, a server contribution API, AI inference, or model training.

## Changes made in this review

1. **Consent choices now persist before capture.** Saving the permissions dialog writes separate case-scoped events for case processing, photo upload, and future AI training. The latest saved choices are restored when the camera screen is reopened. Dismissing the dialog cancels unsaved edits.
2. **Each accepted photo records its own upload/training snapshot.** A later server can distinguish case-level permission from the permission in force for a particular image. Training permission remains separate from case processing and upload permission.
3. **Withdrawal records are clearer.** Withdrawing from a photo writes case-level denials so later photos do not inherit the old choices, and photo-level denials for the selected image. These records remain local; no server withdrawal endpoint exists yet.
4. **Abandoned capture cleanup.** A capture can be written to a private file before the farmer accepts it into Room. On the next case-screen start, files with no Room reference are removed only when older than 24 hours. Recent unaccepted files are left alone during the recovery window.
5. **Instrumented test coverage expanded.** Room reopen coverage now checks persistence of separate case/photo consent records. A cleanup test checks that only old unreferenced files are removed.
6. **Documentation corrected.** Android README and Phase 5C documentation now describe the included Gradle wrapper, current consent behavior, cleanup behavior, and remaining verification gates.

## Verification

- Python backend/test suite: **76 tests passed**.
- JavaScript syntax checks: `web/app.js`, `web/local-cases.js`, and `web/service-worker.js` passed with Node.
- Python syntax checks: passed for the main backend modules.
- Android Gradle tests/build: **not run for this review update**. This execution environment could not resolve `services.gradle.org` to download the Gradle 8.13 distribution, and it does not have the Android SDK configured. The earlier local WSL build reported by the project owner was successful before these latest Kotlin changes; it does not verify this updated revision.
- Physical camera and emulator tests: not run. A real Android device is still required to verify camera behavior.

The Python suite emits pre-existing SQLite connection `ResourceWarning` messages, but all 76 tests pass.

## Still intentionally not implemented

- Android WorkManager upload/sync and an authenticated multiple-photo API.
- Server-side consent, withdrawal, retention/deletion, photo review, and training-eligibility enforcement.
- Veterinary reviewer authentication and audit service.
- Any disease-detection model, SLM, or model training.

Do not expose the existing prototype server publicly. Do not treat locally recorded consent or a farmer-reported symptom as a server-verified or veterinarian-confirmed record.
