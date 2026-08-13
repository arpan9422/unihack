-- V18: Add Foreign Key Constraint from products.current_job_id to jobs.id
-- This resolves the circular dependency: products.current_job_id -> jobs.id
-- and jobs.product_id -> products.id by adding the FK after both tables exist.
ALTER TABLE products
    ADD CONSTRAINT fk_products_current_job
    FOREIGN KEY (current_job_id) REFERENCES jobs(id) ON DELETE SET NULL;
