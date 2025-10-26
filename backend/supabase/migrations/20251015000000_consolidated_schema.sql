-- Consolidated JobCopilot Schema Migration
-- Combines all Alembic migrations into a single Supabase migration
-- Based on migrations: 3c5dd9f553ae, 4d432c359919, 80904e898035, 198559d00222, 591af1c4e19c, df198be220c5

-- ============================================================================
-- EXTENSIONS
-- ============================================================================

-- Enable pgvector extension for embeddings
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================================
-- AUTH SCHEMA (for Supabase compatibility)
-- ============================================================================

-- In Supabase, auth.uid() is provided automatically
-- This section ensures compatibility with local development

DO $$
BEGIN
    -- Create auth schema if it doesn't exist (local dev only)
    IF NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
        CREATE SCHEMA auth;
    END IF;

    -- Create mock uid() function for local development
    -- In Supabase production, this function already exists
    IF NOT EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'uid' AND pronamespace = (SELECT oid FROM pg_namespace WHERE nspname = 'auth')) THEN
        CREATE FUNCTION auth.uid() RETURNS uuid AS $func$
        BEGIN
            RETURN COALESCE(
                NULLIF(current_setting('app.current_user_id', TRUE), '')::uuid,
                NULL
            );
        END;
        $func$ LANGUAGE plpgsql STABLE;
    END IF;
END
$$;

-- ============================================================================
-- TEMPLATE TABLES (from llm-agent-template - kept for backward compatibility)
-- ============================================================================

-- Rename existing documents table to template_documents if it exists
-- This handles the case where the old migration partially created tables
DO $$
BEGIN
  -- Check if documents table exists and doesn't have user_id column
  IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'documents')
     AND NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'documents' AND column_name = 'user_id') THEN
    -- Rename to template_documents
    ALTER TABLE documents RENAME TO template_documents;

    -- Rename indexes
    ALTER INDEX IF EXISTS idx_documents_owner RENAME TO idx_template_documents_owner;
    ALTER INDEX IF EXISTS idx_documents_checksum RENAME TO idx_template_documents_checksum;
    ALTER INDEX IF EXISTS idx_documents_created_at RENAME TO idx_template_documents_created_at;
  END IF;

  -- Rename chunks table if needed
  IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'chunks')
     AND NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'chunks' AND column_name = 'user_id') THEN
    ALTER TABLE chunks RENAME TO template_chunks;

    -- Rename indexes
    ALTER INDEX IF EXISTS idx_chunks_document_id RENAME TO idx_template_chunks_document_id;
    ALTER INDEX IF EXISTS idx_chunks_span_idx RENAME TO idx_template_chunks_span_idx;
    ALTER INDEX IF EXISTS idx_chunks_document_span RENAME TO idx_template_chunks_document_span;
    ALTER INDEX IF EXISTS idx_chunks_embedding RENAME TO idx_template_chunks_embedding;
  END IF;
END
$$;

-- Create template_documents if it doesn't exist
CREATE TABLE IF NOT EXISTS template_documents (
  id VARCHAR(255) PRIMARY KEY,
  owner VARCHAR(255),
  title VARCHAR(500),
  source_type VARCHAR(50) NOT NULL,
  source_uri TEXT,
  storage_uri TEXT,
  checksum VARCHAR(64) NOT NULL,
  metadata_json TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_template_documents_owner ON template_documents(owner);
CREATE INDEX IF NOT EXISTS idx_template_documents_checksum ON template_documents(checksum);
CREATE INDEX IF NOT EXISTS idx_template_documents_created_at ON template_documents(created_at);

CREATE TABLE IF NOT EXISTS template_chunks (
  id SERIAL PRIMARY KEY,
  document_id VARCHAR(255) NOT NULL REFERENCES template_documents(id) ON DELETE CASCADE,
  text TEXT NOT NULL,
  embedding vector(1536),
  span_start INTEGER NOT NULL DEFAULT 0,
  span_end INTEGER NOT NULL DEFAULT 0,
  span_idx INTEGER NOT NULL DEFAULT 0,
  token_count INTEGER,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_template_chunks_document_id ON template_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_template_chunks_span_idx ON template_chunks(span_idx);
CREATE INDEX IF NOT EXISTS idx_template_chunks_document_span ON template_chunks(document_id, span_idx);
CREATE INDEX IF NOT EXISTS idx_template_chunks_embedding ON template_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- ============================================================================
-- CHAT SYSTEM TABLES (sessions and messages)
-- ============================================================================

-- Sessions table for chat conversations
CREATE TABLE IF NOT EXISTS sessions (
  id VARCHAR(255) PRIMARY KEY,
  user_id VARCHAR(255),
  started_at TIMESTAMP DEFAULT NOW() NOT NULL,
  last_active TIMESTAMP DEFAULT NOW() NOT NULL,
  settings TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);

-- Messages table for chat messages within sessions
CREATE TABLE IF NOT EXISTS messages (
  id SERIAL PRIMARY KEY,
  session_id VARCHAR(255) NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  role VARCHAR(20) NOT NULL,
  content TEXT NOT NULL,
  token_count INTEGER,
  model VARCHAR(100),
  finish_reason VARCHAR(50),
  created_at TIMESTAMP DEFAULT NOW() NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);
CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at);
CREATE INDEX IF NOT EXISTS idx_messages_session_created ON messages(session_id, created_at);

-- ============================================================================
-- JOBCOPILOT CORE TABLES
-- ============================================================================

-- Profiles table for user settings and plan management
CREATE TABLE IF NOT EXISTS profiles (
  id UUID PRIMARY KEY,
  plan VARCHAR(50) NOT NULL DEFAULT 'registered',
  created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
  CONSTRAINT check_valid_plan CHECK (plan IN ('registered', 'subscribed', 'premium'))
);

-- Documents table for uploaded files
CREATE TABLE IF NOT EXISTS documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  file_name VARCHAR(500) NOT NULL,
  storage_path TEXT NOT NULL,
  mime VARCHAR(200) NOT NULL,
  size_bytes BIGINT NOT NULL,
  sha256 VARCHAR(64) NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'uploaded',
  created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
  CONSTRAINT check_valid_status CHECK (status IN ('uploaded', 'indexed', 'failed'))
);

CREATE INDEX IF NOT EXISTS idx_documents_user_id ON documents(user_id);
CREATE INDEX IF NOT EXISTS idx_documents_sha256 ON documents(sha256);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at);

-- Chunks table for document text chunks
CREATE TABLE IF NOT EXISTS chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  user_id UUID NOT NULL,
  chunk_index INTEGER NOT NULL,
  text TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_user_id ON chunks(user_id);
CREATE INDEX IF NOT EXISTS idx_chunks_document_chunk ON chunks(document_id, chunk_index);

-- Embeddings table for vector search
CREATE TABLE IF NOT EXISTS embeddings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chunk_id UUID NOT NULL REFERENCES chunks(id) ON DELETE CASCADE UNIQUE,
  user_id UUID NOT NULL,
  embedding vector(1536) NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_embeddings_chunk_id ON embeddings(chunk_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_user_id ON embeddings(user_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_vector ON embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Generations table for tracking AI generations (cover letters, resumes, etc.)
CREATE TABLE IF NOT EXISTS generations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  job_title VARCHAR(500),
  job_description TEXT NOT NULL,
  model VARCHAR(100) NOT NULL,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  output_text TEXT NOT NULL,
  pdf_storage_path TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_generations_user_id ON generations(user_id);
CREATE INDEX IF NOT EXISTS idx_generations_created_at ON generations(created_at);
CREATE INDEX IF NOT EXISTS idx_generations_user_created ON generations(user_id, created_at);

-- ============================================================================
-- ROW-LEVEL SECURITY (RLS) POLICIES
-- ============================================================================

-- Enable RLS on chat system tables
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;

-- Enable RLS on JobCopilot tables
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE embeddings ENABLE ROW LEVEL SECURITY;
ALTER TABLE generations ENABLE ROW LEVEL SECURITY;

-- ============================================================================
-- RLS POLICIES - Chat System (using app.current_user_id for compatibility)
-- ============================================================================

-- Sessions: users can only access their own sessions
CREATE POLICY sessions_isolation_policy ON sessions
FOR ALL
USING (
  user_id = current_setting('app.current_user_id', TRUE)::TEXT
  AND current_setting('app.current_user_id', TRUE) IS NOT NULL
  AND length(current_setting('app.current_user_id', TRUE)) > 0
);

-- Messages: users can only access messages from their sessions
CREATE POLICY messages_isolation_policy ON messages
FOR ALL
USING (
  session_id IN (
    SELECT id FROM sessions
    WHERE user_id = current_setting('app.current_user_id', TRUE)::TEXT
  )
);

-- Admin bypass policies for chat system (when no user context is set)
CREATE POLICY sessions_admin_policy ON sessions
FOR ALL
USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');

CREATE POLICY messages_admin_policy ON messages
FOR ALL
USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');

-- ============================================================================
-- RLS POLICIES - JobCopilot Core (using auth.uid() for Supabase)
-- ============================================================================

-- Profiles: users can only access their own profile
CREATE POLICY profiles_isolation_policy ON profiles
FOR ALL
USING (id = auth.uid());

-- Documents: users can only access their own documents
CREATE POLICY documents_isolation_policy ON documents
FOR ALL
USING (user_id = auth.uid());

-- Chunks: users can only access their own chunks
CREATE POLICY chunks_isolation_policy ON chunks
FOR ALL
USING (user_id = auth.uid());

-- Embeddings: users can only access their own embeddings
CREATE POLICY embeddings_isolation_policy ON embeddings
FOR ALL
USING (user_id = auth.uid());

-- Generations: users can only access their own generations
CREATE POLICY generations_isolation_policy ON generations
FOR ALL
USING (user_id = auth.uid());

-- ============================================================================
-- SERVICE ROLE BYPASS POLICIES (for backend operations)
-- ============================================================================

-- Create service_role if it doesn't exist (local dev only)
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN;
    GRANT postgres TO service_role;
  END IF;
END
$$;

-- Service role bypass policies for JobCopilot tables
CREATE POLICY profiles_service_role_policy ON profiles
FOR ALL
TO service_role
USING (true);

CREATE POLICY documents_service_role_policy ON documents
FOR ALL
TO service_role
USING (true);

CREATE POLICY chunks_service_role_policy ON chunks
FOR ALL
TO service_role
USING (true);

CREATE POLICY embeddings_service_role_policy ON embeddings
FOR ALL
TO service_role
USING (true);

CREATE POLICY generations_service_role_policy ON generations
FOR ALL
TO service_role
USING (true);
