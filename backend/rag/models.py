"""Database models for RAG (documents and chunks).

NOTE: These models now use the JobCopilot schema (documents, chunks, embeddings)
instead of the old template schema (template_documents, template_chunks).
"""

import uuid
from datetime import datetime
from typing import Literal

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, Integer, String, Text, func, BigInteger, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from backend.persistence.models import Base


class Document(Base):
    """Document metadata for uploaded files.

    Maps to the 'documents' table in JobCopilot schema.
    """

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime: Mapped[str] = mapped_column(String(200), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[Literal["uploaded", "indexed", "failed"]] = mapped_column(
        String(20), nullable=False, server_default="uploaded", index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        """Return string representation."""
        return f"<Document(id={self.id}, file_name={self.file_name}, status={self.status})>"


class Chunk(Base):
    """Text chunks extracted from documents.

    Maps to the 'chunks' table in JobCopilot schema.
    Note: Embeddings are stored separately in the Embedding table.
    """

    __tablename__ = "chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_chunks_document_chunk", "document_id", "chunk_index"),)

    def __repr__(self) -> str:
        """Return string representation."""
        text_preview = self.text[:50] + "..." if len(self.text) > 50 else self.text
        return f"<Chunk(id={self.id}, document_id={self.document_id}, chunk_index={self.chunk_index}, text='{text_preview}')>"


class Embedding(Base):
    """Vector embeddings for chunks.

    Maps to the 'embeddings' table in JobCopilot schema.
    """

    __tablename__ = "embeddings"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    # Vector dimension is 1536 for text-embedding-3-small
    embedding: Mapped[Vector] = mapped_column(Vector(1536), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        """Return string representation."""
        return f"<Embedding(id={self.id}, chunk_id={self.chunk_id})>"
