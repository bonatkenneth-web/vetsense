# VetSense master development roadmap

**Baseline inspected:** 2 January 2027  
**Scope:** Continue the existing Python/SQLite/browser prototype and separate Kotlin/Compose/CameraX Android app. This roadmap records implementation evidence, not clinical or production approval.

## Architecture and current baseline

- Python standard-library HTTP server, SQLite database and browser/PWA live at the repository root. Existing `/api/sync` is a one-case/one-optional-photo browser path with client-case idempotency. It has no accounts, remote authentication, role controls, TLS deployment, photo contribution API, or veterinary review API.
- Android is a standalone Kotlin/Compose application under `android/`. It uses CameraX, Room, app-private photo files, SHA-256, EXIF cleanup, local consent events and additive Room migrations through version 4. It does not currently contact the Python server.
- `db/schema.sql` is the server database schema. `migrate.py` backs up before additive changes and checks integrity. Do not edit or replace a database file as part of these phases.
- Existing source and documentation explicitly prohibit diagnosis claims, disease probability claims, medication/dose/treatment/vaccination recommendations, unreviewed knowledge retrieval, and unsupported claims about image findings.
- Dataset source leads exist, but dataset file-level rights, contents, labels and grouping remain unaudited. No model training is cleared by the current evidence.
- The working directory has an empty `.git` directory without usable Git metadata; Git status is unavailable. No commit or push is planned.

## Phase plan and acceptance gates

| Phase | Dependencies | Acceptance criteria | Baseline status |
| --- | --- | --- | --- |
| 5D.1 Farmer image contribution and consent | Existing Room/CameraX foundation | Multiple private photos per durable case; sanitized EXIF; checksums; independent versioned consent history and withdrawal; restart-safe case/photo browsing; honest local/sync state; safe migrations; automated checks | IMPLEMENTED — saved-case/new-case flow, local status display, broader GPS EXIF clearing and regression test source added; Android build/tests could not start because the sandbox denies socket/IP setup |
| 5D.2 Veterinarian verification | 5D.1; trusted reviewer identities and access controls | Authenticated reviewer workflow; append-only findings and corrections; farmer suspicion distinct from veterinarian-confirmed labels; inconclusive/rejected decisions; audit records | IN PROGRESS — local role/session/review services, assignment checks, append-only events, TLS-gated legacy-case routes and assigned-case reviewer page implemented. No reviewer identity provisioning or veterinary validation; routes are not end-to-end tested. |
| 5D.3 Veterinary dataset registry | 5D.2; source/rights review | Separate knowledge-source and image-dataset registries; provenance, rights, label/reviewer status, version, and training gate; no unverified record eligible | IMPLEMENTED — separate SQLite source and asset registry, append-only rights/consent/veterinarian review history, repeatable import that preserves operational rights status, and a fail-closed eligibility report. Six sources remain unreviewed; no files were downloaded or cleared. Six focused tests pass; full-suite HTTP cases remain environment-blocked. |
| 5D.4 Secure synchronisation | 5D.1; server identity/authentication and endpoint contract | Durable outbox; idempotent per-photo API; authenticated, consent-gated private upload; retry/backoff; explicit ack/conflict/failure; withdrawal propagation | IN PROGRESS — authenticated local services and TLS-gated login/case/photo routes exist with independent consent, private image validation, checksums, idempotency, withdrawal and audit. HTTP integration is unverified; Android outbox/WorkManager, retries and end-to-end acknowledgement remain. |
| 5E Backend and veterinary review platform | 5D.2–5D.4; credentials and deployment decisions | Additive SQLite migrations; private farmer records; authentication/roles; cases/photos/consents/reviews/audit; usable reviewer dashboard, search and pagination | IN PROGRESS — legacy and UUID contribution review routes, admin search/pagination, in-process farmer-to-veterinarian request-handler journey, and provisioning/deployment runbooks exist. Full suite: 95 passed, 3 socket-denied HTTP tests errored before request execution. Live HTTP/TLS, real reviewer provisioning, and operational deployment remain. |
| 5F Veterinary knowledge system | Approved sources and qualified veterinary review | Provenance-rich approved entries; lightweight offline retrieval; source citations; explicit uncertainty and safety layer | IN PROGRESS — approved-content search/review foundations exist; breadth and veterinary validation are incomplete |
| 5G Dataset preparation and quality control | 5D.2–5D.3; lawful data and explicit consent | Reproducible validation, hashes, quality/duplicate/label/consent reports, case/farm-grouped splits and provenance | NOT STARTED — trainer/pipeline prototypes and readiness audit exist; datasets remain blocked and no real manifests exist |
| 5H Computer vision AI | 5G gate passed; sufficient licensed consented veterinarian-labelled data | Benchmarked lightweight model, reproducible training, calibrated abstention, leakage-resistant evaluation, mobile export and parity checks | BLOCKED — data rights, files, labels and clinical validation are unavailable |
| 5I Small language model and farmer assistant | 5F; suitable licensed model and device benchmarks | Compact-model assessment; retrieval-grounded answers; simple follow-up questions; safe abstention; device/resource evidence | NOT STARTED — no SLM connected; model licence, device and veterinary review gates remain |
| 5J Integrated offline VetSense AI | 5F, 5H, 5I | End-to-end offline case, image quality, local inference/retrieval, safe output and later acknowledged sync | NOT STARTED — no production inference models or Android/server integration |
| 5K UX and accessibility | Stable 5J contracts; usability input | Clear home/new case/my cases/privacy/sync flows; accessible touch and text; offline-first behavior | IN PROGRESS — saved-case/new-case and photo list/status foundations exist; broader accessibility and user-flow validation remain |
| 5L Security, privacy and reliability | 5D–5E implementation; Nigerian legal advice for policy conclusions | Threat/privacy review; retention and deletion; withdrawal propagation; access controls; migration/recovery review; documented legal questions | IN PROGRESS — local privacy boundaries and backup migration groundwork exist; no complete security or legal review |
| 5M Testing and validation | Implemented phase surfaces; emulator/device as available | Executed automated and integration tests, disconnected/reconnect flows, AI/data evidence, and physical-device checklist | IN PROGRESS — Python suite and Android tests exist; latest Android revision and physical device are unverified |
| 5N Production preparation and controlled pilot | All applicable technical, veterinary, legal and operational gates | Release configuration, backup/recovery, monitoring, user/admin/reviewer guides, qualified content/model review, pilot protocol | NOT STARTED — prototype only; no claim of production readiness |

## Execution order

Proceed 5D.1 → 5D.2 → 5D.3 → 5D.4 → 5E → 5F → 5G → 5H → 5I → 5J → 5K → 5L → 5M → 5N. Work may proceed in parallel only when the data/consent/review gates remain intact. Do not train a model until legal rights, explicit training consent, verified labels and dataset quality gates are met.

## Current verification notes

- The latest full Python run found 93 tests: 90 passed and 3 HTTP tests errored before request execution because loopback socket creation is denied by the environment. New TLS routes therefore have not been integration-tested.
- Gradle still fails before project configuration: Java cannot enumerate network interfaces because socket creation is denied (`NetworkInterface.getNetworkInterfaces()` → `SocketException: Operation not permitted`). IPv4 preferences did not resolve it. Android compilation, unit/instrumented tests and APK creation remain unverified.
- WorkManager is not yet declared and no `androidx.work` artifacts are cached in the checked Gradle homes. Do not add a dependency that cannot be resolved and tested in this environment.
- Full schema applied only to a temporary copy of the existing SQLite DB: `integrity_check` returned `ok` and `foreign_key_check` returned no errors. The source DB was not changed.
- See phase reports for 5D.1–5D.4 for implementation-specific boundaries.
- The 5D.4 service tests pass (4); non-loopback plain HTTP startup is rejected without certificate/key. HTTPS route integration awaits a socket-capable environment and TLS credentials. See `VetSense_Phase5D4_Synchronization_Foundation.md`.
- 5E dashboard/auth-focused tests: 8 passed and reviewer JS syntax passed. Legacy review routes remain unverified end-to-end; the contribution-case integration is not implemented. See `VetSense_Phase5E_Reviewer_Dashboard.md`.
- 5E UUID contribution review added with additive tables and explicit sharing-consent checks. Focused auth/review, migration, contribution-sync and reviewer dashboard tests: 17 passed; Python compile, JS syntax and CLI help passed. TLS route integration remains blocked by socket denial.
- 5E admin case summary search/pagination added with administrator-only auth and assignment/review filters. Follow-up focused tests: 11 passed; both JS syntax checks and Python compilation passed. End-to-end HTTP remains blocked by socket denial.
- 5E request-handler journey covered farmer login/case/photo, admin listing, veterinarian review, withdrawal and revocation without a listener. Login's accidental bearer requirement was fixed. Added account provisioning and TLS deployment runbook. Full suite result: 98 run, 95 pass, 3 socket-creation errors before network requests.
- Final CLI/syntax checks passed. Android Gradle retry remains blocked before configuration: read-only default Gradle home, then wildcard-IP socket denial with the writable `/tmp` Gradle home. No APK.

## External gates

- Qualified Nigerian veterinarian(s) must review clinical content, reviewer processes, label definitions and any future model suitability.
- Nigerian privacy/legal professionals must review applicable lawful basis, notices, retention/deletion, withdrawal and pilot obligations. This roadmap does not assert compliance.
- Dataset owners/licence holders and file-level provenance must clear candidate data before use.
- Credentials, secured HTTPS hosting, and reviewer identity/role provisioning are required before remote contributions.
- A physical Android device is required for meaningful CameraX/OEM validation; emulator availability can cover database and UI automation only.
- No paid service or new dependency is assumed. Ask before installing tools or packages under the repository environment rules.
