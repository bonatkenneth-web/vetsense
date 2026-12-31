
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
