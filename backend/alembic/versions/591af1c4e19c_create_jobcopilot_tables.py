"""create_jobcopilot_tables

Revision ID: 591af1c4e19c
Revises: 198559d00222
Create Date: 2025-10-13 22:01:31.917427

Creates the core JobCopilot tables for user profiles, document management,
RAG chunks/embeddings, and generation tracking. Includes RLS policies
for multi-tenant data isolation using Supabase Auth.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "591af1c4e19c"
down_revision: Union[str, Sequence[str], None] = "198559d00222"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: Create JobCopilot tables and RLS policies."""

    # Rename existing template tables and indexes to avoid conflicts
    # These are from llm-agent-template and not used by JobCopilot
    op.execute("ALTER TABLE IF EXISTS documents RENAME TO template_documents")
    op.execute("ALTER TABLE IF EXISTS chunks RENAME TO template_chunks")
    op.execute(
        "ALTER INDEX IF EXISTS ix_documents_created_at RENAME TO ix_template_documents_created_at"
    )
    op.execute(
        "ALTER INDEX IF EXISTS ix_documents_checksum RENAME TO ix_template_documents_checksum"
    )
    op.execute("ALTER INDEX IF EXISTS ix_documents_owner RENAME TO ix_template_documents_owner")
    op.execute(
        "ALTER INDEX IF EXISTS ix_chunks_document_id RENAME TO ix_template_chunks_document_id"
    )
    op.execute(
        "ALTER INDEX IF EXISTS ix_chunks_document_span RENAME TO ix_template_chunks_document_span"
    )
    op.execute("ALTER INDEX IF EXISTS ix_chunks_embedding RENAME TO ix_template_chunks_embedding")

    # Create auth schema, roles, and mock functions for local development
    # In production with Supabase, these already exist
    op.execute("""
        DO $$
        BEGIN
            -- Create service_role for RLS bypass (local dev only)
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                CREATE ROLE service_role NOLOGIN;
                GRANT postgres TO service_role;
            END IF;

            -- Create auth schema if it doesn't exist
            IF NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
                CREATE SCHEMA auth;
            END IF;

            -- Create mock uid() function for local development
            -- Returns the value from app.current_user_id runtime parameter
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
    """)

    # Create profiles table
    op.create_table(
        "profiles",
        sa.Column("id", sa.UUID, primary_key=True),
        sa.Column("plan", sa.String(50), nullable=False, server_default="registered"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # Add constraint for valid plan values
    op.execute("""
        ALTER TABLE profiles ADD CONSTRAINT check_valid_plan
        CHECK (plan IN ('registered', 'subscribed', 'premium'))
    """)

    # Create documents table
    op.create_table(
        "documents",
        sa.Column("id", sa.UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID, nullable=False, index=True),
        sa.Column("file_name", sa.String(500), nullable=False),
        sa.Column("storage_path", sa.Text, nullable=False),
        sa.Column("mime", sa.String(200), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, index=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="uploaded", index=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            index=True,
        ),
    )

    # Add constraint for document status
    op.execute("""
        ALTER TABLE documents ADD CONSTRAINT check_valid_status
        CHECK (status IN ('uploaded', 'indexed', 'failed'))
    """)

    # Create chunks table
    op.create_table(
        "chunks",
        sa.Column("id", sa.UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "document_id",
            sa.UUID,
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("user_id", sa.UUID, nullable=False, index=True),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # Create composite index for document_id + chunk_index
    op.create_index("ix_chunks_document_chunk", "chunks", ["document_id", "chunk_index"])

    # Create embeddings table
    op.create_table(
        "embeddings",
        sa.Column("id", sa.UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "chunk_id",
            sa.UUID,
            sa.ForeignKey("chunks.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
            index=True,
        ),
        sa.Column("user_id", sa.UUID, nullable=False, index=True),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # Create vector index for embeddings (using ivfflat for approximate search)
    op.execute(
        "CREATE INDEX ix_embeddings_vector ON embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )

    # Create generations table
    op.create_table(
        "generations",
        sa.Column("id", sa.UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID, nullable=False, index=True),
        sa.Column("job_title", sa.String(500), nullable=True),
        sa.Column("job_description", sa.Text, nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_tokens", sa.Integer, nullable=True),
        sa.Column("completion_tokens", sa.Integer, nullable=True),
        sa.Column("output_text", sa.Text, nullable=False),
        sa.Column("pdf_storage_path", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            index=True,
        ),
    )

    # Create composite index for user_id + created_at (for quota queries)
    op.create_index("ix_generations_user_created", "generations", ["user_id", "created_at"])

    # Enable Row-Level Security on all JobCopilot tables
    op.execute("ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE embeddings ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE generations ENABLE ROW LEVEL SECURITY;")

    # Create RLS policy for profiles: users can only access their own profile
    op.execute("""
        CREATE POLICY profiles_isolation_policy ON profiles
        FOR ALL
        USING (id = auth.uid());
    """)

    # Create RLS policy for documents: users can only access their own documents
    op.execute("""
        CREATE POLICY documents_isolation_policy ON documents
        FOR ALL
        USING (user_id = auth.uid());
    """)

    # Create RLS policy for chunks: users can only access chunks from their documents
    op.execute("""
        CREATE POLICY chunks_isolation_policy ON chunks
        FOR ALL
        USING (user_id = auth.uid());
    """)

    # Create RLS policy for embeddings: users can only access their embeddings
    op.execute("""
        CREATE POLICY embeddings_isolation_policy ON embeddings
        FOR ALL
        USING (user_id = auth.uid());
    """)

    # Create RLS policy for generations: users can only access their generations
    op.execute("""
        CREATE POLICY generations_isolation_policy ON generations
        FOR ALL
        USING (user_id = auth.uid());
    """)

    # Create bypass policies for service role (when using service_role key)
    # This allows backend operations to work without user context
    op.execute("""
        CREATE POLICY profiles_service_role_policy ON profiles
        FOR ALL
        TO service_role
        USING (true);
    """)

    op.execute("""
        CREATE POLICY documents_service_role_policy ON documents
        FOR ALL
        TO service_role
        USING (true);
    """)

    op.execute("""
        CREATE POLICY chunks_service_role_policy ON chunks
        FOR ALL
        TO service_role
        USING (true);
    """)

    op.execute("""
        CREATE POLICY embeddings_service_role_policy ON embeddings
        FOR ALL
        TO service_role
        USING (true);
    """)

    op.execute("""
        CREATE POLICY generations_service_role_policy ON generations
        FOR ALL
        TO service_role
        USING (true);
    """)


def downgrade() -> None:
    """Downgrade schema: Remove JobCopilot tables and RLS policies."""

    # Drop RLS policies first
    op.execute("DROP POLICY IF EXISTS profiles_isolation_policy ON profiles;")
    op.execute("DROP POLICY IF EXISTS profiles_service_role_policy ON profiles;")
    op.execute("DROP POLICY IF EXISTS documents_isolation_policy ON documents;")
    op.execute("DROP POLICY IF EXISTS documents_service_role_policy ON documents;")
    op.execute("DROP POLICY IF EXISTS chunks_isolation_policy ON chunks;")
    op.execute("DROP POLICY IF EXISTS chunks_service_role_policy ON chunks;")
    op.execute("DROP POLICY IF EXISTS embeddings_isolation_policy ON embeddings;")
    op.execute("DROP POLICY IF EXISTS embeddings_service_role_policy ON embeddings;")
    op.execute("DROP POLICY IF EXISTS generations_isolation_policy ON generations;")
    op.execute("DROP POLICY IF EXISTS generations_service_role_policy ON generations;")

    # Disable RLS
    op.execute("ALTER TABLE profiles DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE documents DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE chunks DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE embeddings DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE generations DISABLE ROW LEVEL SECURITY;")

    # Drop tables (cascade will handle foreign keys and indexes)
    op.drop_table("generations")
    op.drop_table("embeddings")
    op.drop_table("chunks")
    op.drop_table("documents")
    op.drop_table("profiles")

    # Restore renamed template tables and indexes
    op.execute("ALTER TABLE IF EXISTS template_documents RENAME TO documents")
    op.execute("ALTER TABLE IF EXISTS template_chunks RENAME TO chunks")
    op.execute(
        "ALTER INDEX IF EXISTS ix_template_documents_created_at RENAME TO ix_documents_created_at"
    )
    op.execute(
        "ALTER INDEX IF EXISTS ix_template_documents_checksum RENAME TO ix_documents_checksum"
    )
    op.execute("ALTER INDEX IF EXISTS ix_template_documents_owner RENAME TO ix_documents_owner")
    op.execute(
        "ALTER INDEX IF EXISTS ix_template_chunks_document_id RENAME TO ix_chunks_document_id"
    )
    op.execute(
        "ALTER INDEX IF EXISTS ix_template_chunks_document_span RENAME TO ix_chunks_document_span"
    )
    op.execute("ALTER INDEX IF EXISTS ix_template_chunks_embedding RENAME TO ix_chunks_embedding")

    # Clean up auth schema and service_role if created by this migration (local dev only)
    # In Supabase production, these should remain
    op.execute("""
        DO $$
        BEGIN
            -- Drop auth schema components
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth') THEN
                DROP FUNCTION IF EXISTS auth.uid();
                -- Only drop schema if it's empty
                IF NOT EXISTS (
                    SELECT 1 FROM pg_proc WHERE pronamespace = (SELECT oid FROM pg_namespace WHERE nspname = 'auth')
                ) THEN
                    DROP SCHEMA IF EXISTS auth;
                END IF;
            END IF;

            -- Drop service_role if it exists (local dev only)
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                DROP ROLE service_role;
            END IF;
        END
        $$;
    """)
