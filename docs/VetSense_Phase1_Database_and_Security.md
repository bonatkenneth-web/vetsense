# VetSense Phase 1 database and security notes

## Database architecture

The local knowledge database is `data/vetsense.db`. `db/vetsense_starter.db`
is a read-only starter copy; do not use it as the working database. The SQL
definition is `db/schema.sql`.

- `sources` stores source metadata and access/use notes.
- `content_items` stores versioned lessons and other knowledge.
- `content_sources` links content to its supporting source records.
- `reviews` stores reviewer name, credentials text, review date, content
  version, decision, and comments.
- `approved_knowledge` is the retrieval view. Search reads from this view only.
- `lessons`, `quizzes`, and the later-phase `image_observations` tables hold
  related records. Images themselves are stored outside SQLite.

Foreign keys are connection-local in SQLite. Every application connection that
writes related records must execute `PRAGMA foreign_keys = ON` before starting
a transaction. The current writer modules do this. Read-only search does not
modify related records. The migration checks both `integrity_check` and
`foreign_key_check`.

## Approval workflow and versioning

1. Create content in `draft` and edit it while drafting.
2. `submit_for_review()` moves it to `under_review` and returns its version.
3. `record_review()` checks the current version and records reviewer identity,
   date, decision, credentials text, and comments in one transaction.
4. An approved decision moves the item to `approved` in that same transaction.
5. `approved` and `published` require the latest decision for the current
   version to be approved.
6. Editing approved or published content increments its version and returns it
   to `under_review`. The same invalidation applies to edits made after moving
   an approved item back to review, and to linked lesson, quiz, and source-link
   changes. Older reviews remain historical and cannot approve the new version.

Review records are append-only. Content with review history should be withdrawn
or marked outdated instead of deleted. The database stores the reviewer name
and credentials as supplied; it does **not** authenticate a reviewer, verify
professional credentials, or provide an approval UI. Those require a trusted
operator and a later access-control design.

## Migrations, backup, and recovery

Run the repeatable migration from the repository root:

```bash
python3 migrate.py
```

Before applying schema changes, it creates a uniquely named SQLite backup in
the database directory, checks the backup, applies the migration in a
transaction, then checks the resulting database. On POSIX systems the working
database and new backup are set to owner-only mode (`0600`). If a current
approved/published record lacks a valid current-version review, migration
stops and rolls back; reconcile that content explicitly before retrying.

To restore a verified backup, choose a new destination that does not exist:

```bash
python3 migrate.py --restore-from data/vetsense.db.YYYYMMDDHHMMSS.bak \
  --db data/vetsense-restored.db
```

Restore verifies the backup and restored copy, refuses to overwrite an existing
destination, and does not change the working database. If restoring to the
main path is necessary, first preserve or move that file manually, restore to
the now-unused path, and run the migration if the backup predates the current
schema.

## Tests

Run all tests with:

```bash
python3 -m unittest discover -s tests -v
```

Tests create temporary databases. They cover draft and current-version search,
the review workflow, injection-like search text, literal LIKE wildcards,
foreign keys, repeatable migration, rollback on migration failure, backup
creation, backup restoration, and database integrity.

## Known limitations

- This is a local prototype, not a production deployment. It has no accounts,
  reviewer authentication, role-based access, audit identity verification, or
  encrypted database storage.
- SQLite foreign-key enforcement can be disabled by an arbitrary external
  connection. Project write paths enable it; untrusted code with file access
  can still bypass application controls or edit the database directly.
- Database files and backups may contain private case data. Keep them on a
  trusted device and restrict filesystem access. Current database and backup
  copies in this project have owner-only mode; migration applies that mode to
  new backups.
- The local HTTP application defaults to loopback but can be configured to
  listen on another interface. It has no TLS or authentication and must not be
  exposed to an untrusted network.
- Search is deterministic literal substring matching across approved text
  fields. It is not ranked semantic search; SQLite's built-in `lower()` has
  limited Unicode case-folding behavior.
- A database review record does not prove a person is a registered
  veterinarian. No placeholder content is approved by this audit.
