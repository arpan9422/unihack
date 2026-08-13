-- V15: Create Conflict Candidates Table
CREATE TABLE conflict_candidates (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conflict_id       UUID              NOT NULL REFERENCES conflicts(id) ON DELETE CASCADE,
    source_id         UUID              REFERENCES sources(id) ON DELETE SET NULL,
    evidence_id       UUID              REFERENCES attribute_evidence(id) ON DELETE SET NULL,
    value_text        TEXT,
    value_number      DOUBLE PRECISION,
    unit              VARCHAR(50),
    confidence        DOUBLE PRECISION,
    source_url        VARCHAR(2048),
    snippet           TEXT,
    extraction_method extraction_method,
    is_selected       BOOLEAN           DEFAULT FALSE,
    created_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW()
);
