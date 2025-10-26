"""drop_template_rag_tables

Revision ID: a1b2c3d4e5f6
Revises: df198be220c5
Create Date: 2025-01-17 00:00:00.000000

Drops the unused template RAG tables (template_documents, template_chunks)
that were renamed from the original llm-agent-template schema.
The JobCopilot app now uses the new documents/chunks/embeddings schema.
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "df198be220c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop template RAG tables."""

    # Drop template_chunks table (and its indexes)
    op.execute("DROP TABLE IF EXISTS template_chunks CASCADE")

    # Drop template_documents table
    op.execute("DROP TABLE IF EXISTS template_documents CASCADE")


def downgrade() -> None:
    """Recreate template tables (not fully implemented - would lose data)."""

    # Note: This downgrade is a stub. If you truly need to rollback,
    # you would need to recreate the tables with their original schema.
    # For now, we just log a warning.
    print("WARNING: Downgrade from a1b2c3d4e5f6 does not recreate template tables.")
    print("The template_documents and template_chunks tables will not be restored.")
