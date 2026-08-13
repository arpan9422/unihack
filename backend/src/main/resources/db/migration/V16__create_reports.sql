-- V16: Create Reports Table
CREATE TABLE reports (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id    UUID          REFERENCES products(id) ON DELETE SET NULL,
    project_id    UUID          REFERENCES projects(id) ON DELETE SET NULL,
    job_id        UUID          REFERENCES jobs(id) ON DELETE SET NULL,
    report_type   report_type   NOT NULL DEFAULT 'COMPLIANCE',
    report_format report_format NOT NULL DEFAULT 'PDF',
    status        report_status NOT NULL DEFAULT 'PENDING',
    storage_path  VARCHAR(1024),
    file_size     BIGINT,
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
