-- V9: Create Job Events Table (append-only event history)
CREATE TABLE job_events (
    id          BIGSERIAL PRIMARY KEY,
    job_id      UUID           NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    event_type  VARCHAR(100)   NOT NULL,
    stage       pipeline_stage,
    progress    INTEGER,
    message     TEXT,
    payload     JSONB,
    created_at  TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);
