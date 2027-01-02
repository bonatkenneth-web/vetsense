# VetSense Phase 5D.4 — Synchronization foundation

**Status:** IN PROGRESS  
**Date:** 2 January 2027

## Implemented service foundation

- Added server-side farmer-owned case and photo tables with stable client idempotency keys and server-generated IDs.
- Added case metadata acceptance requiring explicit case-processing consent and versioned consent history.
- Added per-photo persistence requiring independent photo-upload/sharing consent. Future AI-training consent is separately recorded and defaults to denied.
- Uploads are bounded and validated by the existing JPG/PNG storage path, use generated private filenames, and receive a server-calculated SHA-256 checksum.
- Duplicate case/photo retries with identical content receive an acknowledged duplicate response; reusing an idempotency key with changed content raises a conflict.
- Case ownership is checked before a photo is accepted. Missing/withdrawn case-processing consent prevents photo sync. Farmers can append case and photo consent withdrawals; withdrawals do not erase the accepted photo or prior consent history.
- Security audit events record receipt and withdrawal without copying symptom text or image data into logs.
- The service returns an acknowledgement only after database commit; file cleanup is attempted if the database write fails.
- Added standard-library HTTPS routes for bearer login, case submission, per-photo upload and case/photo consent withdrawal. These routes are disabled unless a TLS certificate and key are configured; the CLI rejects non-loopback binds without both. TLS is constrained to TLS 1.2 or later.

## Tests and checks

- `python3 -m unittest tests.test_contribution_sync -v`: 4 passed using synthetic temporary DBs and a tiny generated JPEG fixture.
- Combined 5D.3/5D.4 focused tests: 10 passed.
- Latest full Python suite: 93 discovered; 90 passed; 3 existing HTTP tests errored before request execution because socket creation is denied by the environment.
- Python syntax and CLI help passed. A non-loopback HTTP startup guard check exited with the expected parser error.
- The new HTTPS adapter itself could not be exercised end-to-end because this environment denies socket creation. No TLS certificate/key was available, so no HTTPS server was started.
- No real farmer data was uploaded. No model training was started.

## Not complete

- The HTTPS adapter is source-implemented but not integration-tested here. It is not an Android sync implementation.
- There is no durable Android outbox/WorkManager worker, network detection, retry/backoff, upload progress, conflict UI or end-to-end restart test.
- Current Android build blocker is denied socket enumeration inside Gradle: `NetworkInterface.getNetworkInterfaces()` throws `SocketException: Operation not permitted (Socket creation failed)` before Gradle configures the project. Forcing IPv4 did not help. WorkManager is absent from the app dependencies and checked caches; no dependency was added because this environment cannot resolve or compile it.
- There is no deployment TLS termination, remote authentication setup or security-reviewed API boundary. Do not expose the local prototype publicly.
- No end-to-end API test could run in this environment because the existing socket-based tests cannot bind loopback.
- Consent withdrawal is preserved in history and blocks later processing on the relevant records. A reviewed retention/deletion and downstream copy handling policy is still required.

## Next engineering step

First use an environment where Gradle can enumerate interfaces and resolve Android dependencies. Then add WorkManager and a safe Room outbox migration, implement consent-gated login/case/photo/withdrawal jobs with retry and idempotency, and verify restart/reconnect behavior. Separately run end-to-end requests against the TLS adapter with a reviewed certificate. Do not claim synchronization complete until Android records a real server acknowledgement.
