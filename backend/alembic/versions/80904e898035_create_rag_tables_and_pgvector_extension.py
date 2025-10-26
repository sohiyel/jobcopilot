"""create_rag_tables_and_pgvector_extension

Revision ID: 80904e898035
Revises: 4d432c359919
Create Date: 2025-10-08 13:33:36.837527

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "80904e898035"
down_revision: Union[str, Sequence[str], None] = "4d432c359919"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Enable pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Create documents table
    op.create_table(
        "documents",
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("owner", sa.String(255), nullable=True, index=True),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("source_uri", sa.Text, nullable=True),
        sa.Column("storage_uri", sa.Text, nullable=True),
        sa.Column("checksum", sa.String(64), nullable=False, index=True),
        sa.Column("metadata_json", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), index=True),
    )

    # Create chunks table
    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "document_id",
            sa.String(255),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", Vector(1536), nullable=True),
        sa.Column("span_start", sa.Integer, nullable=False, server_default="0"),
        sa.Column("span_end", sa.Integer, nullable=False, server_default="0"),
        sa.Column("span_idx", sa.Integer, nullable=False, server_default="0", index=True),
        sa.Column("token_count", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    # Create composite index for document_id + span_idx
    op.create_index("ix_chunks_document_span", "chunks", ["document_id", "span_idx"])

    # Create vector index for embeddings (using ivfflat for approximate search)
    op.execute(
        "CREATE INDEX ix_chunks_embedding ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Drop tables (cascade will drop indexes)
    op.drop_table("chunks")
    op.drop_table("documents")

    # Drop extension (only if no other tables use it)
    op.execute("DROP EXTENSION IF EXISTS vector")
