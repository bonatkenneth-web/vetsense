# Phase 5D.2 — Reviewer authentication and case-review foundation

**Status:** IN PROGRESS — local services and TLS-gated legacy/contribution case review implemented; real reviewer provisioning and veterinary validation remain  
**Updated:** 2 January 2027

## Implemented

- Kept case review separate from the existing `review_workflow.py` knowledge-content approval process.
- Added SQLite account, session, case-assignment, veterinary case-review and security-audit tables to the additive schema. Existing observations and content review rows are not replaced.
- Added one-time first-administrator bootstrap, administrator-provisioned role accounts, account disable/enable, password-based login, session validation and logout in `auth_review.py`.
- Passwords use salted scrypt hashes. Random bearer tokens are returned only at login and only their SHA-256 hashes are stored. Sessions expire after eight hours. Eight consecutive failed logins trigger a 15-minute account lockout. Disabling a user revokes their existing sessions.
- An administrator can assign a case only to an active veterinarian account. Veterinarians can list/review only undeleted cases assigned to them. Revoking an assignment removes access to future case/image reads and new reviews.
- Added assigned-reviewer-only reading of the legacy case photo. The service resolves paths under the private upload root, limits size, rejects missing/unsupported files, and returns bytes rather than a client-facing storage path.
- Added structured decisions (`veterinarian_confirmed`, `corrected`, `inconclusive`, `rejected`), label type/code, visible findings, explicit uncertainty, notes, timestamp and correction linkage. Review and security-audit rows have database triggers preventing update or deletion. Corrections append a new event and retain the earlier event.
- Added an interactive local account administration CLI. Passwords are entered through `getpass`, not command-line arguments. It does not create or invent any real reviewer account.
- Added TLS-gated HTTP list/photo/history/review routes and a browser page for assigned legacy cases. The UI keeps session tokens in memory, shows farmer observations separately, requires uncertainty, and links corrections to earlier reviews. The CLI can assign/revoke legacy cases.
- Added separate UUID contribution-case assignments and append-only reviews, with local CLI assignment/revocation and reviewer API/UI support for multiple private photos. Veterinary photo reads require current photo-sharing consent; case review requires current case-processing consent. AI-training consent remains independent.

## Verification performed

- Seven focused authentication/review tests passed, covering hashed sessions, expiry/logout, account lockout/deactivation, role enforcement, assignment scope, secure photo reading, required uncertainty, review correction history and append-only database rules.
- Additive migration was run against a temporary copy of `data/vetsense.db`; integrity and foreign-key checks passed, existing observation count was preserved, and a checked backup was produced. The project database itself was not changed.
- Full Python suite: 83 tests discovered; 80 passed and 3 HTTP server tests errored before request execution because the environment denies loopback socket creation. No other test failed.
- Android Gradle tests/build remain blocked at Gradle startup with “Could not determine a usable wildcard IP for this machine,” including a retry preferring IPv4. No Android compilation/APK result is claimed.
- Dashboard/auth-focused tests: 8 passed; reviewer JS syntax check passed. End-to-end HTTP route tests remain unavailable because socket creation is denied.
- Contribution-case follow-up: focused auth/review, migration, contribution-sync, and dashboard test command passed (17 tests); Python compilation and JS syntax passed. Route-level HTTP integration remains unavailable because socket creation is denied.

## Security and product limits

- The TLS-gated API/dashboard covers legacy `image_observations` and synchronized UUID `contribution_cases`. HTTP routes are not end-to-end tested in this environment. Do not bind it to a reviewed non-loopback deployment without certificate and security setup.
- No real administrator or veterinarian is provisioned. Reviewer credentials and professional status must be supplied and verified through a controlled process before pilot use. Test identities are synthetic placeholders only.
- Reviewers can record professional findings, but no code in this milestone independently verifies professional credentials or clinically validates a label.
- Farmer accounts are not linked to legacy case ownership. The new contribution workflow enforces assignment and current consent for veterinarian access, but broader withdrawal propagation, operational administration and end-to-end route verification remain.
- SQLite append-only triggers protect against application-level updates/deletes; a person with direct database-file/DDL access can bypass application controls. Production audit integrity needs a defined trusted administration/backup boundary.
