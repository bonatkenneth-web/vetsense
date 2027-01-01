# VetSense Hybrid Offline-First Architecture

**Status:** Proposed architecture for Phase 5B; not yet implemented
**Scope:** Android-first farmer application, existing Python service, and future veterinary administration
**Product boundary:** Poultry visual-observation and veterinary education decision support; not autonomous diagnosis or treatment

## 1. Architecture decisions

VetSense should add a native Android client while preserving the current Python application, SQLite database, schema, and browser client. Android owns an encrypted/privately stored local working copy, an image store, and a durable upload queue. The server remains authoritative for centrally stored cases and approved veterinary content. Both clients use stable IDs and the existing server idempotency contract.

The Android application must work without an account connection for local cases and downloaded approved content. Server sync, content refresh, account recovery, and veterinarian review require connectivity. Local storage and local inference do not depend on a server response.

The current Python service is a local prototype. It has a standard-library HTTP server, SQLite, case submission and retrieval services, approved-only knowledge search, and `POST /api/sync` with client IDs, payload fingerprints, duplicate acknowledgement, and conflict handling. It has no production authentication, role-based access, TLS deployment, or public hosting safeguards. Do not expose the current prototype publicly. Android integration needs a separately secured deployment milestone.

## 2. Proposed component diagram

```mermaid
flowchart LR
  subgraph Android[Farmer Android application]
    UI[Jetpack Compose UI]
    Camera[CameraX capture and quality guidance]
    Repo[Repository and domain services]
    Room[Room / SQLite local database]
    Files[Private encrypted photo files]
    Queue[Outbox and sync state]
    Knowledge[Approved knowledge bundle and FTS]
    Vision[Optional on-device vision runtime]
    Worker[WorkManager sync worker]
    UI --> Repo
    Camera --> Repo
    Repo --> Room
    Repo --> Files
    Repo --> Knowledge
    Repo --> Vision
    Repo --> Queue
    Queue --> Worker
    Worker --> Room
    Worker --> Files
  end
  subgraph Server[Secured server boundary - future production deployment]
    API[Versioned HTTPS API]
    Services[Existing Python case, search, analysis and review services]
    DB[(Existing SQLite initially)]
    Admin[Veterinary administration web interface]
    API --> Services
    Services --> DB
    Admin --> API
  end
  Worker <-->|cases, photo upload, acknowledgements, knowledge manifest| API
  Admin -->|review submissions and publish approved versions| Services
```

The diagram separates three kinds of state: farmer-owned local drafts, server-acknowledged cases, and server-published veterinary knowledge. Android repositories expose database-backed flows to the UI; screens do not call HTTP endpoints or database APIs directly.

## 3. Android application structure

Use Kotlin and a single Android application initially, organized by feature and data boundary. Avoid a premature multi-service or multi-module build. Split Gradle modules only when a stable boundary or build-time benefit justifies it.

Suggested package layout:

```text
app/
  core/model/             shared case and knowledge types
  core/database/          Room database, entities, DAOs, migrations
  core/network/           HTTPS API client and wire DTOs
  core/security/          key management, consent, auth/session handling
  core/storage/           photo file store and integrity checks
  core/sync/              outbox repository and WorkManager worker
  core/knowledge/         bundle import, version checks, local search
  core/inference/         model manifest and inference interfaces
  feature/cases/          case list, detail, create, sync status
  feature/camera/         CameraX preview and capture guidance
  feature/learning/       downloaded lessons and search
  feature/account/        optional sign-in and device/account linking
```

Use Jetpack Compose for farmer and reviewer-facing Android UI. Use ViewModel plus Kotlin coroutines/Flow, a repository per feature, and a domain/use-case layer for validation and business rules. Keep transport DTOs distinct from Room entities so the API may evolve without forcing a local database rewrite. Compose is Android’s recommended modern UI toolkit; Room is the recommended SQLite abstraction and validates queries at compile time. ([Compose](https://developer.android.com/compose), [Room](https://developer.android.com/training/data-storage/room))

## 4. Offline-first data flow

All farmer actions read and write the local repository first. A network result is a later state transition, not a prerequisite for saving a case.

1. Farmer starts a case. The app creates a UUID on device and writes a draft row.
2. CameraX writes a full-resolution or suitable source image to app-private storage. The app verifies the file, computes a SHA-256 digest, stores metadata, and updates the case row. The original is retained according to the farmer’s consent and retention choice.
3. In one Room transaction, mark the case `queued` and insert exactly one outbox item keyed by the case UUID. If the transaction fails, do not claim the case was saved.
4. UI immediately displays the saved case and status. It can use local image-quality checks and local approved knowledge even with airplane mode enabled.
5. A unique WorkManager job attempts upload when network constraints are met. A user-initiated foreground submission can request prompt work, but it must use the same unique queue identity so foreground and background jobs cannot independently create separate case operations.
6. The server validates the request and returns an acknowledgement containing the client ID, payload digest, server case reference, and accepted state. Only then mark the outbox item acknowledged. Keep the photo until acknowledgement and retention policy permit deletion.
7. On restart/reboot, Room and WorkManager restore the queue. UI status derives from durable local rows, not a transient connectivity flag.

Recommended visible states: `Saved on this phone`, `Waiting for connection`, `Sending`, `Received by VetSense`, `Needs attention`, and `Conflict`. Distinguish local persistence from server receipt. A network icon alone must never imply synchronization success.

## 5. Local database design

Room is the Android client’s on-device SQLite layer. It is not a copy of the server database file. It stores a minimal, versioned projection of the farmer’s own cases plus approved knowledge downloaded for offline use. Room supports offline persistence; Android recommends pairing it with WorkManager and a custom backend for synchronization. ([Room offline guidance](https://developer.android.com/training/data-storage/room))

Suggested entities (all IDs generated on device or server and stored as strings/UUIDs):

| Entity | Key data |
|---|---|
| `CaseEntity` | `clientCaseId`, animal group/type, symptoms, duration, created/updated times, consent version, local status, server reference, current payload digest |
| `PhotoEntity` | `photoId`, `clientCaseId`, private relative file path, MIME type, bytes, dimensions, SHA-256, capture time, upload state, deletion/retention state |
| `ObservationEntity` | neutral visible observations, quality status, limitations, local model name/version when applicable, analysis status; no disease probability field |
| `OutboxEntity` | one operation per case/photo operation, operation ID, payload digest, attempts, next attempt time, last error category, server acknowledgement time |
| `KnowledgeItemEntity` | server content ID/code, approved version, locale, content type, text, status, review date, expiry/withdrawal marker |
| `KnowledgeSourceEntity` | source identity/title/URL/provenance and relationships to content; preserve server source references |
| `SyncCursorEntity` | last successful knowledge manifest/revision and server sync cursor |

Use foreign keys, indexes on case ID/status/retry time/content code, explicit Room migrations, and transactionally update case plus outbox. Never put image bytes in Room rows; store files in Android app-private storage and keep references in the database. Use a file retention job only after acknowledged upload and in accordance with consent/policy. A user deletion request should tombstone local/server records through an explicit workflow, not erase unsynced data without warning.

## 6. Camera capture and image handling

Use CameraX `Preview`, `ImageCapture`, and (only if validated and useful) `ImageAnalysis`. CameraX provides a higher-level consistent camera API across a broad range of Android devices and is the recommended choice for most apps. ([CameraX guidance](https://developer.android.com/media/camera/choose-camera-library))

Camera UX should guide rather than silently manipulate: focus on the bird/area, move closer if the subject is too small, steady the phone, avoid backlight/shadows, and take an additional angle where useful. Support camera switching and flash/torch only when available. Resolution, focus, exposure, and stabilization controls vary by device and CameraX implementation; present only controls that the active device actually supports.

Keep a practical capture profile and test on low-cost devices. Correct orientation from image metadata, validate actual encoded format and size, and strip GPS metadata by default. Keep the original capture where consent permits. Create a separate resized upload derivative for bandwidth savings; record derivative dimensions and digest. Do not sharpen or otherwise enhance in a way that suggests hidden clinical detail. No external camera accessory should be required.

Image-quality checks should report separate dimensions such as file integrity, minimum resolution, blur, lighting, framing/subject size, and occlusion. A quality result is not a disease result. If checks are uncertain, tell the farmer why and request a retake or veterinary assessment; do not run unsupported disease inference.

## 7. On-device AI architecture

Keep inference behind a small interface, for example `ImageObservationEngine`, with inputs for image bytes/path and poultry/image category and a structured result containing only supported visible patterns, uncertainty, limitations, model ID/version, and quality gates. The interface can return `unavailable` or `unsupported`; no model is required for the app to save cases or serve approved knowledge.

**Provisional runtime choice:** benchmark LiteRT first for Android vision inference. LiteRT is Google’s current on-device runtime successor to TensorFlow Lite, and its current Android documentation describes CPU/GPU/NPU options and the newer `CompiledModel` API. ([LiteRT overview](https://developers.google.com/edge/litert/overview), [migration and Android runtime](https://developers.google.com/edge/litert/android/play_services))

Keep ONNX Runtime Mobile as the comparison option if a properly licensed and validated model is trained in the existing PyTorch pipeline and exports more reliably to ONNX. It supports Android and CPU/XNNPACK and can use NNAPI where suitable, but accelerator behavior is model/device-dependent. ([ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html), [mobile deployment](https://onnxruntime.ai/docs/tutorials/mobile/))

Do not add an offline LLM in the first native release. Local retrieval over reviewed content is smaller, faster, easier to verify, and less likely to invent instructions. Any future language model must only explain retrieved approved passages and must abstain when sources are missing. Model files need a signed manifest, model/version/label map, checksum, supported-device metadata, rollback path, and Wi-Fi-only update option. Never download or execute an unsigned model artifact.

The repository’s Phase 3 pipelines are preparation infrastructure, not a trained or clinically validated model. Dataset permissions are currently a gate. Model integration requires licensed data, genuine labels/annotations for the task, farm-separated train/validation/test data, independent veterinary ground truth, representative device tests, and measured safety/abstention performance. Do not expose disease probabilities or confirmed diagnoses.

## 8. Offline veterinary knowledge retrieval

The server remains the publisher of approved/published knowledge. Android receives versioned, signed content bundles containing only eligible rows, source references, language, content version, review date, and bundle hash. Draft, under-review, outdated, or withdrawn content is never newly distributed. A withdrawal/update manifest should allow the client to hide a withdrawn entry at the next successful sync; the app should clearly label cached content’s last update time while offline.

Store bundle text and source metadata in Room and build a local SQLite FTS index for keyword search. First release should use deterministic search over reviewed material instead of embeddings or generation. Search results show title, content version, source links, and review/updated date. If no approved local item matches, show that the offline library cannot answer and advise contacting a registered veterinarian rather than synthesizing a response.

## 9. Synchronization and conflict resolution

Use one durable outbox and server idempotency, with at-least-once delivery and exactly-once effect at the server boundary. Each case has one immutable client UUID and canonical payload digest. Retries resend the same ID and same payload; server acknowledgement with the same digest resolves lost acknowledgements without another case/photo/observation. Same ID with a different digest returns conflict (HTTP 409).

WorkManager is intended for persistent, deferrable tasks, survives app exits/reboots, supports network constraints and exponential backoff, and can enqueue unique work. Use unique work named by the case/outbox key, `CONNECTED` network constraint, bounded retry/backoff, and observe WorkInfo for UI status. The OS may defer execution; do not promise exact send time. ([WorkManager persistent work](https://developer.android.com/develop/background-work/background-tasks/persistent), [constraints and retry](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work))

Conflict rules:

- Same ID and digest: return the existing acknowledgement and no-op on the client.
- Same ID and different digest: preserve local data and photo, mark conflict, explain it, and do not overwrite server data. Resolution should create a new case ID or use a documented veterinarian/admin correction process.
- Server validation error: mark needs attention with a human-readable action; do not retry forever.
- Timeout, disconnect, 408, 429, or 5xx: keep queued and retry with exponential backoff plus jitter; honor server `Retry-After` when supplied.
- Interrupted photo upload: current API can retry the whole file. At higher image volume, add resumable/chunked photo upload with per-chunk checksums and a finalize operation; do not add complexity until measured need.
- Knowledge updates: server revisions are authoritative. Apply a bundle atomically; never partially replace a good local version.

The Android client should preserve existing `/api/sync` semantics. API versioning and auth must be introduced compatibly. The legacy `/submit` browser endpoint can remain for existing browser clients but must not become the Android sync contract.

## 10. Central veterinary administration and review

Add a separate authenticated web administration interface for authorized staff and registered veterinary reviewers. It should support source registry review, drafting/editing, version history, reviewer identity/credentials, review decisions, approval/publish, expiry/withdrawal, and audit logs. Reviewer credentials must be verified through a real process; the system must never infer or fabricate them.

Reuse current Python knowledge-management and SQLite review constraints as the first service implementation. The admin API must not allow clients to mark content approved directly: approval requires a recorded review decision for the exact content version, and content changes invalidate the prior approval. Publish only approved versions to Android bundles. Keep farmer case access separate from content administration, with least-privilege roles and access logs.

## 11. Security and farmer privacy

- Require HTTPS/TLS in any remote deployment; use authenticated sessions/tokens with short-lived access credentials and refresh/revocation controls. Never store plaintext passwords or long-lived bearer tokens in preferences.
- Keep SQLite, photos, and model files in app-private storage. Android’s app sandbox is a baseline control, not a substitute for encryption, authentication, and safe device handling.
- Protect local secrets with Android Keystore-backed keys. Evaluate encrypted database and photo-at-rest implementation (such as SQLCipher or per-file AES-GCM) on target phones; encryption adds dependency, migration, recovery, and performance costs. Do not claim data is encrypted until this is implemented and tested.
- Minimize identity and location. Do not collect precise GPS by default. Use a random device/account identifier; separate account identity from case content where possible.
- Obtain distinct consent for processing, retention, account sync, and any future model-training reuse. Training use must be opt-in and separately governed.
- Define retention and deletion for local and server copies; deletion requests must be propagated safely when devices reconnect. Explain that unsynced local data cannot be remotely deleted until the device reconnects.
- Use server-side authorization on every case, photo, knowledge-review, and admin operation. Store images outside public web roots; use random object/file keys, allow-listed MIME/content validation, size limits, and signed short-lived access URLs if object storage is added.
- Keep secrets in environment/secret-manager configuration, not Git. Encrypt backups, restrict access, and test recovery. Log security events without logging symptoms, tokens, image bytes, or unnecessary personal details.
- Complete a Nigerian data-protection/legal review and a threat model before a public pilot. This document is not a legal determination.

## 12. Hosting and backend options

### Existing Python + SQLite (recommended near-term)

Retain the Python services and current database while the project is small. Add only a production boundary around them: authenticated HTTPS reverse proxy, service process manager, firewall, backups, monitoring, rate limits, and environment-based secrets. SQLite is appropriate for a single server with modest write load and is already integrated. It permits many readers but only one simultaneous writer, so keep transactions short and measure lock contention. ([SQLite appropriate uses](https://www.sqlite.org/whentouse.html))

### FastAPI (possible API layer, not a rewrite)

FastAPI could later expose the existing case, search, sync, and review services through explicit request/response schemas and OpenAPI. It provides generated OpenAPI documentation and validation, which can help maintain a stable Android contract and generate clients. Introduce it as a thin adapter around existing domain functions, after service interfaces are separated and compatibility tests exist. Do not port all service logic or alter the database as part of this architecture phase. FastAPI is an optional framework dependency and adds packaging, ASGI server, deployment, and security work. ([FastAPI first steps and OpenAPI](https://fastapi.tiangolo.com/tutorial/first-steps/))

### PostgreSQL (not justified yet)

Keep SQLite until production load demonstrates a need. Evaluate PostgreSQL when multiple API instances, sustained concurrent writes, multi-tenant administrative workflows, high-availability needs, or richer reporting exceed a carefully measured SQLite deployment. PostgreSQL is a client/server engine built for multiple concurrent connections, but introduces separate operations, backups, upgrades, monitoring, and cost. ([SQLite concurrency guidance](https://www.sqlite.org/whentouse.html), [PostgreSQL architecture](https://www.postgresql.org/docs/current/tutorial-arch.html))

### Photo storage

For a small pilot, private disk storage on one protected server can work if backups and capacity monitoring are reliable. If multiple stateless API instances or larger photo volume appear, move image bytes to private object storage with lifecycle and access controls while retaining metadata in the database. Keep SQLite and files on supported local storage; do not put a live SQLite database on a network filesystem as a shortcut to multi-server operation.

## 13. Estimated infrastructure and operating costs

These are planning estimates in USD, not a provider quote. They exclude taxes, Nigeria-specific connectivity, engineering labor, SMS/OTP, support, regulatory work, and large-scale storage/egress. Recheck provider rates and region/data-residency requirements before purchase.

| Stage | Approximate recurring infrastructure | Assumptions |
|---|---:|---|
| Local prototype | $0/month | Developer laptop, local SQLite, Android device/emulator; no public API. |
| Private integration test | about $6–$24/month compute | Example DigitalOcean Basic plans list 1 GiB at $6/month and 4 GiB at $24/month; backups/snapshots and storage may add cost. Not a production security recommendation. ([current Droplet pricing](https://www.digitalocean.com/pricing/droplets)) |
| Small controlled pilot | roughly $24–$60+/month before variable storage | 4–8 GiB VPS sizing range, encrypted backups, domain, monitoring and private image storage. Provider and backup choices vary; actual cost needs a measured load and security design. |
| Growing service | quote after measurement | Separate database/object storage, higher availability, restore testing, alerting, support and possibly PostgreSQL. Usage and operational labor dominate the estimate. |

Android libraries, Kotlin, Room, CameraX, WorkManager, SQLite, and the open-source LiteRT/ONNX Runtime packages do not require per-user runtime fees. Model distribution consumes farmer bandwidth and device storage. Play distribution/account fees, if used, are separate and should be checked at release. Avoid paid AI APIs in the core offline path.

## 14. Development roadmap

1. **Contract and threat-model phase:** document API DTOs and idempotency behavior; define account/consent/deletion model; specify image retention and knowledge bundle manifest. No backend replacement.
2. **Android shell:** create Kotlin/Compose app, navigation, accessibility baseline, build pipeline, Room schema, repository contracts, and migration tests. No server migration.
3. **Offline case and camera:** implement Room-first case creation, CameraX capture, private photo storage, quality guidance, case history, restart persistence, and storage-full/permission tests.
4. **Offline approved knowledge:** export only approved/published versioned content, verify bundle signature/hash, import transactionally, add FTS search and expiry/withdrawal behavior.
5. **Authenticated sync:** add secured API adapter (retain Python services), login/device linking, one unique WorkManager operation per outbox ID, acknowledgements, retry, conflict UI, and server access control. Test offline, reboot, duplicate, interruption, and server restart cases.
6. **Veterinary administration:** implement role-restricted review/publish interface and audit trail against the existing review model; test exact-version approval and withdrawn content handling.
7. **AI runtime evaluation:** only after dataset permissions and model validation gates; benchmark LiteRT and ONNX Runtime Mobile with CPU first on budget and mid-range phones. Add model manifest/update/rollback and abstention tests. No clinical claims without validation.
8. **Pilot hardening:** security/privacy review, encrypted backup/recovery, load and storage tests, Nigerian veterinary/regulatory review, field usability tests with farmers and veterinarians, and release gate review.

## 15. Technical risks and limits

| Risk | Architectural response |
|---|---|
| Current server has no production auth/TLS and is local-only | Do not expose it; add and test a secured deployment boundary before Android remote sync. |
| SQLite write contention as synchronized cases grow | Short transactions, queue uploads, measure lock rates; evaluate PostgreSQL only at a real concurrency/availability threshold. |
| Device storage exhaustion or Android cleanup | Reserve storage, show usage, retain pending data, report export/backup limits, and never silently drop cases/photos. |
| WorkManager may defer work due Android power/network rules | Show queued state and last attempt; allow manual retry; never promise exact timing. |
| Camera controls/quality vary across budget phones | Capability detection and real-device testing; provide guidance and retake explanations. |
| Images are large and data costs matter | Resize upload derivatives, allow Wi-Fi-only model/knowledge downloads, and consider resumable uploads if measured. |
| Knowledge becomes stale or is withdrawn while offline | Show bundle age/version and apply withdrawal manifest on reconnect; stale data remains clearly labeled offline. |
| Runtime or accelerator fragmentation | CPU baseline, per-device tests, fallback to unavailable, signed compatible model manifests. |
| Model output could be mistaken for diagnosis | Restrict vocabulary to validated visible patterns, show uncertainty, no disease scores, and keep veterinary referral. |
| Local encryption can lose data if keys are mishandled | Keystore-backed key lifecycle and recovery plan; test reinstall/backup/restore before claiming protection. |
| Data protection or veterinary-practice requirements are unsettled | Obtain qualified Nigerian legal and veterinary review before pilot or public release. |

## 16. Recommended stack summary

| Area | Recommendation | Reason / boundary |
|---|---|---|
| Android language | Kotlin | Native platform access, coroutines/Flow, mature Android ecosystem. |
| Android UI | Jetpack Compose | Current recommended Android UI toolkit; supports accessible native forms and responsive screens. |
| Local relational data | Room over SQLite | Durable local-first case/knowledge store, query verification and explicit migrations. |
| Camera | CameraX | Android-supported abstraction with broad device compatibility; capability-test controls. |
| Durable background sync | WorkManager | Persistent, constrained, retryable work across process exit/reboot; unique work per outbox item. |
| On-device vision runtime | Benchmark LiteRT first; compare ONNX Runtime Mobile | LiteRT is current Android-oriented successor; ONNX is a strong PyTorch/ONNX export comparison. Select only from measured model/device results. |
| Existing backend | Preserve Python services and SQLite | Current domain behavior and knowledge-review safeguards remain the source of truth. |
| API evolution | Optional FastAPI adapter later | Add typed contracts/OpenAPI without rewriting service logic or database. |
| Central database | Existing SQLite first; PostgreSQL at measured threshold | Avoid unnecessary migration/operations cost before multi-instance/concurrent-write needs. |
| Images | App-private local files; private server/object storage as volume grows | Keep large binary data out of relational rows; protect access and retention. |
| Local knowledge search | Room/SQLite FTS over approved bundle | Deterministic, auditable and works offline without a language model. |

## References

- [Jetpack Compose](https://developer.android.com/compose)
- [Room persistence library](https://developer.android.com/training/data-storage/room)
- [CameraX library choice](https://developer.android.com/media/camera/choose-camera-library)
- [WorkManager persistent tasks](https://developer.android.com/develop/background-work/background-tasks/persistent)
- [LiteRT overview](https://developers.google.com/edge/litert/overview)
- [LiteRT on Android with Play services](https://developers.google.com/edge/litert/android/play_services)
- [ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html)
- [FastAPI and OpenAPI](https://fastapi.tiangolo.com/tutorial/first-steps/)
- [SQLite appropriate uses](https://www.sqlite.org/whentouse.html)
- [PostgreSQL architecture](https://www.postgresql.org/docs/current/tutorial-arch.html)
- [DigitalOcean Droplet pricing](https://www.digitalocean.com/pricing/droplets)
