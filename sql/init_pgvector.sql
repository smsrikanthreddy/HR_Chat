-- Run this in Supabase SQL Editor if you prefer manual schema setup.
-- (backend/vector_store.py also runs these statements automatically on ingest.)

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS hr_documents (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding VECTOR(384) NOT NULL,
    search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS hr_documents_embedding_idx
    ON hr_documents
    USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS hr_documents_search_vector_idx
    ON hr_documents
    USING gin (search_vector);

-- Enable Row Level Security (RLS) on exposed public table
ALTER TABLE hr_documents ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'hr_documents'
          AND policyname = 'Authenticated users can read hr_documents'
    ) THEN
        CREATE POLICY "Authenticated users can read hr_documents"
            ON hr_documents
            FOR SELECT
            TO authenticated
            USING (true);
    END IF;
END $$;
