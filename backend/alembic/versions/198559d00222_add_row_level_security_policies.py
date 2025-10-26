"""add_row_level_security_policies

Revision ID: 198559d00222
Revises: 80904e898035
Create Date: 2025-10-12 23:11:32.842154

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "198559d00222"
down_revision: Union[str, Sequence[str], None] = "80904e898035"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: Enable RLS and create policies for multi-tenancy."""

    # Create indexes for RLS performance optimization
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner);
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);
    """)

    # Enable Row-Level Security on sessions table
    op.execute("""
        ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
    """)

    # Enable Row-Level Security on messages table
    op.execute("""
        ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
    """)

    # Enable Row-Level Security on documents table
    op.execute("""
        ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
    """)

    # Enable Row-Level Security on chunks table
    op.execute("""
        ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
    """)

    # Create RLS policy for sessions: users can only access their own sessions
    op.execute("""
        CREATE POLICY sessions_isolation_policy ON sessions
        FOR ALL
        USING (
            user_id = current_setting('app.current_user_id', TRUE)::TEXT
            AND current_setting('app.current_user_id', TRUE) IS NOT NULL
            AND length(current_setting('app.current_user_id', TRUE)) > 0
        );
    """)

    # Create RLS policy for messages: users can only access messages from their sessions
    op.execute("""
        CREATE POLICY messages_isolation_policy ON messages
        FOR ALL
        USING (
            session_id IN (
                SELECT id FROM sessions
                WHERE user_id = current_setting('app.current_user_id', TRUE)::TEXT
            )
        );
    """)

    # Create RLS policy for documents: users can only access their own documents
    op.execute("""
        CREATE POLICY documents_isolation_policy ON documents
        FOR ALL
        USING (
            owner = current_setting('app.current_user_id', TRUE)::TEXT
            AND current_setting('app.current_user_id', TRUE) IS NOT NULL
            AND length(current_setting('app.current_user_id', TRUE)) > 0
        );
    """)

    # Create RLS policy for chunks: users can only access chunks from their documents
    op.execute("""
        CREATE POLICY chunks_isolation_policy ON chunks
        FOR ALL
        USING (
            document_id IN (
                SELECT id FROM documents
                WHERE owner = current_setting('app.current_user_id', TRUE)::TEXT
            )
        );
    """)

    # Create bypass policy for superuser/admin operations (when no user context is set)
    # This allows migrations and admin operations to work
    op.execute("""
        CREATE POLICY sessions_admin_policy ON sessions
        FOR ALL
        USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');
    """)

    op.execute("""
        CREATE POLICY messages_admin_policy ON messages
        FOR ALL
        USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');
    """)

    op.execute("""
        CREATE POLICY documents_admin_policy ON documents
        FOR ALL
        USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');
    """)

    op.execute("""
        CREATE POLICY chunks_admin_policy ON chunks
        FOR ALL
        USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');
    """)


def downgrade() -> None:
    """Downgrade schema: Remove RLS policies and disable RLS."""

    # Drop policies first
    op.execute("DROP POLICY IF EXISTS sessions_isolation_policy ON sessions;")
    op.execute("DROP POLICY IF EXISTS sessions_admin_policy ON sessions;")
    op.execute("DROP POLICY IF EXISTS messages_isolation_policy ON messages;")
    op.execute("DROP POLICY IF EXISTS messages_admin_policy ON messages;")
    op.execute("DROP POLICY IF EXISTS documents_isolation_policy ON documents;")
    op.execute("DROP POLICY IF EXISTS documents_admin_policy ON documents;")
    op.execute("DROP POLICY IF EXISTS chunks_isolation_policy ON chunks;")
    op.execute("DROP POLICY IF EXISTS chunks_admin_policy ON chunks;")

    # Disable RLS on tables
    op.execute("ALTER TABLE sessions DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE messages DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE documents DISABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE chunks DISABLE ROW LEVEL SECURITY;")

    # Drop indexes
    op.execute("DROP INDEX IF EXISTS idx_sessions_user_id;")
    op.execute("DROP INDEX IF EXISTS idx_messages_session_id;")
    op.execute("DROP INDEX IF EXISTS idx_documents_owner;")
    op.execute("DROP INDEX IF EXISTS idx_chunks_document_id;")
