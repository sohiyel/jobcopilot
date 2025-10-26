"""RAG ingestion and search endpoints."""

import logging
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.api.schemas.rag import (
    IngestResponse,
    IngestTextRequest,
    IngestUrlRequest,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from backend.app.core.settings import get_settings  # noqa: F401 - Used by tests for mocking
from backend.app.exceptions import RAGError, RetrievalError
from backend.observability import traceable
from backend.rag import (
    DocumentIngestionPipeline,
    IngestionError,
    VectorStore,  # noqa: F401 - Used by tests for mocking
    get_embedding_provider,
    get_retriever,
    get_text_splitter,
    get_vector_store,
)

# Re-export for backward compatibility with tests
# Tests may need to patch these instead of the actual module functions
_get_embedding_provider = get_embedding_provider
_get_retriever = get_retriever

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["rag"])


def _get_ingestion_pipeline() -> DocumentIngestionPipeline:
    """Get configured ingestion pipeline."""
    return DocumentIngestionPipeline(
        embedding_provider=get_embedding_provider(),
        vector_store=get_vector_store(),
        text_splitter=get_text_splitter(),
    )


@router.post("/ingest/text", response_model=IngestResponse)
@traceable(name="ingest_text_endpoint", run_type="chain")
async def ingest_text(request: IngestTextRequest) -> IngestResponse:
    """Ingest plain text into the RAG system.

    Args:
        request: Text ingestion request

    Returns:
        Ingestion response with document ID and metadata

    Raises:
        HTTPException: If ingestion fails
    """
    try:
        logger.info("Ingesting text document (length: %d chars)", len(request.text))

        pipeline = _get_ingestion_pipeline()
        document_id = await pipeline.ingest_text(
            text=request.text,
            title=request.title,
            metadata=request.metadata,
        )

        # Get document info
        vector_store = get_vector_store()
        document = await vector_store.get_document(document_id)
        chunks = await vector_store.get_chunks_by_document(document_id)

        return IngestResponse(
            document_id=document_id,
            title=document.file_name if document else None,
            source_type="text",
            chunks_created=len(chunks),
            message=f"Successfully ingested text document with {len(chunks)} chunks",
        )

    except IngestionError as e:
        logger.error("Ingestion failed: %s", str(e))
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RAGError as e:
        logger.error("RAG error during ingestion: %s", str(e))
        raise HTTPException(status_code=500, detail="RAG operation failed") from e
    except Exception as e:
        logger.error("Unexpected error during ingestion: %s", str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error") from e


@router.post("/ingest/url", response_model=IngestResponse)
async def ingest_url(request: IngestUrlRequest) -> IngestResponse:
    """Ingest content from a URL into the RAG system.

    Args:
        request: URL ingestion request

    Returns:
        Ingestion response with document ID and metadata

    Raises:
        HTTPException: If ingestion fails
    """
    try:
        logger.info("Ingesting content from URL: %s", request.url)

        pipeline = _get_ingestion_pipeline()
        document_id = await pipeline.ingest_url(
            url=request.url,
            timeout=request.timeout,
        )

        # Get document info
        vector_store = get_vector_store()
        document = await vector_store.get_document(document_id)
        chunks = await vector_store.get_chunks_by_document(document_id)

        return IngestResponse(
            document_id=document_id,
            title=document.file_name if document else None,
            source_type="url",
            chunks_created=len(chunks),
            message=f"Successfully ingested URL with {len(chunks)} chunks",
        )

    except IngestionError as e:
        logger.error("URL ingestion failed: %s", str(e))
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RAGError as e:
        logger.error("RAG error during URL ingestion: %s", str(e))
        raise HTTPException(status_code=500, detail="RAG operation failed") from e
    except Exception as e:
        logger.error("Unexpected error during URL ingestion: %s", str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error") from e


@router.post("/ingest/file", response_model=IngestResponse)
async def ingest_file(file: Annotated[UploadFile, File()]) -> IngestResponse:
    """Ingest a file (PDF or text) into the RAG system.

    Args:
        file: Uploaded file

    Returns:
        Ingestion response with document ID and metadata

    Raises:
        HTTPException: If ingestion fails
    """
    try:
        logger.info("Ingesting file: %s", file.filename)

        pipeline = _get_ingestion_pipeline()
        document_id = await pipeline.ingest_file(
            file=file.file,
            filename=file.filename or "unknown",
        )

        # Get document info
        vector_store = get_vector_store()
        document = await vector_store.get_document(document_id)
        chunks = await vector_store.get_chunks_by_document(document_id)

        return IngestResponse(
            document_id=document_id,
            title=document.file_name if document else None,
            source_type="file",
            chunks_created=len(chunks),
            message=f"Successfully ingested file with {len(chunks)} chunks",
        )

    except IngestionError as e:
        logger.error("File ingestion failed: %s", str(e))
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RAGError as e:
        logger.error("RAG error during file ingestion: %s", str(e))
        raise HTTPException(status_code=500, detail="RAG operation failed") from e
    except Exception as e:
        logger.error("Unexpected error during file ingestion: %s", str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error") from e


@router.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest) -> SearchResponse:
    """Search for relevant documents using RAG retrieval.

    This is a developer test endpoint for testing RAG retrieval.
    Note: Uses a test user_id for development/testing purposes.

    Args:
        request: Search request

    Returns:
        Search response with results and sources

    Raises:
        HTTPException: If search fails
    """
    try:
        logger.info("RAG search query: %s (top_k=%d)", request.query[:100], request.top_k)

        # Use test user_id for developer endpoint
        # In production, this endpoint should be authenticated or accept user_id
        test_user_id = "00000000-0000-0000-0000-000000000000"

        retriever = get_retriever()
        contexts = await retriever.retrieve(
            query=request.query,
            user_id=test_user_id,
            top_k=request.top_k,
            use_mmr=request.use_mmr,
            document_ids=request.document_ids,
        )

        # Convert to response format
        results = [
            SearchResult(
                text=ctx.text,
                document_id=ctx.document_id,
                document_title=ctx.document_title,
                source_uri=ctx.source_uri,
                chunk_id=ctx.chunk_id,
                span_idx=ctx.span_idx,
                similarity_score=ctx.similarity_score,
            )
            for ctx in contexts
        ]

        # Get unique sources
        sources = retriever.get_unique_sources(contexts)

        return SearchResponse(
            query=request.query,
            results=results,
            total_results=len(results),
            sources=sources,
        )

    except RetrievalError as e:
        logger.error("RAG retrieval failed: %s", str(e))
        raise HTTPException(status_code=500, detail="Retrieval operation failed") from e
    except RAGError as e:
        logger.error("RAG search failed: %s", str(e))
        raise HTTPException(status_code=500, detail="Search operation failed") from e
    except Exception as e:
        logger.error("Unexpected error during RAG search: %s", str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="Search failed") from e
