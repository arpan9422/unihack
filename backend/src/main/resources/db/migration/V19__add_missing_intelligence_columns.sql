-- Add missing columns for intelligence parsing mapping
ALTER TABLE conflict_candidates ADD COLUMN value_unit VARCHAR(255);
ALTER TABLE conflict_candidates ADD COLUMN value_json TEXT;
ALTER TABLE sources ADD COLUMN name VARCHAR(255);
ALTER TABLE sources ADD COLUMN trust_score INTEGER;
ALTER TABLE documents ADD COLUMN url VARCHAR(1024);
ALTER TABLE conflicts ADD COLUMN normalized_name VARCHAR(255);
ALTER TABLE conflicts ADD COLUMN description TEXT;
