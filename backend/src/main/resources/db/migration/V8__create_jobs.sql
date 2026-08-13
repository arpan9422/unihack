-- V8: Create Jobs Table
CREATE TABLE jobs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id      UUID           NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    project_id      UUID           NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    job_type        job_type       NOT NULL DEFAULT 'FULL_ENRICHMENT',
    status          job_status     NOT NULL DEFAULT 'QUEUED',
    current_stage   pipeline_stage,
    progress        INTEGER        DEFAULT 0,
    input_snapshot  JSONB,
    result_summary  JSONB,
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    error_message   TEXT,
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);
