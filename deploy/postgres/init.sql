CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Phase 2 will switch to a custom PostgreSQL image that also ships
-- zhparser / pg_bigm for Chinese full-text search.
