"""fix_drop_old_rls_policies

Revision ID: df198be220c5
Revises: 591af1c4e19c
Create Date: 2025-10-14 22:20:33.957518

Drops old RLS policies from template tables that conflict with new JobCopilot tables.
The old migration (198559d00222) created policies for template_documents that referenced
an 'owner' column, but the new documents table uses 'user_id'.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'df198be220c5'
down_revision: Union[str, Sequence[str], None] = '591af1c4e19c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop old RLS policies from template tables that conflict with new JobCopilot tables."""

    # Drop old policies from template_documents (renamed from documents in B4 migration)
    # These policies referenced 'owner' column which doesn't exist in new documents table
    op.execute("DROP POLICY IF EXISTS documents_isolation_policy ON template_documents;")
    op.execute("DROP POLICY IF EXISTS documents_admin_policy ON template_documents;")

    # Drop old policies from template_chunks (renamed from chunks in B4 migration)
    op.execute("DROP POLICY IF EXISTS chunks_isolation_policy ON template_chunks;")
    op.execute("DROP POLICY IF EXISTS chunks_admin_policy ON template_chunks;")

    # Note: The new JobCopilot tables (documents, chunks, etc.) already have correct policies
    # created in the 591af1c4e19c migration that use user_id and auth.uid()


def downgrade() -> None:
    """Recreate old RLS policies on template tables."""

    # Recreate policies on template_documents
    op.execute("""
        CREATE POLICY documents_isolation_policy ON template_documents
        FOR ALL
        USING (
            owner = current_setting('app.current_user_id', TRUE)::TEXT
            AND current_setting('app.current_user_id', TRUE) IS NOT NULL
            AND length(current_setting('app.current_user_id', TRUE)) > 0
        );
    """)

    op.execute("""
        CREATE POLICY documents_admin_policy ON template_documents
        FOR ALL
        USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');
    """)

    # Recreate policies on template_chunks
    op.execute("""
        CREATE POLICY chunks_isolation_policy ON template_chunks
        FOR ALL
        USING (
            document_id IN (
                SELECT id FROM template_documents
                WHERE owner = current_setting('app.current_user_id', TRUE)::TEXT
            )
        );
    """)

    op.execute("""
        CREATE POLICY chunks_admin_policy ON template_chunks
        FOR ALL
        USING (current_setting('app.current_user_id', TRUE) IS NULL OR current_setting('app.current_user_id', TRUE) = '');
    """)
