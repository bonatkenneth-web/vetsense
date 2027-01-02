# VetSense Phase 5E — Assigned-case reviewer dashboard foundation

**Status:** IN PROGRESS  
**Date:** 2 January 2027

## Implemented

- Added a small browser reviewer page at `/reviewer`, served only when the backend is started with its TLS certificate and key.
- Added bearer-authenticated routes to list assigned legacy cases, read an assigned case photograph, read append-only review history and submit a structured review.
- Dashboard uses the existing service authorization checks: only the assigned active veterinarian can read or review a case; administrator assignment and revocation are still performed locally.
- Added local CLI commands to assign a legacy case to a veterinarian and revoke an assignment.
- Added separate additive assignment and append-only review tables for synchronized UUID contribution cases; legacy integer case review records remain unchanged.
- Added administrator CLI assignment/revocation for contribution cases and reviewer API support for case lists, consent-filtered photo lists, private photo reads, review history, and review submission/correction.
- Contribution case and review access stops for veterinarians when current case-processing consent is withdrawn. A photo is omitted and unreadable after its current `photo_upload`/veterinary-sharing consent is withdrawn. Future AI-training consent is not consulted for veterinary review access.
- The dashboard can inspect each currently shareable photograph attached to an assigned contribution case.
- Review submissions distinguish veterinarian-confirmed, corrected, inconclusive and rejected decisions, require visible findings and uncertainty, and link corrections to prior review IDs.
- Added a restrictive page content-security policy, no-referrer behavior, no-store photo/API responses, and keeps bearer tokens only in page memory (not localStorage).
- Added a separate TLS-gated administrator page and read-only API for searching case references/farmer-reported text, filtering assignment and review state, and paginating summaries. It is administrator-only and does not return case photographs or full metadata.
- Added an operations runbook for account provisioning, assignment/revocation, TLS requirements, private storage, backup expectations and explicit pilot gates.
- Fixed `/api/v1/login` so credential login does not require a bearer token; the other contribution routes continue to require an authenticated bearer session.

## Verification

- `python3 -m py_compile app.py reviewer_admin.py`: passed.
- Reviewer/authentication, migration, contribution-sync, and dashboard-focused tests: 17 passed for the contribution-review milestone; admin search/pagination and dashboard-focused follow-up: 11 passed.
- `node --check web/reviewer.js`: passed.
- `node --check web/review-admin.js`: passed.
- `python3 reviewer_admin.py --help`: passed; assignment/revocation commands are listed.
- In-process request-handler journey passed: farmer login and case/photo submission, administrator search, veterinarian list/photo/review, photo and case consent withdrawal, and assignment revocation. This invokes the handler methods without opening a network socket.
- Full Python suite: 98 tests ran; 95 passed and 3 errored before route execution because loopback socket creation is denied. Errors: `test_legacy_submit_endpoint_remains_available_for_existing_clients`, `test_local_app_serves_offline_shell_assets`, and `test_sync_api_acknowledges_duplicate_and_rejects_changed_payload`.
- Python compilation, both dashboard `node --check` calls, and application/admin CLI help checks passed.
- Android command `./gradlew --offline --no-daemon :app:testDebugUnitTest :app:assembleDebug` first could not write the default Gradle lock under read-only `/home/soterika/.gradle`. Retrying with `GRADLE_USER_HOME=/tmp/vetsense-gradle-home` failed before project configuration with “Could not determine a usable wildcard IP for this machine.” Android tests/build and APK remain unverified.
- Live HTTP/TLS route integration remains unverified. The environment denies socket creation, and no TLS certificate/key was available.

## Scope boundary

Both legacy `image_observations` cases and synchronized `contribution_cases` can now be assigned and reviewed. Contribution-case photos are private and individually filtered by current veterinary-sharing consent. The separate administrator page searches and paginates summaries and filters assignment/review state; assignments and revocations still use the local CLI. No live HTTP/TLS listener was verified because this environment denies socket creation. No real reviewer accounts or credentials were provisioned, and veterinarian identity/credentials were not independently verified. Deployment/operations documentation exists, but deployment, monitoring and external security review remain.

Next: run the TLS routes in a socket-capable environment; then complete controlled reviewer onboarding and deployment controls.
