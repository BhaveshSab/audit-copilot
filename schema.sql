-- Dedicated copilot database. Never run against production without review.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS copilot_clause (
  id text PRIMARY KEY,
  title text NOT NULL,
  body text NOT NULL,
  source text NOT NULL,
  version text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  department text,
  jurisdiction text,
  effective_from date,
  effective_to date,
  embedding_model text NOT NULL,
  embedding vector(1536) NOT NULL,
  search tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || body)) STORED
);
ALTER TABLE copilot_clause ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true;
ALTER TABLE copilot_clause ADD COLUMN IF NOT EXISTS department text;
ALTER TABLE copilot_clause ADD COLUMN IF NOT EXISTS jurisdiction text;
ALTER TABLE copilot_clause ADD COLUMN IF NOT EXISTS effective_from date;
ALTER TABLE copilot_clause ADD COLUMN IF NOT EXISTS effective_to date;
CREATE INDEX IF NOT EXISTS copilot_clause_scope_dates
  ON copilot_clause (active, department, jurisdiction, effective_from, effective_to);
CREATE INDEX IF NOT EXISTS copilot_clause_search ON copilot_clause USING gin(search);
CREATE INDEX IF NOT EXISTS copilot_clause_embedding ON copilot_clause USING hnsw(embedding vector_cosine_ops);
