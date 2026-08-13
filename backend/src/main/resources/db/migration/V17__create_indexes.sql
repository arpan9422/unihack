-- V17: Create Indexes for Foreign Keys and Query Filtering

-- organization_members
CREATE INDEX idx_org_members_organization ON organization_members(organization_id);
CREATE INDEX idx_org_members_user         ON organization_members(user_id);

-- projects
CREATE INDEX idx_projects_organization ON projects(organization_id);

-- products
CREATE INDEX idx_products_project        ON products(project_id);
CREATE INDEX idx_products_status         ON products(status);
CREATE INDEX idx_products_current_job    ON products(current_job_id);

-- jobs
CREATE INDEX idx_jobs_product  ON jobs(product_id);
CREATE INDEX idx_jobs_project  ON jobs(project_id);
CREATE INDEX idx_jobs_status   ON jobs(status);

-- job_events
CREATE INDEX idx_job_events_job        ON job_events(job_id);
CREATE INDEX idx_job_events_created_at ON job_events(created_at);

-- sources
CREATE INDEX idx_sources_product ON sources(product_id);
CREATE INDEX idx_sources_job     ON sources(job_id);

-- documents
CREATE INDEX idx_documents_product ON documents(product_id);
CREATE INDEX idx_documents_source  ON documents(source_id);
CREATE INDEX idx_documents_job     ON documents(job_id);

-- product_attributes
CREATE INDEX idx_product_attributes_product         ON product_attributes(product_id);
CREATE INDEX idx_product_attributes_job             ON product_attributes(job_id);
CREATE INDEX idx_product_attributes_normalized_name ON product_attributes(normalized_name);
CREATE INDEX idx_product_attributes_status          ON product_attributes(status);

-- attribute_evidence
CREATE INDEX idx_attribute_evidence_attribute ON attribute_evidence(attribute_id);
CREATE INDEX idx_attribute_evidence_source    ON attribute_evidence(source_id);
CREATE INDEX idx_attribute_evidence_document  ON attribute_evidence(document_id);

-- conflicts
CREATE INDEX idx_conflicts_product   ON conflicts(product_id);
CREATE INDEX idx_conflicts_attribute ON conflicts(attribute_id);
CREATE INDEX idx_conflicts_status    ON conflicts(status);
CREATE INDEX idx_conflicts_job       ON conflicts(job_id);

-- conflict_candidates
CREATE INDEX idx_conflict_candidates_conflict ON conflict_candidates(conflict_id);
CREATE INDEX idx_conflict_candidates_source   ON conflict_candidates(source_id);

-- reports
CREATE INDEX idx_reports_product ON reports(product_id);
CREATE INDEX idx_reports_project ON reports(project_id);
CREATE INDEX idx_reports_job     ON reports(job_id);
CREATE INDEX idx_reports_status  ON reports(status);
