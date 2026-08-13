-- V14: Create Conflicts Table
CREATE TABLE conflicts (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id        UUID            NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    attribute_id      UUID            REFERENCES product_attributes(id) ON DELETE SET NULL,
    job_id            UUID            REFERENCES jobs(id) ON DELETE SET NULL,
    attribute_name    VARCHAR(255)    NOT NULL,
    conflict_type     conflict_type   NOT NULL DEFAULT 'VALUE_MISMATCH',
    status            conflict_status NOT NULL DEFAULT 'OPEN',
    resolved_value    TEXT,
    resolution_method resolution_method,
    resolution_reason TEXT,
    resolved_by       UUID            REFERENCES users(id) ON DELETE SET NULL,
    resolved_at       TIMESTAMPTZ,
    created_at        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);
