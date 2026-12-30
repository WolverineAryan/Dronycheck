-- Dronycheck production PostgreSQL + pgvector schema
-- Mirrors SQLAlchemy models in backend/app/db/models.py

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS videos (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    source_path     TEXT,
    source_url      TEXT,
    license         TEXT,
    duration_sec    DOUBLE PRECISION NOT NULL DEFAULT 0,
    width           INTEGER NOT NULL DEFAULT 0,
    height          INTEGER NOT NULL DEFAULT 0,
    fps             DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    codec           TEXT,
    frame_count     INTEGER NOT NULL DEFAULT 0,
    telemetry_path  TEXT,
    status          TEXT NOT NULL DEFAULT 'ready',
    metadata_json   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS watch_spots (
    id                 TEXT PRIMARY KEY,
    video_id           TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    name               TEXT NOT NULL,
    monitoring_intent  TEXT NOT NULL,
    polygon            JSONB NOT NULL,
    baseline_frame_sec INTEGER NOT NULL DEFAULT 0,
    zone_id            TEXT,
    restricted         BOOLEAN NOT NULL DEFAULT FALSE,
    enabled            BOOLEAN NOT NULL DEFAULT TRUE,
    baseline_crop_url  TEXT,
    metadata_json      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_watch_spots_video ON watch_spots(video_id);

CREATE TABLE IF NOT EXISTS patrol_sessions (
    id                   TEXT PRIMARY KEY,
    video_id             TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    mode                 TEXT NOT NULL DEFAULT 'hybrid',
    status               TEXT NOT NULL DEFAULT 'completed',
    monitoring_intent    TEXT,
    one_sentence_summary TEXT NOT NULL DEFAULT '',
    frame_count          INTEGER NOT NULL DEFAULT 0,
    event_count          INTEGER NOT NULL DEFAULT 0,
    alert_count          INTEGER NOT NULL DEFAULT 0,
    started_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at         TIMESTAMPTZ,
    metadata_json        JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_sessions_video ON patrol_sessions(video_id);

CREATE TABLE IF NOT EXISTS frames (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL REFERENCES patrol_sessions(id) ON DELETE CASCADE,
    video_id        TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    frame_idx       INTEGER NOT NULL,
    sec             INTEGER NOT NULL,
    timestamp_iso   TEXT,
    clock_time      TEXT,
    image_url       TEXT,
    thumbnail_url   TEXT,
    zone_id         TEXT,
    telemetry       JSONB NOT NULL DEFAULT '{}'::jsonb,
    ocr_text        TEXT NOT NULL DEFAULT '',
    ocr_hits        JSONB NOT NULL DEFAULT '[]'::jsonb,
    detections      JSONB NOT NULL DEFAULT '[]'::jsonb,
    spot_states     JSONB NOT NULL DEFAULT '[]'::jsonb,
    caption         TEXT NOT NULL DEFAULT '',
    tags            JSONB NOT NULL DEFAULT '[]'::jsonb,
    vlm_called      BOOLEAN NOT NULL DEFAULT FALSE,
    trigger_reason  TEXT,
    embedding       vector(512),
    embedding_json  JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_frames_session_sec ON frames(session_id, sec);
CREATE INDEX IF NOT EXISTS idx_frames_video_sec ON frames(video_id, sec);
CREATE INDEX IF NOT EXISTS idx_frames_ocr_fts ON frames USING GIN (to_tsvector('english', ocr_text));
CREATE INDEX IF NOT EXISTS idx_frames_caption_fts ON frames USING GIN (to_tsvector('english', caption));

CREATE TABLE IF NOT EXISTS tracks (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL REFERENCES patrol_sessions(id) ON DELETE CASCADE,
    video_id        TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    track_id        TEXT NOT NULL,
    label           TEXT NOT NULL,
    attributes      JSONB NOT NULL DEFAULT '{}'::jsonb,
    first_seen_sec  INTEGER NOT NULL,
    last_seen_sec   INTEGER NOT NULL,
    total_dwell_sec INTEGER NOT NULL DEFAULT 0,
    entry_count     INTEGER NOT NULL DEFAULT 1,
    spot_ids        JSONB NOT NULL DEFAULT '[]'::jsonb,
    zone_ids        JSONB NOT NULL DEFAULT '[]'::jsonb,
    signature       TEXT,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (session_id, track_id)
);
CREATE INDEX IF NOT EXISTS idx_tracks_session ON tracks(session_id);

CREATE TABLE IF NOT EXISTS events (
    id            TEXT PRIMARY KEY,
    session_id    TEXT NOT NULL REFERENCES patrol_sessions(id) ON DELETE CASCADE,
    video_id      TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    frame_id      TEXT REFERENCES frames(id) ON DELETE SET NULL,
    frame_idx     INTEGER,
    sec           INTEGER NOT NULL,
    timestamp_iso TEXT,
    event_type    TEXT NOT NULL,
    spot_id       TEXT,
    spot_name     TEXT,
    zone_id       TEXT,
    track_id      TEXT,
    object_label  TEXT,
    severity      TEXT NOT NULL DEFAULT 'INFO',
    summary       TEXT NOT NULL,
    evidence_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_events_session_sec ON events(session_id, sec);
CREATE INDEX IF NOT EXISTS idx_events_spot ON events(spot_id);
CREATE INDEX IF NOT EXISTS idx_events_severity ON events(severity);

CREATE TABLE IF NOT EXISTS alert_rules (
    id                    TEXT PRIMARY KEY,
    name                  TEXT NOT NULL UNIQUE,
    description           TEXT NOT NULL DEFAULT '',
    enabled               BOOLEAN NOT NULL DEFAULT TRUE,
    severity              TEXT NOT NULL DEFAULT 'HIGH',
    zone_ids              JSONB NOT NULL DEFAULT '[]'::jsonb,
    spot_names            JSONB NOT NULL DEFAULT '[]'::jsonb,
    object_classes        JSONB NOT NULL DEFAULT '[]'::jsonb,
    time_window_start     TEXT,
    time_window_end       TEXT,
    min_dwell_sec         INTEGER,
    min_repeats           INTEGER,
    extra_object_flag     BOOLEAN NOT NULL DEFAULT FALSE,
    restricted_zone_only  BOOLEAN NOT NULL DEFAULT FALSE,
    ocr_keywords          JSONB NOT NULL DEFAULT '[]'::jsonb,
    cooldown_sec          INTEGER NOT NULL DEFAULT 30,
    recommended_action    TEXT NOT NULL DEFAULT '',
    notification_channels JSONB NOT NULL DEFAULT '["email","slack"]'::jsonb,
    source                TEXT NOT NULL DEFAULT 'db',
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alerts (
    id                   TEXT PRIMARY KEY,
    session_id           TEXT NOT NULL REFERENCES patrol_sessions(id) ON DELETE CASCADE,
    video_id             TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    rule_id              TEXT REFERENCES alert_rules(id) ON DELETE SET NULL,
    rule_name            TEXT,
    frame_id             TEXT REFERENCES frames(id) ON DELETE SET NULL,
    frame_idx            INTEGER,
    sec                  INTEGER NOT NULL,
    timestamp_iso        TEXT,
    zone_id              TEXT,
    spot_id              TEXT,
    spot_name            TEXT,
    track_id             TEXT,
    severity             TEXT NOT NULL DEFAULT 'MEDIUM',
    status               TEXT NOT NULL DEFAULT 'OPEN',
    title                TEXT NOT NULL,
    summary              TEXT NOT NULL,
    recommended_action   TEXT NOT NULL DEFAULT '',
    evidence_json        JSONB NOT NULL DEFAULT '{}'::jsonb,
    notification_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    acknowledged_at      TIMESTAMPTZ,
    resolved_at          TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_alerts_session_status ON alerts(session_id, status);
CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts(severity);

CREATE TABLE IF NOT EXISTS pipeline_metrics (
    id                   TEXT PRIMARY KEY,
    session_id           TEXT NOT NULL UNIQUE REFERENCES patrol_sessions(id) ON DELETE CASCADE,
    video_id             TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    strategy             TEXT NOT NULL DEFAULT 'hybrid',
    total_frames         INTEGER NOT NULL DEFAULT 0,
    vlm_calls_made       INTEGER NOT NULL DEFAULT 0,
    vlm_calls_skipped    INTEGER NOT NULL DEFAULT 0,
    vlm_saved_pct        DOUBLE PRECISION NOT NULL DEFAULT 0,
    ocr_hit_count        INTEGER NOT NULL DEFAULT 0,
    ocr_frames_with_hits INTEGER NOT NULL DEFAULT 0,
    event_count          INTEGER NOT NULL DEFAULT 0,
    alert_count          INTEGER NOT NULL DEFAULT 0,
    avg_frame_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
    total_latency_ms     DOUBLE PRECISION NOT NULL DEFAULT 0,
    est_cost_usd         DOUBLE PRECISION NOT NULL DEFAULT 0,
    recorded_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS benchmarks (
    id                  TEXT PRIMARY KEY,
    strategy            TEXT NOT NULL,
    video_id            TEXT NOT NULL,
    event_recall        DOUBLE PRECISION NOT NULL DEFAULT 0,
    alert_recall        DOUBLE PRECISION NOT NULL DEFAULT 0,
    false_positive_rate DOUBLE PRECISION NOT NULL DEFAULT 0,
    ocr_hit_rate        DOUBLE PRECISION NOT NULL DEFAULT 0,
    vlm_calls           INTEGER NOT NULL DEFAULT 0,
    vlm_saved_pct       DOUBLE PRECISION NOT NULL DEFAULT 0,
    est_cost_usd        DOUBLE PRECISION NOT NULL DEFAULT 0,
    avg_latency_ms      DOUBLE PRECISION NOT NULL DEFAULT 0,
    details_json        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_benchmarks_video ON benchmarks(video_id);
