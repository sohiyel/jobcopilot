"""Vector store operations for RAG using pgvector.

NOTE: Updated to use JobCopilot schema (chunks + embeddings separate tables)
with user_id filtering for multi-tenant isolation.
"""

import logging
import uuid
from typing import List, Optional

from sqlalchemy import delete, select, text

from backend.persistence.database import get_session
from backend.rag.models import Chunk, Document, Embedding

logger = logging.getLogger(__name__)


class VectorStore:
    """Vector store for managing documents and chunks with pgvector."""

    async def add_document(
        self,
        document_id: uuid.UUID | str,
        title: str,
        source_type: str,
        source_uri: str | None,
        storage_uri: str | None,
        checksum: str,
        metadata_json: str | None = None,
        owner: str | None = None,
    ) -> None:
        """Add a document to the vector store.

        Maps RAG ingestion parameters to JobCopilot database schema.

        Args:
            document_id: Document UUID
            title: Document title (maps to file_name)
            source_type: Type of source (text/url/file)
            source_uri: Source URI (maps to storage_path)
            storage_uri: Storage URI (not used, maps to storage_path if source_uri is None)
            checksum: SHA256 checksum
            metadata_json: Optional metadata JSON (not stored in current schema)
            owner: Owner/user ID (maps to user_id)
        """
        if isinstance(document_id, str):
            document_id = uuid.UUID(document_id)

        # Map owner to user_id, default to zero UUID if not provided
        user_id = uuid.UUID(owner) if owner else uuid.UUID("00000000-0000-0000-0000-000000000000")

        # Map fields from RAG schema to JobCopilot schema
        doc = Document(
            id=document_id,
            user_id=user_id,
            file_name=title,  # Map title to file_name
            storage_path=source_uri or storage_uri or f"{source_type}://unknown",
            mime=self._infer_mime_type(source_type, title),
            size_bytes=0,  # Not known at ingestion time
            sha256=checksum,
            status="indexed",  # Mark as indexed since we're ingesting it
        )

        async with get_session() as session:
            session.add(doc)
            logger.debug("Added document %s with title '%s'", document_id, title)

    def _infer_mime_type(self, source_type: str, title: str) -> str:
        """Infer MIME type from source type and title."""
        if source_type == "text":
            return "text/plain"
        elif source_type == "url":
            return "text/html"
        elif source_type == "file":
            # Basic inference based on file extension
            title_lower = title.lower()
            if title_lower.endswith(".pdf"):
                return "application/pdf"
            elif title_lower.endswith((".txt", ".md", ".rst")):
                return "text/plain"
            else:
                return "application/octet-stream"
        return "application/octet-stream"

    async def get_document(self, document_id: uuid.UUID | str) -> Optional[Document]:
        """Get a document by ID.

        Args:
            document_id: Document identifier (UUID or string)

        Returns:
            Document object or None if not found
        """
        if isinstance(document_id, str):
            document_id = uuid.UUID(document_id)

        async with get_session() as session:
            result = await session.execute(select(Document).where(Document.id == document_id))
            return result.scalar_one_or_none()

    async def get_document_by_checksum(self, checksum: str) -> Optional[Document]:
        """Get a document by its SHA256 checksum.

        Args:
            checksum: SHA256 checksum of the document

        Returns:
            Document object or None if not found
        """
        async with get_session() as session:
            result = await session.execute(select(Document).where(Document.sha256 == checksum))
            return result.scalar_one_or_none()

    async def get_user_documents(
        self, user_id: uuid.UUID | str, status: Optional[str] = "indexed"
    ) -> List[Document]:
        """Get all documents for a user.

        Args:
            user_id: User identifier
            status: Optional status filter (default: 'indexed')

        Returns:
            List of Document objects
        """
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)

        async with get_session() as session:
            query = select(Document).where(Document.user_id == user_id)
            if status:
                query = query.where(Document.status == status)
            result = await session.execute(query.order_by(Document.created_at.desc()))
            return list(result.scalars().all())

    async def delete_document(self, document_id: uuid.UUID | str, user_id: uuid.UUID | str) -> int:
        """Delete a document and its chunks (cascade).

        Args:
            document_id: Document identifier
            user_id: User identifier (for security check)

        Returns:
            Number of chunks deleted (document deletion is implicit via cascade)
        """
        if isinstance(document_id, str):
            document_id = uuid.UUID(document_id)
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)

        async with get_session() as session:
            # Delete chunks first to get count (also deletes embeddings via cascade)
            chunk_result = await session.execute(
                delete(Chunk).where(
                    Chunk.document_id == document_id, Chunk.user_id == user_id
                )
            )
            chunks_deleted = chunk_result.rowcount

            # Delete document (with user_id check for security)
            await session.execute(
                delete(Document).where(
                    Document.id == document_id, Document.user_id == user_id
                )
            )

            logger.debug("Deleted document %s and %d chunks for user %s", document_id, chunks_deleted, user_id)
            return chunks_deleted or 0

    async def search_similar(
        self,
        query_embedding: List[float],
        user_id: uuid.UUID | str,
        top_k: int = 5,
        document_ids: Optional[List[uuid.UUID]] = None,
        min_similarity: float = 0.0,
    ) -> List[tuple[Chunk, float]]:
        """Search for similar chunks using cosine similarity.

        NOTE: Updated to JOIN chunks and embeddings tables, with user_id filtering.

        Args:
            query_embedding: Query embedding vector
            user_id: User identifier for filtering results
            top_k: Number of results to return
            document_ids: Optional list of document UUIDs to filter by
            min_similarity: Minimum similarity threshold (0-1)

        Returns:
            List of (Chunk, similarity_score) tuples, ordered by similarity descending
        """
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)

        async with get_session() as session:
            # Build query: JOIN chunks with embeddings, compute cosine similarity
            query = (
                select(
                    Chunk,
                    (1 - Embedding.embedding.cosine_distance(query_embedding)).label("similarity"),
                )
                .join(Embedding, Chunk.id == Embedding.chunk_id)
                .where(Chunk.user_id == user_id)  # CRITICAL: Filter by user_id
            )

            # Filter by document IDs if provided
            if document_ids:
                query = query.where(Chunk.document_id.in_(document_ids))

            # Filter by minimum similarity if specified
            if min_similarity > 0:
                # Note: We use raw SQL for the similarity filter because SQLAlchemy doesn't
                # have a direct way to express "having" on computed columns in the select
                query = query.where(
                    text("1 - (embeddings.embedding <=> CAST(:query_vec AS vector)) >= :min_sim")
                ).params(query_vec=str(query_embedding), min_sim=min_similarity)

            # Order by similarity (descending) and limit to top_k
            query = query.order_by(text("similarity DESC")).limit(top_k)

            result = await session.execute(query)
            results = [(row[0], float(row[1])) for row in result.all()]

            logger.debug(
                "Vector search for user %s found %d results (top_k=%d, min_sim=%.2f)",
                user_id,
                len(results),
                top_k,
                min_similarity,
            )

            return results

    async def get_chunks_by_document(
        self,
        document_id: uuid.UUID | str,
        user_id: uuid.UUID | str | None = None,
        limit: Optional[int] = None,
    ) -> List[Chunk]:
        """Get all chunks for a document, ordered by chunk_index.

        Args:
            document_id: Document identifier
            user_id: User identifier (for security check). If None, retrieves chunks for any user (use with caution)
            limit: Optional limit on number of chunks

        Returns:
            List of Chunk objects
        """
        if isinstance(document_id, str):
            document_id = uuid.UUID(document_id)
        if user_id and isinstance(user_id, str):
            user_id = uuid.UUID(user_id)

        async with get_session() as session:
            query = select(Chunk).where(Chunk.document_id == document_id)

            if user_id is not None:
                query = query.where(Chunk.user_id == user_id)

            query = query.order_by(Chunk.chunk_index)

            if limit:
                query = query.limit(limit)

            result = await session.execute(query)
            return list(result.scalars().all())

    async def add_chunks(
        self,
        document_id: uuid.UUID | str,
        texts: List[str],
        embeddings: List[List[float]],
        span_starts: List[int] | None = None,
        span_ends: List[int] | None = None,
        span_indices: List[int] | None = None,
        token_counts: List[int] | None = None,
        owner: str | None = None,
    ) -> None:
        """Add chunks and their embeddings to the vector store.

        Args:
            document_id: Document UUID
            texts: List of chunk texts
            embeddings: List of embedding vectors (one per text)
            span_starts: Optional list of span start positions (not used in current schema)
            span_ends: Optional list of span end positions (not used in current schema)
            span_indices: Optional list of span indices (not used in current schema)
            token_counts: Optional list of token counts (not used in current schema)
            owner: Owner/user ID (maps to user_id)
        """
        if isinstance(document_id, str):
            document_id = uuid.UUID(document_id)

        # Map owner to user_id, default to zero UUID if not provided
        user_id = uuid.UUID(owner) if owner else uuid.UUID("00000000-0000-0000-0000-000000000000")

        async with get_session() as session:
            for i, (text, embedding_vec) in enumerate(zip(texts, embeddings)):
                # Create chunk
                chunk = Chunk(
                    document_id=document_id,
                    user_id=user_id,
                    chunk_index=i,
                    text=text,
                )
                session.add(chunk)
                await session.flush()  # Flush to get chunk ID

                # Create embedding
                embedding_obj = Embedding(
                    chunk_id=chunk.id,
                    user_id=user_id,
                    embedding=embedding_vec,
                )
                session.add(embedding_obj)

            logger.debug("Added %d chunks and embeddings for document %s", len(texts), document_id)
