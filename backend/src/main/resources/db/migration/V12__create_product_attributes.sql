-- V12: Create Product Attributes Table (dynamic attribute model)
CREATE TABLE product_attributes (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id        UUID              NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    job_id            UUID              REFERENCES jobs(id) ON DELETE SET NULL,
    attribute_name    VARCHAR(255)      NOT NULL,
    normalized_name   VARCHAR(255)      NOT NULL,
    value_text        TEXT,
    value_number      DOUBLE PRECISION,
    value_unit        VARCHAR(50),
    value_json        JSONB,
    status            attribute_status  NOT NULL DEFAULT 'UNVERIFIED',
    confidence        DOUBLE PRECISION,
    validation_status validation_status DEFAULT 'NOT_CHECKED',
    created_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW()
);
