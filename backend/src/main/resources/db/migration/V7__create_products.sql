-- V7: Create Products Table
-- current_job_id column is added here but the FK to jobs is deferred to V18
CREATE TABLE products (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id         UUID             NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    product_name       VARCHAR(255)     NOT NULL,
    brand              VARCHAR(255),
    manufacturer       VARCHAR(255),
    model_number       VARCHAR(255),
    category           VARCHAR(255),
    description        TEXT,
    sku_or_id          VARCHAR(255),
    status             product_status   NOT NULL DEFAULT 'DRAFT',
    current_job_id     UUID,
    overall_confidence DOUBLE PRECISION,
    created_at         TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ      NOT NULL DEFAULT NOW()
);
