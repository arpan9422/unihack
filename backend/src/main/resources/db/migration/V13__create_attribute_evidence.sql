-- V13: Create Attribute Evidence Table (field-level provenance)
CREATE TABLE attribute_evidence (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    attribute_id      UUID              NOT NULL REFERENCES product_attributes(id) ON DELETE CASCADE,
    source_id         UUID              REFERENCES sources(id) ON DELETE SET NULL,
    document_id       UUID              REFERENCES documents(id) ON DELETE SET NULL,
    job_id            UUID              REFERENCES jobs(id) ON DELETE SET NULL,
    source_url        VARCHAR(2048),
    snippet           TEXT,
    page_number       INTEGER,
    extraction_method extraction_method DEFAULT 'WEB_EXTRACTION',
    confidence        DOUBLE PRECISION,
    created_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW()
);
