-- V11: Create Documents Table
CREATE TABLE documents (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id     UUID            NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    source_id      UUID            REFERENCES sources(id) ON DELETE SET NULL,
    job_id         UUID            REFERENCES jobs(id) ON DELETE SET NULL,
    file_name      VARCHAR(512)    NOT NULL,
    document_type  document_type   NOT NULL,
    storage_path   VARCHAR(1024),
    status         document_status NOT NULL DEFAULT 'DISCOVERED',
    file_size      BIGINT,
    mime_type      VARCHAR(255),
    content_hash   VARCHAR(128),
    created_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);
