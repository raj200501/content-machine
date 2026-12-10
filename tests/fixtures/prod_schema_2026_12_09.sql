-- Schema (DDL only, no rows) of the production state DB as of 2026-12-09, before the
-- Learning/Publishing/Visual/Voice v2 merges. Used to check that new code opens old databases.
CREATE TABLE content_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    slot_index INTEGER NOT NULL,
    scheduled_at TEXT NOT NULL,
    category TEXT NOT NULL,
    hook_style TEXT NOT NULL,
    title TEXT NOT NULL,
    angle TEXT NOT NULL,
    company TEXT NOT NULL,
    source_item_ids TEXT NOT NULL,
    freshness_score REAL NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(day, slot_index)
);

CREATE TABLE daily_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metric_date TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value REAL NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(metric_date, metric_name)
);

CREATE TABLE extracted_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id INTEGER NOT NULL,
    claim_text TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    supported INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(script_id) REFERENCES scripts(id)
);

CREATE TABLE generated_items (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   kind TEXT NOT NULL,
                   payload_json TEXT NOT NULL,
                   score REAL,
                   created_at TEXT NOT NULL,
                   active INTEGER NOT NULL DEFAULT 1
               );

CREATE TABLE media_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id INTEGER NOT NULL,
    asset_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    provider TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(script_id) REFERENCES scripts(id)
);

CREATE TABLE post_insights (
    instagram_media_id TEXT PRIMARY KEY,
    script_id INTEGER,
    category TEXT,
    fetched_at TEXT NOT NULL,
    reach REAL DEFAULT 0,
    views REAL DEFAULT 0,
    saved REAL DEFAULT 0,
    shares REAL DEFAULT 0,
    likes REAL DEFAULT 0,
    comments REAL DEFAULT 0,
    avg_watch_ms REAL DEFAULT 0,
    skip_rate REAL,
    raw_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE publish_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id INTEGER NOT NULL,
    render_job_id INTEGER,
    scheduled_at TEXT NOT NULL,
    status TEXT NOT NULL,
    caption TEXT NOT NULL,
    media_url TEXT,
    instagram_creation_id TEXT,
    instagram_media_id TEXT,
    last_error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(script_id) REFERENCES scripts(id),
    FOREIGN KEY(render_job_id) REFERENCES render_jobs(id)
);

CREATE TABLE published_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    publish_job_id INTEGER NOT NULL,
    script_id INTEGER NOT NULL,
    instagram_media_id TEXT NOT NULL,
    published_at TEXT NOT NULL,
    caption TEXT NOT NULL,
    hook TEXT NOT NULL,
    script_hash TEXT NOT NULL UNIQUE,
    metadata_json TEXT NOT NULL,
    FOREIGN KEY(publish_job_id) REFERENCES publish_jobs(id),
    FOREIGN KEY(script_id) REFERENCES scripts(id)
);

CREATE TABLE render_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    provider TEXT NOT NULL,
    output_path TEXT,
    audio_path TEXT,
    subtitle_path TEXT,
    duration_seconds REAL,
    fallback_used INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(script_id) REFERENCES scripts(id)
);

CREATE TABLE scripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL,
    script_date TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    hook TEXT NOT NULL,
    beats_json TEXT NOT NULL,
    cta TEXT NOT NULL,
    full_script TEXT NOT NULL,
    caption TEXT NOT NULL,
    hashtags TEXT NOT NULL,
    source_notes TEXT NOT NULL,
    compliance_notes TEXT NOT NULL,
    fact_status TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'planned',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(topic_id) REFERENCES content_topics(id)
);

CREATE TABLE source_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER,
    source_type TEXT NOT NULL,
    source_url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    normalized_title TEXT NOT NULL,
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    text_content TEXT NOT NULL,
    summary TEXT NOT NULL,
    extracted_entities TEXT NOT NULL,
    extracted_roles TEXT NOT NULL,
    freshness_score REAL NOT NULL DEFAULT 0,
    relevance_score REAL NOT NULL DEFAULT 0,
    duplicate_hash TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(source_id) REFERENCES sources(id)
);

CREATE TABLE sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL,
    config_json TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE trend_posts (
                permalink TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                caption TEXT NOT NULL,
                likes INTEGER NOT NULL,
                comments INTEGER NOT NULL,
                followers INTEGER NOT NULL,
                ratio REAL NOT NULL,
                topics TEXT NOT NULL,
                media_type TEXT,
                posted_at TEXT,
                fetched_at TEXT NOT NULL
            );

CREATE INDEX idx_publish_jobs_sched ON publish_jobs(scheduled_at, status);

CREATE INDEX idx_scripts_date ON scripts(script_date);

CREATE INDEX idx_source_items_hash ON source_items(duplicate_hash);

CREATE INDEX idx_source_items_pub ON source_items(published_at);
