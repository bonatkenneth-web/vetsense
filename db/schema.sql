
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
    review_date TEXT,
    decision TEXT NOT NULL CHECK(decision IN ('approved','changes_required','rejected')),
    comments TEXT,
    FOREIGN KEY (content_id) REFERENCES content_items(content_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS image_observations (
    observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_reference TEXT,
    animal_group TEXT NOT NULL DEFAULT 'poultry',
    bird_type TEXT,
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

-- Content can only move into approved when a reviewer approved this exact version.
CREATE TRIGGER IF NOT EXISTS trg_content_requires_review_on_insert
BEFORE INSERT ON content_items
WHEN NEW.status = 'approved'
 AND NOT EXISTS (
     SELECT 1 FROM reviews
     WHERE content_id = NEW.content_id
       AND content_version = NEW.version
       AND decision = 'approved'
 )
BEGIN
    SELECT RAISE(ABORT, 'approved content requires an approved review for its current version');
END;

CREATE TRIGGER IF NOT EXISTS trg_content_requires_review_on_approval
BEFORE UPDATE OF status ON content_items
WHEN NEW.status = 'approved'
 AND OLD.status <> 'approved'
 AND NOT EXISTS (
     SELECT 1 FROM reviews
     WHERE content_id = NEW.content_id
       AND content_version = NEW.version
       AND decision = 'approved'
 )
BEGIN
    SELECT RAISE(ABORT, 'approved content requires an approved review for its current version');
END;

-- Editing approved or published content invalidates reviews of its old version.
CREATE TRIGGER IF NOT EXISTS trg_content_edit_requires_new_review
AFTER UPDATE OF content_code, title, content_type, audience, region_relevance,
                summary, body, visible_features, limitations, seek_vet_guidance,
                author, next_review_date ON content_items
WHEN OLD.status IN ('approved', 'published')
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

-- The AI retrieval layer must query only approved/published content.
CREATE VIEW IF NOT EXISTS approved_knowledge AS
SELECT content_id, content_code, title, content_type, audience, region_relevance,
       summary, body, visible_features, limitations, seek_vet_guidance, version
FROM content_items
WHERE status IN ('approved','published');
