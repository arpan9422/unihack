-- V10: Create Sources Table
CREATE TABLE sources (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id        UUID             NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    job_id            UUID             REFERENCES jobs(id) ON DELETE SET NULL,
    url               VARCHAR(2048)    NOT NULL,
    source_type       source_type      NOT NULL,
    title             VARCHAR(512),
    domain_name       VARCHAR(255),
    reliability_score DOUBLE PRECISION,
    content_hash      VARCHAR(128),
    metadata          JSONB,
    created_at        TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ      NOT NULL DEFAULT NOW()
);
