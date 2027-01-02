# VetSense Phase 5E — Account provisioning and secure deployment runbook

**Status:** IMPLEMENTED DOCUMENTATION; operational deployment not performed  
**Date:** 2 January 2027

This runbook describes the current Python/SQLite prototype. It does not establish production readiness, clinician credentials, regulatory compliance, or security certification.

## Before provisioning

- Work only in the active VetSense project copy and use the intended existing `data/vetsense.db`. Do not point the commands at `db/vetsense_starter.db`.
- Restrict shell access to trusted administrators. Account passwords are entered interactively by `getpass`; do not put them in shell arguments, scripts, screenshots, logs, or tickets.
- Confirm each veterinarian's identity, active professional registration, and organizational authorization through the responsible institution. VetSense does not independently verify credentials.
- Choose a unique account for each person. Do not share administrator or veterinarian accounts.

## Provision accounts

For an existing database, run the additive migration first. It creates a timestamped backup before applying schema changes:

```bash
python3 migrate.py --db data/vetsense.db
```

Create the initial administrator once, only when the `user_accounts` table has no accounts:

```bash
python3 reviewer_admin.py --db data/vetsense.db bootstrap-admin
```

Create veterinarian and farmer accounts from the administrator shell session:

```bash
python3 reviewer_admin.py --db data/vetsense.db create-account vet.username veterinarian
python3 reviewer_admin.py --db data/vetsense.db create-account farmer.username farmer
```

The role is one of `administrator`, `veterinarian`, `farmer`, or `dataset_reviewer`. Passwords must be at least 12 characters and are requested twice without echoing. Create a separate administrator account only when a named person needs that role. Do not create test or placeholder accounts in a live database.

Assign or revoke cases locally from an administrator workstation:

```bash
python3 reviewer_admin.py --db data/vetsense.db assign-case OBSERVATION_ID VETERINARIAN_USER_ID
python3 reviewer_admin.py --db data/vetsense.db revoke-assignment ASSIGNMENT_ID
python3 reviewer_admin.py --db data/vetsense.db assign-contribution-case CASE_UUID VETERINARIAN_USER_ID
python3 reviewer_admin.py --db data/vetsense.db revoke-contribution-assignment ASSIGNMENT_ID
```

Disable a departed or compromised account promptly; this revokes its current sessions:

```bash
python3 reviewer_admin.py --db data/vetsense.db disable-account USER_ID
```

`enable-account USER_ID` reactivates an account and should be used only after the administrator has resolved the reason for disablement. The CLI does not yet provide account listing, reviewer identity verification, assignment search, or bulk operations. Keep the returned user/assignment references in an access-controlled operational record.

## TLS and network deployment

The contribution, reviewer, and administrator HTTP APIs are disabled unless both TLS files are configured. The server requires TLS 1.2 or newer. Non-loopback binding is rejected without both certificate and key.

1. Obtain a certificate and private key through the organization's approved certificate process. Use a trusted certificate for real remote users; do not distribute a self-signed development certificate as production trust.
2. Keep the private key outside the repository, source archive, database, and upload directory. Restrict key permissions to the service identity. Never paste the key into a prompt or ticket.
3. Keep the SQLite database and `--uploads` directory outside any static/public web root. Restrict both to the service account. The upload directory contains private photographs and must not be browsable or served directly.
4. Restrict inbound network access to the intended HTTPS port and authorized clients. Do not expose the prototype directly to the public internet without a separate threat review, operational monitoring, backup plan, abuse controls, and deployment owner.
5. Start with the actual paths under the service account. Example only (replace paths and host with deployment-approved values):

```bash
python3 app.py \
  --db /srv/vetsense/data/vetsense.db \
  --uploads /srv/vetsense/private-uploads \
  --host 0.0.0.0 --port 8443 \
  --tls-cert /etc/vetsense/tls/fullchain.pem \
  --tls-key /etc/vetsense/tls/private-key.pem
```

The example does not create directories, permissions, certificates, firewall rules, service supervision, monitoring, or backups. Set those through the host's approved operations process. The server is a Python standard-library prototype, not a hardened production gateway. Do not claim production readiness from TLS activation alone.

## Operational checks and limits

- The login route accepts credentials without a bearer token; all protected API routes require an active bearer session. Sessions expire after eight hours. Account lockout and disablement behavior are enforced in the auth service.
- Browser dashboards keep tokens in page memory and use no-store API responses. Closing the page discards its token, but the server session remains valid until expiry or administrator revocation/disablement; a dedicated remote logout endpoint is not yet implemented.
- Case/photo reads are scoped to the active veterinarian assignment. Contribution photo access also requires current veterinary-sharing consent; case-processing withdrawal blocks further veterinarian case listing/review. Future AI-training consent is separate and is never inferred from review access.
- Confirm the dashboard loads over HTTPS, an administrator can query case summaries, and a veterinarian sees only assigned cases. Verify unauthorized role attempts are denied. Do not send real farmer information until this pilot gate is reviewed by the data owner and security owner.
- Back up the database and private upload directory together using an approved encrypted backup process. Verify restoration into a separate location before relying on a backup. Do not place real backups inside source archives.
- No physical deployment, certificate issuance, external network test, real account provisioning, professional identity review, or production security review has been performed in this milestone.

## Required before a controlled pilot

- A socket-capable environment must run real HTTPS endpoint integration tests with a reviewed certificate and test identities.
- A named data controller/security owner must approve access, retention, withdrawal, backup, incident response, and deletion procedures.
- Qualified veterinary professionals must verify reviewer onboarding and case-review operating procedures.
- The Android durable outbox and WorkManager client remain incomplete and require build/test access in an environment where Gradle can start and resolve dependencies.
- Pilot users must be briefed that VetSense records and routes observations for review; it does not provide a confirmed disease diagnosis or treatment instructions.
