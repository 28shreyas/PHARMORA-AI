-- Core catalogue table. Existing descriptive columns are retained for imports
-- that still provide a denormalized medicine record.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'clinician', 'admin')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    link TEXT,
    contains TEXT,
    introduction TEXT,
    uses TEXT,
    benefits TEXT,
    side_effects TEXT,
    how_to_use TEXT,
    how_works TEXT,
    therapeutic_class TEXT,
    chemical_class TEXT,
    pregnancy TEXT,
    breastfeeding TEXT,
    kidney TEXT,
    liver TEXT,
    alcohol TEXT,
    driving TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS medicine_ingredients (
    medicine_id INTEGER NOT NULL,
    ingredient_id INTEGER NOT NULL,
    strength TEXT,
    strength_unit TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    PRIMARY KEY (medicine_id, ingredient_id),
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE,
    FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS medicine_safety (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK (topic IN ('pregnancy', 'breastfeeding', 'kidney', 'liver', 'alcohol', 'driving', 'general')),
    guidance TEXT NOT NULL,
    severity TEXT CHECK (severity IN ('info', 'caution', 'warning', 'contraindicated')),
    source TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (medicine_id, topic),
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS symptoms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS medicine_symptoms (
    medicine_id INTEGER NOT NULL,
    symptom_id INTEGER NOT NULL,
    indication TEXT,
    evidence_level TEXT CHECK (evidence_level IN ('unknown', 'low', 'moderate', 'high')),
    PRIMARY KEY (medicine_id, symptom_id),
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE,
    FOREIGN KEY (symptom_id) REFERENCES symptoms(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS drug_interactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER NOT NULL,
    interacting_medicine_id INTEGER NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('minor', 'moderate', 'major', 'contraindicated', 'unknown')),
    description TEXT NOT NULL,
    recommendation TEXT,
    source TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (medicine_id <> interacting_medicine_id),
    UNIQUE (medicine_id, interacting_medicine_id),
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE,
    FOREIGN KEY (interacting_medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS research_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER,
    symptom_id INTEGER,
    title TEXT NOT NULL,
    authors TEXT,
    publication TEXT,
    published_year INTEGER CHECK (published_year IS NULL OR published_year BETWEEN 1000 AND 9999),
    doi TEXT,
    url TEXT,
    evidence_type TEXT,
    summary TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (medicine_id IS NOT NULL OR symptom_id IS NOT NULL),
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE SET NULL,
    FOREIGN KEY (symptom_id) REFERENCES symptoms(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS analysis_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    input_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('pending', 'completed', 'failed')),
    result_summary TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS analysis_matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL,
    medicine_id INTEGER NOT NULL,
    symptom_id INTEGER,
    score REAL CHECK (score IS NULL OR (score >= 0 AND score <= 1)),
    match_reason TEXT,
    rank INTEGER CHECK (rank IS NULL OR rank > 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (analysis_id, medicine_id, symptom_id),
    FOREIGN KEY (analysis_id) REFERENCES analysis_history(id) ON DELETE CASCADE,
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE,
    FOREIGN KEY (symptom_id) REFERENCES symptoms(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id INTEGER,
    details TEXT,
    ip_address TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_medicines_name ON medicines(name);
CREATE INDEX IF NOT EXISTS idx_medicines_therapeutic_class ON medicines(therapeutic_class);
CREATE INDEX IF NOT EXISTS idx_medicine_safety_medicine ON medicine_safety(medicine_id);
CREATE INDEX IF NOT EXISTS idx_medicine_symptoms_symptom ON medicine_symptoms(symptom_id);
CREATE INDEX IF NOT EXISTS idx_interactions_reverse ON drug_interactions(interacting_medicine_id);
CREATE INDEX IF NOT EXISTS idx_research_medicine ON research_evidence(medicine_id);
CREATE INDEX IF NOT EXISTS idx_research_symptom ON research_evidence(symptom_id);
CREATE INDEX IF NOT EXISTS idx_analysis_user_date ON analysis_history(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_analysis_matches_analysis ON analysis_matches(analysis_id);
CREATE INDEX IF NOT EXISTS idx_audit_user_date ON audit_logs(user_id, created_at);
