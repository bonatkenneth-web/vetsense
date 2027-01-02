
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    source_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    organisation_or_author TEXT,
    url TEXT,
    publication_date TEXT,
    access_date TEXT,
    region_relevance TEXT,
    licence_notes TEXT,
    source_category TEXT,
    species_covered TEXT,
    diseases_covered TEXT,
    information_type TEXT,
    access_restrictions TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unreviewed',
    last_reviewed_at TEXT,
    access_permission_status TEXT NOT NULL DEFAULT 'unreviewed',
    internal_research_status TEXT NOT NULL DEFAULT 'unreviewed',
    ml_training_status TEXT NOT NULL DEFAULT 'unreviewed',
    validation_testing_status TEXT NOT NULL DEFAULT 'unreviewed',
    commercial_model_use_status TEXT NOT NULL DEFAULT 'unreviewed',
    original_material_redistribution_status TEXT NOT NULL DEFAULT 'unreviewed',
    trained_weights_distribution_status TEXT NOT NULL DEFAULT 'unreviewed',
    data_use_eligibility_class TEXT NOT NULL DEFAULT 'E',
    legal_review_required INTEGER NOT NULL DEFAULT 1 CHECK(legal_review_required IN (0,1)),
    rights_terms_url TEXT,
    rights_review_notes TEXT,
    source_quality_notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS content_items (
    content_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    content_type TEXT NOT NULL,
    audience TEXT,
    region_relevance TEXT,
    summary TEXT,
    body TEXT NOT NULL,
    visible_features TEXT,
    limitations TEXT,
    seek_vet_guidance TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','under_review','approved','published','outdated','withdrawn')),
    version INTEGER NOT NULL DEFAULT 1,
    author TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    next_review_date TEXT
);

CREATE TABLE IF NOT EXISTS content_sources (
    content_id INTEGER NOT NULL,
    source_id INTEGER NOT NULL,
    note TEXT,
    PRIMARY KEY (content_id, source_id),
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE CASCADE,
    FOREIGN KEY (source_id) REFERENCES sources(source_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id INTEGER NOT NULL,
    content_version INTEGER NOT NULL,
    reviewer_name TEXT NOT NULL,
    credentials TEXT,
    review_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decision TEXT NOT NULL CHECK(decision IN ('approved','changes_required','rejected')),
    comments TEXT,
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS image_observations (
    observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_reference TEXT,
    animal_group TEXT NOT NULL DEFAULT 'poultry',
    bird_type TEXT,
    visible_symptoms TEXT,
    affected_duration TEXT,
    image_category TEXT,
    image_storage_key TEXT,
    consent_to_process INTEGER NOT NULL DEFAULT 0 CHECK(consent_to_process IN (0,1)),
    consent_to_retain INTEGER NOT NULL DEFAULT 0 CHECK(consent_to_retain IN (0,1)),
    image_quality_status TEXT CHECK(image_quality_status IN ('pending','usable','retake_needed','unsupported','uncertain')),
    visible_observations TEXT,
    educational_context TEXT,
    limitations_shown TEXT,
    escalation_message TEXT,
    model_name TEXT,
    model_version TEXT,
    analysis_status TEXT NOT NULL DEFAULT 'pending'
        CHECK(analysis_status IN ('pending','analysis_unavailable','completed')),
    analysis_result_json TEXT,
    client_case_id TEXT,
    sync_payload_sha256 TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);

-- Reviewer accounts are provisioned by an administrator. Password material is
-- stored only as a salted scrypt hash; bearer tokens are stored only as hashes.
CREATE TABLE IF NOT EXISTS user_accounts (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    role TEXT NOT NULL CHECK(role IN ('farmer','veterinarian','administrator','dataset_reviewer')),
    password_salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
    failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK(failed_login_count >= 0),
    locked_until_epoch INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    token_sha256 TEXT NOT NULL UNIQUE,
    created_at_epoch INTEGER NOT NULL,
    expires_at_epoch INTEGER NOT NULL,
    revoked_at_epoch INTEGER,
    FOREIGN KEY (user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS review_assignments (
    assignment_id TEXT PRIMARY KEY,
    observation_id INTEGER NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    assigned_by_user_id TEXT NOT NULL,
    assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at TEXT,
    FOREIGN KEY (observation_id) REFERENCES image_observations(observation_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (assigned_by_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_review_assignments_observation_active
    ON review_assignments(observation_id, revoked_at, reviewer_user_id);
CREATE TRIGGER IF NOT EXISTS trg_review_assignment_update_guard
BEFORE UPDATE ON review_assignments
WHEN OLD.assignment_id IS NOT NEW.assignment_id
  OR OLD.observation_id IS NOT NEW.observation_id
  OR OLD.reviewer_user_id IS NOT NEW.reviewer_user_id
  OR OLD.assigned_by_user_id IS NOT NEW.assigned_by_user_id
  OR OLD.assigned_at IS NOT NEW.assigned_at
  OR OLD.revoked_at IS NOT NULL
  OR NEW.revoked_at IS NULL
BEGIN
    SELECT RAISE(ABORT, 'review assignment identity is immutable; revoke once and create a new assignment');
END;

CREATE TABLE IF NOT EXISTS veterinary_case_reviews (
    review_id TEXT PRIMARY KEY,
    observation_id INTEGER NOT NULL,
    assignment_id TEXT NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('veterinarian_confirmed','corrected','inconclusive','rejected')),
    label_type TEXT NOT NULL CHECK(label_type IN ('healthy_animal','veterinarian_confirmed','corrected','unknown_or_inconclusive','rejected')),
    label_code TEXT,
    visible_findings TEXT NOT NULL,
    uncertainty TEXT NOT NULL,
    review_notes TEXT,
    supersedes_review_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at_epoch INTEGER NOT NULL,
    FOREIGN KEY (observation_id) REFERENCES image_observations(observation_id) ON DELETE RESTRICT,
    FOREIGN KEY (assignment_id) REFERENCES review_assignments(assignment_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (supersedes_review_id) REFERENCES veterinary_case_reviews(review_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_veterinary_case_reviews_observation_time
    ON veterinary_case_reviews(observation_id, created_at, review_id);

CREATE TABLE IF NOT EXISTS security_audit_events (
    event_id TEXT PRIMARY KEY,
    actor_user_id TEXT,
    event_type TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    details_json TEXT,
    FOREIGN KEY (actor_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_security_audit_subject_time
    ON security_audit_events(subject_type, subject_id, occurred_at);

CREATE TRIGGER IF NOT EXISTS trg_veterinary_case_review_no_update
BEFORE UPDATE ON veterinary_case_reviews
BEGIN
    SELECT RAISE(ABORT, 'veterinary case reviews are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_veterinary_case_review_no_delete
BEFORE DELETE ON veterinary_case_reviews
BEGIN
    SELECT RAISE(ABORT, 'veterinary case reviews are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_security_audit_no_update
BEFORE UPDATE ON security_audit_events
BEGIN
    SELECT RAISE(ABORT, 'security audit events are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_security_audit_no_delete
BEFORE DELETE ON security_audit_events
BEGIN
    SELECT RAISE(ABORT, 'security audit events are append-only');
END;

-- Image-dataset registry is intentionally separate from veterinary knowledge sources.
CREATE TABLE IF NOT EXISTS image_dataset_sources (
    dataset_id TEXT PRIMARY KEY,
    dataset_name TEXT NOT NULL,
    original_source_url TEXT,
    owner_or_contributor TEXT,
    licence TEXT,
    rights_terms_url TEXT,
    data_use_eligibility_class TEXT NOT NULL DEFAULT 'E' CHECK(data_use_eligibility_class IN ('A','B','C','D','E')),
    access_permission_status TEXT NOT NULL DEFAULT 'unclear',
    internal_research_status TEXT NOT NULL DEFAULT 'unclear',
    ml_training_status TEXT NOT NULL DEFAULT 'unclear',
    validation_testing_status TEXT NOT NULL DEFAULT 'unclear',
    commercial_model_use_status TEXT NOT NULL DEFAULT 'unclear',
    original_material_redistribution_status TEXT NOT NULL DEFAULT 'unclear',
    trained_weights_distribution_status TEXT NOT NULL DEFAULT 'unclear',
    legal_review_required INTEGER NOT NULL DEFAULT 1 CHECK(legal_review_required IN (0,1)),
    rights_review_status TEXT NOT NULL DEFAULT 'unreviewed' CHECK(rights_review_status IN ('unreviewed','under_review','cleared','blocked')),
    rights_conditions_satisfied INTEGER NOT NULL DEFAULT 0 CHECK(rights_conditions_satisfied IN (0,1)),
    species TEXT,
    breed TEXT,
    disease_or_visual_category TEXT,
    image_modality TEXT,
    reported_image_count INTEGER,
    labels_summary TEXT,
    label_verification_status TEXT,
    collection_date TEXT,
    collection_location TEXT,
    location_use_status TEXT NOT NULL DEFAULT 'unreviewed',
    source_version TEXT,
    last_reviewed_at TEXT,
    restrictions TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS image_dataset_source_reviews (
    source_review_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('under_review','cleared','blocked')),
    rights_evidence_reference TEXT,
    conditions_and_notes TEXT NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dataset_id) REFERENCES image_dataset_sources(dataset_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_image_dataset_source_reviews_dataset_time
    ON image_dataset_source_reviews(dataset_id, occurred_at, source_review_id);

CREATE TABLE IF NOT EXISTS dataset_assets (
    asset_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    origin_kind TEXT NOT NULL CHECK(origin_kind IN ('external_dataset','farmer_contribution','controlled_research')),
    contributor_user_id TEXT,
    private_relative_path TEXT,
    sha256 TEXT,
    species TEXT,
    breed TEXT,
    age_months INTEGER,
    disease_or_visual_category TEXT,
    source_label TEXT,
    label_type TEXT NOT NULL DEFAULT 'unverified' CHECK(label_type IN ('healthy_animal','veterinarian_confirmed','corrected','source_label_only','unknown_or_inconclusive','unverified')),
    label_verification_status TEXT NOT NULL DEFAULT 'unverified' CHECK(label_verification_status IN ('unverified','under_review','veterinarian_verified','rejected','inconclusive')),
    reviewer_user_id TEXT,
    veterinary_review_reference TEXT,
    label_verified_at TEXT,
    image_modality TEXT,
    quality_status TEXT NOT NULL DEFAULT 'unreviewed' CHECK(quality_status IN ('unreviewed','acceptable','retake_recommended','rejected')),
    group_id TEXT,
    provenance TEXT,
    collected_at TEXT,
    geographic_origin TEXT,
    location_use_status TEXT NOT NULL DEFAULT 'unreviewed',
    restrictions TEXT,
    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dataset_id) REFERENCES image_dataset_sources(dataset_id) ON DELETE RESTRICT,
    FOREIGN KEY (contributor_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    UNIQUE(dataset_id, private_relative_path)
);
CREATE INDEX IF NOT EXISTS idx_dataset_assets_source_label
    ON dataset_assets(dataset_id, label_type, label_verification_status);

CREATE TABLE IF NOT EXISTS dataset_asset_reviews (
    asset_review_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('verified','corrected','inconclusive','rejected')),
    label_type TEXT NOT NULL CHECK(label_type IN ('healthy_animal','veterinarian_confirmed','corrected','unknown_or_inconclusive')),
    label_code TEXT,
    visible_findings TEXT NOT NULL,
    uncertainty TEXT NOT NULL,
    quality_status TEXT NOT NULL CHECK(quality_status IN ('acceptable','retake_recommended','rejected')),
    review_reference TEXT NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (asset_id) REFERENCES dataset_assets(asset_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_dataset_asset_reviews_asset_time
    ON dataset_asset_reviews(asset_id, occurred_at, asset_review_id);
CREATE TRIGGER IF NOT EXISTS trg_dataset_asset_review_no_update
BEFORE UPDATE ON dataset_asset_reviews
BEGIN
    SELECT RAISE(ABORT, 'dataset asset reviews are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_dataset_asset_review_no_delete
BEFORE DELETE ON dataset_asset_reviews
BEGIN
    SELECT RAISE(ABORT, 'dataset asset reviews are append-only');
END;

CREATE TABLE IF NOT EXISTS dataset_asset_consent_events (
    consent_event_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('case_processing','photo_upload','future_ai_training')),
    granted INTEGER NOT NULL CHECK(granted IN (0,1)),
    policy_version TEXT NOT NULL,
    recorded_at_epoch INTEGER NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    withdrawn_at TEXT,
    FOREIGN KEY (asset_id) REFERENCES dataset_assets(asset_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_dataset_asset_consent_asset_purpose_time
    ON dataset_asset_consent_events(asset_id, purpose, recorded_at, consent_event_id);
CREATE TRIGGER IF NOT EXISTS trg_dataset_asset_consent_no_update
BEFORE UPDATE ON dataset_asset_consent_events
BEGIN
    SELECT RAISE(ABORT, 'dataset consent events are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_dataset_asset_consent_no_delete
BEFORE DELETE ON dataset_asset_consent_events
BEGIN
    SELECT RAISE(ABORT, 'dataset consent events are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_dataset_source_review_no_update
BEFORE UPDATE ON image_dataset_source_reviews
BEGIN
    SELECT RAISE(ABORT, 'dataset rights reviews are append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_dataset_source_review_no_delete
BEFORE DELETE ON image_dataset_source_reviews
BEGIN
    SELECT RAISE(ABORT, 'dataset rights reviews are append-only');
END;

-- Authenticated contribution sync is independent from the legacy browser form.
CREATE TABLE IF NOT EXISTS contribution_cases (
    case_id TEXT PRIMARY KEY,
    farmer_user_id TEXT NOT NULL,
    client_case_id TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    case_metadata_json TEXT NOT NULL,
    created_at_epoch INTEGER NOT NULL,
    FOREIGN KEY (farmer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    UNIQUE(farmer_user_id, client_case_id)
);
CREATE TABLE IF NOT EXISTS contribution_case_consent_events (
    consent_event_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose='case_processing'),
    granted INTEGER NOT NULL CHECK(granted IN (0,1)),
    policy_version TEXT NOT NULL,
    recorded_at_epoch INTEGER NOT NULL,
    FOREIGN KEY (case_id) REFERENCES contribution_cases(case_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_contribution_case_consent_latest
    ON contribution_case_consent_events(case_id,purpose,recorded_at_epoch,consent_event_id);

CREATE TABLE IF NOT EXISTS contribution_photos (
    photo_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    farmer_user_id TEXT NOT NULL,
    client_photo_id TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    private_relative_path TEXT NOT NULL,
    photo_metadata_json TEXT NOT NULL,
    received_at_epoch INTEGER NOT NULL,
    FOREIGN KEY (case_id) REFERENCES contribution_cases(case_id) ON DELETE RESTRICT,
    FOREIGN KEY (farmer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    UNIQUE(case_id,client_photo_id),
    UNIQUE(private_relative_path)
);
CREATE INDEX IF NOT EXISTS idx_contribution_photos_case ON contribution_photos(case_id,received_at_epoch);
CREATE TABLE IF NOT EXISTS contribution_photo_consent_events (
    consent_event_id TEXT PRIMARY KEY,
    photo_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('photo_upload','future_ai_training')),
    granted INTEGER NOT NULL CHECK(granted IN (0,1)),
    policy_version TEXT NOT NULL,
    recorded_at_epoch INTEGER NOT NULL,
    FOREIGN KEY (photo_id) REFERENCES contribution_photos(photo_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_contribution_photo_consent_latest
    ON contribution_photo_consent_events(photo_id,purpose,recorded_at_epoch,consent_event_id);

-- Reviewer assignments and findings for UUID-based offline contribution cases.
-- Kept separate from legacy integer image_observations review tables.
CREATE TABLE IF NOT EXISTS contribution_review_assignments (
    assignment_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    assigned_by_user_id TEXT NOT NULL,
    assigned_at_epoch INTEGER NOT NULL,
    revoked_at_epoch INTEGER,
    FOREIGN KEY (case_id) REFERENCES contribution_cases(case_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (assigned_by_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_contribution_review_assignments_active
    ON contribution_review_assignments(case_id, reviewer_user_id, revoked_at_epoch);
CREATE TRIGGER IF NOT EXISTS trg_contribution_review_assignment_update_guard
BEFORE UPDATE ON contribution_review_assignments
WHEN OLD.assignment_id IS NOT NEW.assignment_id
  OR OLD.case_id IS NOT NEW.case_id
  OR OLD.reviewer_user_id IS NOT NEW.reviewer_user_id
  OR OLD.assigned_by_user_id IS NOT NEW.assigned_by_user_id
  OR OLD.assigned_at_epoch IS NOT NEW.assigned_at_epoch
  OR OLD.revoked_at_epoch IS NOT NULL
  OR NEW.revoked_at_epoch IS NULL
BEGIN
    SELECT RAISE(ABORT, 'contribution review assignment identity is immutable; revoke once and create a new assignment');
END;

CREATE TABLE IF NOT EXISTS contribution_case_reviews (
    review_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    assignment_id TEXT NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('veterinarian_confirmed','corrected','inconclusive','rejected')),
    label_type TEXT NOT NULL CHECK(label_type IN ('healthy_animal','veterinarian_confirmed','corrected','unknown_or_inconclusive','rejected')),
    label_code TEXT,
    visible_findings TEXT NOT NULL,
    uncertainty TEXT NOT NULL,
    review_notes TEXT,
    supersedes_review_id TEXT,
    created_at_epoch INTEGER NOT NULL,
    FOREIGN KEY (case_id) REFERENCES contribution_cases(case_id) ON DELETE RESTRICT,
    FOREIGN KEY (assignment_id) REFERENCES contribution_review_assignments(assignment_id) ON DELETE RESTRICT,
    FOREIGN KEY (reviewer_user_id) REFERENCES user_accounts(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (supersedes_review_id) REFERENCES contribution_case_reviews(review_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_contribution_case_reviews_time
    ON contribution_case_reviews(case_id, created_at_epoch, review_id);
CREATE TRIGGER IF NOT EXISTS trg_contribution_case_review_no_update
BEFORE UPDATE ON contribution_case_reviews
BEGIN SELECT RAISE(ABORT, 'contribution case reviews are append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_contribution_case_review_no_delete
BEFORE DELETE ON contribution_case_reviews
BEGIN SELECT RAISE(ABORT, 'contribution case reviews are append-only'); END;

CREATE TRIGGER IF NOT EXISTS trg_contribution_case_consent_no_update
BEFORE UPDATE ON contribution_case_consent_events
BEGIN SELECT RAISE(ABORT, 'contribution consent events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_contribution_case_consent_no_delete
BEFORE DELETE ON contribution_case_consent_events
BEGIN SELECT RAISE(ABORT, 'contribution consent events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_contribution_photo_consent_no_update
BEFORE UPDATE ON contribution_photo_consent_events
BEGIN SELECT RAISE(ABORT, 'contribution consent events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_contribution_photo_consent_no_delete
BEFORE DELETE ON contribution_photo_consent_events
BEGIN SELECT RAISE(ABORT, 'contribution consent events are append-only'); END;

CREATE TABLE IF NOT EXISTS image_observation_content (
    observation_id INTEGER NOT NULL,
    content_id INTEGER NOT NULL,
    PRIMARY KEY (observation_id, content_id),
    FOREIGN KEY (observation_id) REFERENCES image_observations(observation_id) ON DELETE CASCADE,
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS lessons (
    lesson_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id INTEGER NOT NULL,
    lesson_level TEXT,
    estimated_minutes INTEGER,
    learning_objectives TEXT,
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quizzes (
    quiz_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id INTEGER NOT NULL,
    question TEXT NOT NULL,
    options_json TEXT,
    correct_answer TEXT,
    explanation TEXT,
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_content_status ON content_items(status);
CREATE INDEX IF NOT EXISTS idx_content_type ON content_items(content_type);
CREATE INDEX IF NOT EXISTS idx_observation_created ON image_observations(created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_observation_client_case_id
    ON image_observations(client_case_id) WHERE client_case_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_reviews_content_version_decision
    ON reviews(content_id, content_version, decision, review_id);
CREATE INDEX IF NOT EXISTS idx_content_sources_source_id ON content_sources(source_id);
CREATE INDEX IF NOT EXISTS idx_image_observation_content_content_id ON image_observation_content(content_id);
CREATE INDEX IF NOT EXISTS idx_lessons_content_id ON lessons(content_id);
CREATE INDEX IF NOT EXISTS idx_quizzes_content_id ON quizzes(content_id);

DROP TRIGGER IF EXISTS trg_content_requires_review_on_insert;
DROP TRIGGER IF EXISTS trg_content_requires_review_on_approval;
DROP TRIGGER IF EXISTS trg_content_edit_requires_new_review;
DROP TRIGGER IF EXISTS trg_review_requires_current_content_version;
DROP TRIGGER IF EXISTS trg_active_approval_review_immutable_update;
DROP TRIGGER IF EXISTS trg_active_approval_review_immutable_delete;
DROP TRIGGER IF EXISTS trg_review_immutable_update;
DROP TRIGGER IF EXISTS trg_review_immutable_delete;
DROP TRIGGER IF EXISTS trg_content_with_reviews_cannot_be_deleted;
DROP TRIGGER IF EXISTS trg_active_content_version_guard;
DROP TRIGGER IF EXISTS trg_content_version_positive_insert;
DROP TRIGGER IF EXISTS trg_content_version_positive_update;
DROP TRIGGER IF EXISTS trg_content_version_monotonic;
DROP TRIGGER IF EXISTS trg_lesson_insert_invalidates_approval;
DROP TRIGGER IF EXISTS trg_lesson_update_invalidates_approval;
DROP TRIGGER IF EXISTS trg_lesson_delete_invalidates_approval;
DROP TRIGGER IF EXISTS trg_quiz_insert_invalidates_approval;
DROP TRIGGER IF EXISTS trg_quiz_update_invalidates_approval;
DROP TRIGGER IF EXISTS trg_quiz_delete_invalidates_approval;
DROP TRIGGER IF EXISTS trg_content_source_insert_invalidates_approval;
DROP TRIGGER IF EXISTS trg_content_source_update_invalidates_approval;
DROP TRIGGER IF EXISTS trg_content_source_delete_invalidates_approval;

CREATE TRIGGER trg_content_version_positive_insert
BEFORE INSERT ON content_items
WHEN NEW.version < 1
BEGIN
    SELECT RAISE(ABORT, 'content version must be a positive integer');
END;

CREATE TRIGGER trg_content_version_positive_update
BEFORE UPDATE OF version ON content_items
WHEN NEW.version < 1
BEGIN
    SELECT RAISE(ABORT, 'content version must be a positive integer');
END;

CREATE TRIGGER trg_content_version_monotonic
BEFORE UPDATE OF version ON content_items
WHEN NEW.version <= OLD.version
BEGIN
    SELECT RAISE(ABORT, 'content version must increase and cannot be reused');
END;

-- Review records are submitted only for the current version in review.
CREATE TRIGGER trg_review_requires_current_content_version
BEFORE INSERT ON reviews
WHEN trim(NEW.reviewer_name) = ''
  OR NEW.review_date IS NULL
  OR trim(NEW.review_date) = ''
  OR NEW.content_version < 1
  OR NOT EXISTS (
      SELECT 1 FROM content_items
      WHERE content_id = NEW.content_id
        AND version = NEW.content_version
        AND status = 'under_review'
  )
BEGIN
    SELECT RAISE(ABORT, 'review must identify a reviewer and the current content version under review');
END;

-- Review records are append-only so an old approval cannot be relabelled as a
-- review of a newer version. Withdraw content instead of deleting its history.
CREATE TRIGGER trg_review_immutable_update
BEFORE UPDATE ON reviews
BEGIN
    SELECT RAISE(ABORT, 'review records are immutable; add a new review record instead');
END;

CREATE TRIGGER trg_review_immutable_delete
BEFORE DELETE ON reviews
BEGIN
    SELECT RAISE(ABORT, 'review records are immutable; retain the review history');
END;

CREATE TRIGGER trg_content_with_reviews_cannot_be_deleted
BEFORE DELETE ON content_items
WHEN EXISTS (SELECT 1 FROM reviews WHERE content_id = OLD.content_id)
BEGIN
    SELECT RAISE(ABORT, 'content with review history cannot be deleted; withdraw it instead');
END;

-- Prevent changing the version while leaving content approved/published.
CREATE TRIGGER trg_active_content_version_guard
BEFORE UPDATE OF version ON content_items
WHEN OLD.status IN ('approved','published')
 AND NEW.status IN ('approved','published')
 AND NEW.version <> OLD.version
BEGIN
    SELECT RAISE(ABORT, 'active content version cannot change without returning to review');
END;

-- Content can only be approved/published with a reviewer decision for this exact version.
CREATE TRIGGER trg_content_requires_review_on_insert
BEFORE INSERT ON content_items
WHEN NEW.status IN ('approved','published')
 AND NOT EXISTS (
     SELECT 1 FROM reviews
     WHERE content_id = NEW.content_id
       AND content_version = NEW.version
       AND decision = 'approved'
       AND trim(reviewer_name) <> ''
       AND review_date IS NOT NULL
       AND trim(review_date) <> ''
       AND NOT EXISTS (
           SELECT 1 FROM reviews newer
           WHERE newer.content_id = reviews.content_id
             AND newer.content_version = reviews.content_version
             AND newer.review_id > reviews.review_id
       )
 )
BEGIN
    SELECT RAISE(ABORT, 'approved content requires an approved review for its current version');
END;

CREATE TRIGGER trg_content_requires_review_on_approval
BEFORE UPDATE OF status ON content_items
WHEN NEW.status IN ('approved','published')
 AND OLD.status <> NEW.status
 AND NOT EXISTS (
     SELECT 1 FROM reviews
     WHERE content_id = NEW.content_id
       AND content_version = NEW.version
       AND decision = 'approved'
       AND trim(reviewer_name) <> ''
       AND review_date IS NOT NULL
       AND trim(review_date) <> ''
       AND NOT EXISTS (
           SELECT 1 FROM reviews newer
           WHERE newer.content_id = reviews.content_id
             AND newer.content_version = reviews.content_version
             AND newer.review_id > reviews.review_id
       )
 )
BEGIN
    SELECT RAISE(ABORT, 'approved content requires an approved review for its current version');
END;

-- Editing approved or published content invalidates reviews of its old version.
CREATE TRIGGER trg_content_edit_requires_new_review
AFTER UPDATE OF content_code, title, content_type, audience, region_relevance,
                summary, body, visible_features, limitations, seek_vet_guidance,
                author, next_review_date ON content_items
WHEN EXISTS (
     SELECT 1 FROM reviews r
     WHERE r.content_id = OLD.content_id
       AND r.content_version = OLD.version
       AND r.decision = 'approved'
 )
 AND (NEW.content_code IS NOT OLD.content_code
      OR NEW.title IS NOT OLD.title
      OR NEW.content_type IS NOT OLD.content_type
      OR NEW.audience IS NOT OLD.audience
      OR NEW.region_relevance IS NOT OLD.region_relevance
      OR NEW.summary IS NOT OLD.summary
      OR NEW.body IS NOT OLD.body
      OR NEW.visible_features IS NOT OLD.visible_features
      OR NEW.limitations IS NOT OLD.limitations
      OR NEW.seek_vet_guidance IS NOT OLD.seek_vet_guidance
      OR NEW.author IS NOT OLD.author
      OR NEW.next_review_date IS NOT OLD.next_review_date)
BEGIN
    UPDATE content_items
       SET version = OLD.version + 1,
           status = 'under_review',
           updated_at = CURRENT_TIMESTAMP
     WHERE content_id = NEW.content_id;
END;

-- Lesson, quiz, and source-link edits are part of the reviewed content too.
CREATE TRIGGER trg_lesson_insert_invalidates_approval
AFTER INSERT ON lessons
WHEN EXISTS (
     SELECT 1 FROM reviews r JOIN content_items c ON c.content_id = r.content_id
     WHERE r.content_id = NEW.content_id AND r.content_version = c.version
       AND r.decision = 'approved'
 )
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = NEW.content_id;
END;

CREATE TRIGGER trg_lesson_update_invalidates_approval
AFTER UPDATE OF content_id, lesson_level, estimated_minutes, learning_objectives ON lessons
WHEN OLD.content_id IS NOT NEW.content_id
  OR OLD.lesson_level IS NOT NEW.lesson_level
  OR OLD.estimated_minutes IS NOT NEW.estimated_minutes
  OR OLD.learning_objectives IS NOT NEW.learning_objectives
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = OLD.content_id AND EXISTS (
        SELECT 1 FROM reviews r WHERE r.content_id = OLD.content_id
          AND r.content_version = content_items.version AND r.decision = 'approved'
    );
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = NEW.content_id AND EXISTS (
        SELECT 1 FROM reviews r WHERE r.content_id = NEW.content_id
          AND r.content_version = content_items.version AND r.decision = 'approved'
    );
END;

CREATE TRIGGER trg_lesson_delete_invalidates_approval
AFTER DELETE ON lessons
WHEN EXISTS (
     SELECT 1 FROM reviews r JOIN content_items c ON c.content_id = r.content_id
     WHERE r.content_id = OLD.content_id AND r.content_version = c.version
       AND r.decision = 'approved'
 )
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = OLD.content_id;
END;

CREATE TRIGGER trg_quiz_insert_invalidates_approval
AFTER INSERT ON quizzes
WHEN EXISTS (
     SELECT 1 FROM reviews r JOIN content_items c ON c.content_id = r.content_id
     WHERE r.content_id = NEW.content_id AND r.content_version = c.version
       AND r.decision = 'approved'
 )
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = NEW.content_id;
END;

CREATE TRIGGER trg_quiz_update_invalidates_approval
AFTER UPDATE OF content_id, question, options_json, correct_answer, explanation ON quizzes
WHEN OLD.content_id IS NOT NEW.content_id
  OR OLD.question IS NOT NEW.question
  OR OLD.options_json IS NOT NEW.options_json
  OR OLD.correct_answer IS NOT NEW.correct_answer
  OR OLD.explanation IS NOT NEW.explanation
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = OLD.content_id AND EXISTS (
        SELECT 1 FROM reviews r WHERE r.content_id = OLD.content_id
          AND r.content_version = content_items.version AND r.decision = 'approved'
    );
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = NEW.content_id AND EXISTS (
        SELECT 1 FROM reviews r WHERE r.content_id = NEW.content_id
          AND r.content_version = content_items.version AND r.decision = 'approved'
    );
END;

CREATE TRIGGER trg_quiz_delete_invalidates_approval
AFTER DELETE ON quizzes
WHEN EXISTS (
     SELECT 1 FROM reviews r JOIN content_items c ON c.content_id = r.content_id
     WHERE r.content_id = OLD.content_id AND r.content_version = c.version
       AND r.decision = 'approved'
 )
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = OLD.content_id;
END;

CREATE TRIGGER trg_content_source_insert_invalidates_approval
AFTER INSERT ON content_sources
WHEN EXISTS (
     SELECT 1 FROM reviews r JOIN content_items c ON c.content_id = r.content_id
     WHERE r.content_id = NEW.content_id AND r.content_version = c.version
       AND r.decision = 'approved'
 )
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = NEW.content_id;
END;

CREATE TRIGGER trg_content_source_update_invalidates_approval
AFTER UPDATE OF content_id, source_id, note ON content_sources
WHEN OLD.content_id IS NOT NEW.content_id
  OR OLD.source_id IS NOT NEW.source_id
  OR OLD.note IS NOT NEW.note
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = OLD.content_id AND EXISTS (
        SELECT 1 FROM reviews r WHERE r.content_id = OLD.content_id
          AND r.content_version = content_items.version AND r.decision = 'approved'
    );
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = NEW.content_id AND EXISTS (
        SELECT 1 FROM reviews r WHERE r.content_id = NEW.content_id
          AND r.content_version = content_items.version AND r.decision = 'approved'
    );
END;

CREATE TRIGGER trg_content_source_delete_invalidates_approval
AFTER DELETE ON content_sources
WHEN EXISTS (
     SELECT 1 FROM reviews r JOIN content_items c ON c.content_id = r.content_id
     WHERE r.content_id = OLD.content_id AND r.content_version = c.version
       AND r.decision = 'approved'
 )
BEGIN
    UPDATE content_items SET version = version + 1, status = 'under_review', updated_at = CURRENT_TIMESTAMP
    WHERE content_id = OLD.content_id;
END;

-- The AI retrieval layer must query only approved/published content.
CREATE VIEW IF NOT EXISTS approved_knowledge AS
SELECT content_id, content_code, title, content_type, audience, region_relevance,
       summary, body, visible_features, limitations, seek_vet_guidance, version
FROM content_items
WHERE status IN ('approved','published');
