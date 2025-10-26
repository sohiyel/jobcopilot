"""Document ingestion worker for JobCopilot.

This worker polls for documents with status='uploaded', downloads them from
Supabase Storage, parses them, chunks text, generates embeddings, and stores
chunks+embeddings in the database.
"""

import asyncio
import logging
import os
import signal
import uuid

from sqlalchemy import select, update

from backend.app.core.config import get_jobcopilot_config
from backend.app.core.supabase import get_supabase_storage_client
from backend.app.db.models import Chunk, Document, Embedding
from backend.app.workers.file_parsers import ParseError, parse_file
from backend.app.core.settings import get_settings
from backend.persistence.database import get_session
from backend.observability import ObservabilityConfig, TracerClient, trace_operation
from backend.rag import AgentChunker, get_embedding_provider, get_text_splitter

logger = logging.getLogger(__name__)

# Global flag for graceful shutdown
shutdown_flag = False


def signal_handler(signum, frame):
    """Handle shutdown signals."""
    global shutdown_flag
    logger.info("Received shutdown signal %d, stopping worker...", signum)
    shutdown_flag = True


class IngestionWorker:
    """Worker for ingesting uploaded documents."""

    def __init__(
        self,
        storage_bucket: str = "letters",
        poll_interval: int = 5,
        batch_size: int = 10,
    ):
        """Initialize ingestion worker.

        Args:
            storage_bucket: Supabase Storage bucket name
            poll_interval: Seconds between polling cycles
            batch_size: Maximum documents to process per cycle
        """
        self.storage_bucket = storage_bucket
        self.poll_interval = poll_interval
        self.batch_size = batch_size

        # Get configuration
        self.config = get_jobcopilot_config()
        self.settings = get_settings()

        # Initialize storage client
        self.storage_client = get_supabase_storage_client()

        # Initialize embedding provider and text splitter
        try:
            self.embedding_provider = get_embedding_provider()
        except ValueError as e:
            raise RuntimeError(f"Failed to initialize embedding provider: {e}") from e

        self.text_splitter = get_text_splitter()

        logger.info(
            "Ingestion worker initialized: bucket=%s, poll_interval=%ds, batch_size=%d, chunker=%s",
            storage_bucket,
            poll_interval,
            batch_size,
            type(self.text_splitter).__name__,
        )

    async def run(self):
        """Run worker polling loop."""
        logger.info("Starting ingestion worker...")

        while not shutdown_flag:
            try:
                # Get documents to process
                documents = await self.get_pending_documents()

                if documents:
                    logger.info("Found %d documents to process", len(documents))

                    for doc in documents:
                        if shutdown_flag:
                            break

                        try:
                            await self.process_document(doc)
                        except Exception as e:
                            logger.exception("Failed to process document %s: %s", doc.id, str(e))
                            # Mark as failed
                            await self.mark_document_failed(doc.id)

                # Sleep before next poll
                await asyncio.sleep(self.poll_interval)

            except asyncio.CancelledError:
                logger.info("Worker cancelled, shutting down...")
                break
            except Exception as e:
                logger.exception("Error in worker loop: %s", str(e))
                await asyncio.sleep(self.poll_interval)

        logger.info("Ingestion worker stopped")

    async def get_pending_documents(self) -> list[Document]:
        """Get documents with status='uploaded'.

        Returns:
            List of pending documents
        """
        async with get_session() as session:
            result = await session.execute(
                select(Document)
                .where(Document.status == "uploaded")
                .order_by(Document.created_at.asc())
                .limit(self.batch_size)
            )
            documents = result.scalars().all()
            return list(documents)

    @trace_operation(
        name="ingest.process_document",
        run_type="chain",
        tags=["jobcopilot", "ingestion"],
    )
    async def process_document(self, doc: Document):
        """Process a single document: download, parse, chunk, embed, store.

        Args:
            doc: Document to process

        Raises:
            Exception: If processing fails
        """
        logger.info(
            "Processing document %s: %s (%s, %d bytes)",
            doc.id,
            doc.file_name,
            doc.mime,
            doc.size_bytes,
        )

        try:
            # Download file from storage (with user_id for security validation)
            logger.debug("Downloading %s from storage for user %s", doc.storage_path, doc.user_id)
            file_content = self.storage_client.download_file(
                self.storage_bucket, doc.storage_path, user_id=str(doc.user_id)
            )

            # Parse file based on MIME type
            logger.debug("Parsing file %s", doc.file_name)
            text = await self._trace_parse(file_content, doc.mime, doc.file_name)

            if not text or len(text.strip()) < 10:
                raise ValueError("Insufficient text content extracted")

            logger.debug("Extracted %d characters of text", len(text))

            # Split into chunks
            logger.debug("Chunking text with chunk_size=%d, chunk_overlap=%d",
                        self.config.rag.chunk_size, self.config.rag.chunk_overlap)
            chunks = await self._trace_chunk(text, doc.file_name)

            if not chunks:
                raise ValueError("No chunks generated from text")

            # Handle chunks being dicts (from serialization) or TextChunk objects
            avg_tokens = 0
            if chunks:
                token_sum = 0
                for c in chunks:
                    if isinstance(c, dict):
                        tc = c.get('token_count', 0)
                        token_sum += int(tc) if tc else 0
                    else:
                        token_sum += c.token_count or 0
                avg_tokens = token_sum // len(chunks)

            logger.info("Generated %d chunks for %s (avg tokens: %d)",
                       len(chunks),
                       doc.file_name,
                       avg_tokens)

            # Log first few chunks for debugging
            if len(chunks) > 0:
                chunk0 = chunks[0]
                text0 = chunk0.get('text') if isinstance(chunk0, dict) else chunk0.text
                tc0 = chunk0.get('token_count', 0) if isinstance(chunk0, dict) else chunk0.token_count or 0
                tokens0 = int(tc0) if tc0 else 0
                logger.debug("First chunk preview: %s... (tokens: %d)",
                            text0[:100], tokens0)
            if len(chunks) > 1:
                chunk1 = chunks[1]
                text1 = chunk1.get('text') if isinstance(chunk1, dict) else chunk1.text
                tc1 = chunk1.get('token_count', 0) if isinstance(chunk1, dict) else chunk1.token_count or 0
                tokens1 = int(tc1) if tc1 else 0
                logger.debug("Second chunk preview: %s... (tokens: %d)",
                            text1[:100], tokens1)

            # Generate embeddings
            logger.debug("Generating embeddings for %d chunks", len(chunks))
            chunk_texts = [c.get('text') if isinstance(c, dict) else c.text for c in chunks]
            embeddings = await self._trace_embed(chunk_texts, doc.file_name)

            logger.debug("Generated %d embeddings", len(embeddings))

            # Store chunks and embeddings in database
            await self.store_chunks_and_embeddings(
                doc.id,
                doc.user_id,
                chunks,
                embeddings,
            )

            # Mark document as indexed
            await self.mark_document_indexed(doc.id)

            logger.info(
                "Successfully ingested document %s: %d chunks, %d embeddings",
                doc.id,
                len(chunks),
                len(embeddings),
            )

        except ParseError as e:
            logger.error("Parse error for document %s: %s", doc.id, str(e))
            raise
        except Exception as e:
            logger.error("Processing error for document %s: %s", doc.id, str(e))
            raise

    @trace_operation(
        name="ingest.parse",
        run_type="chain",
        tags=["jobcopilot", "ingestion", "parse"],
    )
    async def _trace_parse(self, file_content: bytes, mime: str, file_name: str) -> str:
        """Parse file with tracing.

        Args:
            file_content: File content bytes
            mime: MIME type
            file_name: File name for metadata

        Returns:
            Extracted text

        Raises:
            ParseError: If parsing fails
        """
        try:
            text = parse_file(file_content, mime)
            return text
        except Exception as e:
            logger.error("Parse error for %s (mime=%s): %s", file_name, mime, str(e))
            raise

    @trace_operation(
        name="ingest.chunk",
        run_type="chain",
        tags=["jobcopilot", "ingestion", "chunk"],
    )
    async def _trace_chunk(self, text: str, file_name: str) -> list:
        """Chunk text with tracing.

        Args:
            text: Text to chunk
            file_name: File name for metadata

        Returns:
            List of text chunks
        """
        try:
            # Check if using AgentChunker (async) or TokenAwareTextSplitter (sync)
            if isinstance(self.text_splitter, AgentChunker):
                chunks = await self.text_splitter.split_text(text)
            else:
                chunks = self.text_splitter.split_text(text)

            logger.debug("Chunked %s into %d chunks", file_name, len(chunks))
            return chunks
        except Exception as e:
            logger.error("Chunking error for %s: %s", file_name, str(e))
            raise

    @trace_operation(
        name="ingest.embed",
        run_type="embedding",
        tags=["jobcopilot", "ingestion", "embed"],
    )
    async def _trace_embed(self, chunk_texts: list[str], file_name: str) -> list[list[float]]:
        """Generate embeddings with tracing.

        Args:
            chunk_texts: List of text chunks
            file_name: File name for metadata

        Returns:
            List of embedding vectors
        """
        try:
            embeddings = await self.embedding_provider.embed_texts(chunk_texts)
            logger.debug("Generated %d embeddings for %s", len(embeddings), file_name)
            return embeddings
        except Exception as e:
            logger.error("Embedding error for %s: %s", file_name, str(e))
            raise

    async def store_chunks_and_embeddings(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        chunks: list,
        embeddings: list[list[float]],
    ):
        """Store chunks and embeddings in database.

        Args:
            document_id: Document UUID
            user_id: User UUID
            chunks: List of TextChunk objects
            embeddings: List of embedding vectors
        """
        async with get_session() as session:
            # Create chunk and embedding records
            for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                # Extract text from chunk (handle both dict and object)
                chunk_text = chunk.get('text') if isinstance(chunk, dict) else chunk.text

                # Create chunk
                chunk_record = Chunk(
                    document_id=document_id,
                    user_id=user_id,
                    chunk_index=i,
                    text=chunk_text,
                )
                session.add(chunk_record)
                await session.flush()  # Get chunk ID

                # Create embedding
                embedding_record = Embedding(
                    chunk_id=chunk_record.id,
                    user_id=user_id,
                    embedding=embedding,
                )
                session.add(embedding_record)

            logger.debug(
                "Stored %d chunks and embeddings for document %s", len(chunks), document_id
            )

    async def mark_document_indexed(self, document_id: uuid.UUID):
        """Mark document as indexed.

        Args:
            document_id: Document UUID
        """
        async with get_session() as session:
            await session.execute(
                update(Document).where(Document.id == document_id).values(status="indexed")
            )
            logger.debug("Marked document %s as indexed", document_id)

    async def mark_document_failed(self, document_id: uuid.UUID):
        """Mark document as failed.

        Args:
            document_id: Document UUID
        """
        try:
            async with get_session() as session:
                await session.execute(
                    update(Document).where(Document.id == document_id).values(status="failed")
                )
                logger.debug("Marked document %s as failed", document_id)
        except Exception as e:
            logger.error("Failed to mark document %s as failed: %s", document_id, str(e))


async def main():
    """Main entry point for worker."""
    # Set up signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Initialize LangSmith tracing
    settings = get_settings()
    obs_config = ObservabilityConfig.from_settings(settings)
    if obs_config.enabled:
        TracerClient.initialize(
            enabled=obs_config.enabled,
            api_key=obs_config.api_key,
            project_name=obs_config.project_name,
            include_inputs=obs_config.include_inputs,
            include_outputs=obs_config.include_outputs,
        )
        logger.info("LangSmith tracing initialized for ingestion worker")

    # Get configuration
    storage_bucket = os.environ.get("STORAGE_BUCKET", "letters")
    poll_interval = int(os.environ.get("WORKER_POLL_INTERVAL", "5"))
    batch_size = int(os.environ.get("WORKER_BATCH_SIZE", "10"))

    # Create and run worker
    worker = IngestionWorker(
        storage_bucket=storage_bucket,
        poll_interval=poll_interval,
        batch_size=batch_size,
    )

    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("Worker interrupted by user")
    except Exception as e:
        logger.exception("Worker failed: %s", str(e))
        raise


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Run worker
    asyncio.run(main())
