"""Tests for RAG API routes."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from io import BytesIO

from backend.app.api.schemas.rag import (
    IngestTextRequest,
    IngestUrlRequest,
    SearchRequest,
)


@pytest.mark.asyncio
async def test_ingest_text_success():
    """Test successful text ingestion endpoint."""
    from backend.app.api.routes.rag import ingest_text
    import uuid

    # Mock dependencies
    with (
        patch("backend.app.api.routes.rag._get_ingestion_pipeline") as mock_get_pipeline,
        patch("backend.app.api.routes.rag.get_vector_store") as mock_get_vector_store,
    ):
        # Setup mocks
        test_doc_id = str(uuid.uuid4())
        mock_pipeline = MagicMock()
        mock_pipeline.ingest_text = AsyncMock(return_value=test_doc_id)
        mock_get_pipeline.return_value = mock_pipeline

        mock_store = MagicMock()
        mock_document = MagicMock()
        mock_document.file_name = "Test Document"
        mock_store.get_document = AsyncMock(return_value=mock_document)
        mock_store.get_chunks_by_document = AsyncMock(return_value=[1, 2, 3])
        mock_get_vector_store.return_value = mock_store

        # Test request
        request = IngestTextRequest(
            text="This is test content for ingestion.",
            title="Test Document",
            metadata={"author": "test"},
        )

        # Call endpoint
        response = await ingest_text(request)

        # Verify response
        assert response.document_id == test_doc_id
        assert response.title == "Test Document"
        assert response.source_type == "text"
        assert response.chunks_created == 3
        assert "Successfully ingested" in response.message

        # Verify pipeline was called correctly
        mock_pipeline.ingest_text.assert_called_once_with(
            text="This is test content for ingestion.",
            title="Test Document",
            metadata={"author": "test"},
        )


@pytest.mark.asyncio
async def test_ingest_text_validation_error():
    """Test text ingestion with invalid input."""
    # Test empty text validation
    with pytest.raises(ValueError, match="Text cannot be empty"):
        IngestTextRequest(text="   ", title="Empty")

    # Test text too long
    with pytest.raises(ValueError):
        IngestTextRequest(text="x" * 1000001, title="Too Long")


@pytest.mark.asyncio
async def test_ingest_url_success():
    """Test successful URL ingestion endpoint."""
    from backend.app.api.routes.rag import ingest_url
    import uuid

    with (
        patch("backend.app.api.routes.rag._get_ingestion_pipeline") as mock_get_pipeline,
        patch("backend.app.api.routes.rag.get_vector_store") as mock_get_vector_store,
    ):
        # Setup mocks
        test_doc_id = str(uuid.uuid4())
        mock_pipeline = MagicMock()
        mock_pipeline.ingest_url = AsyncMock(return_value=test_doc_id)
        mock_get_pipeline.return_value = mock_pipeline

        mock_store = MagicMock()
        mock_document = MagicMock()
        mock_document.file_name = "Web Page"
        mock_store.get_document = AsyncMock(return_value=mock_document)
        mock_store.get_chunks_by_document = AsyncMock(return_value=[1, 2])
        mock_get_vector_store.return_value = mock_store

        # Test request
        request = IngestUrlRequest(url="https://example.com/article", timeout=30)

        # Call endpoint
        response = await ingest_url(request)

        # Verify response
        assert response.document_id == test_doc_id
        assert response.title == "Web Page"
        assert response.source_type == "url"
        assert response.chunks_created == 2

        # Verify pipeline was called
        mock_pipeline.ingest_url.assert_called_once()


@pytest.mark.asyncio
async def test_ingest_url_validation():
    """Test URL validation."""
    # Invalid URL scheme
    with pytest.raises(ValueError, match="must start with http"):
        IngestUrlRequest(url="ftp://example.com")

    # Empty URL
    with pytest.raises(ValueError, match="URL cannot be empty"):
        IngestUrlRequest(url="   ")


@pytest.mark.asyncio
async def test_ingest_file_success():
    """Test successful file ingestion endpoint."""
    from backend.app.api.routes.rag import ingest_file
    import uuid

    with (
        patch("backend.app.api.routes.rag._get_ingestion_pipeline") as mock_get_pipeline,
        patch("backend.app.api.routes.rag.get_vector_store") as mock_get_vector_store,
    ):
        # Setup mocks
        test_doc_id = str(uuid.uuid4())
        mock_pipeline = MagicMock()
        mock_pipeline.ingest_file = AsyncMock(return_value=test_doc_id)
        mock_get_pipeline.return_value = mock_pipeline

        mock_store = MagicMock()
        mock_document = MagicMock()
        mock_document.file_name = "test.pdf"
        mock_store.get_document = AsyncMock(return_value=mock_document)
        mock_store.get_chunks_by_document = AsyncMock(return_value=[1, 2, 3, 4])
        mock_get_vector_store.return_value = mock_store

        # Create mock file
        file_content = b"Test PDF content"
        mock_file = MagicMock()
        mock_file.file = BytesIO(file_content)
        mock_file.filename = "test.pdf"

        # Call endpoint
        response = await ingest_file(mock_file)

        # Verify response
        assert response.document_id == test_doc_id
        assert response.source_type == "file"
        assert response.chunks_created == 4


@pytest.mark.asyncio
async def test_search_success():
    """Test successful RAG search endpoint."""
    from backend.app.api.routes.rag import search
    import uuid

    with patch("backend.app.api.routes.rag.get_retriever") as mock_get_retriever:
        # Setup mocks
        mock_retriever = MagicMock()
        test_doc_id = str(uuid.uuid4())

        # Mock retrieved contexts
        mock_context = MagicMock()
        mock_context.text = "Relevant content"
        mock_context.document_id = test_doc_id
        mock_context.document_title = "Test Doc"
        mock_context.source_uri = "https://example.com"
        mock_context.chunk_id = 1
        mock_context.span_idx = 0
        mock_context.similarity_score = 0.92

        mock_retriever.retrieve = AsyncMock(return_value=[mock_context])
        mock_retriever.get_unique_sources = MagicMock(
            return_value=[
                {"document_id": test_doc_id, "title": "Test Doc", "uri": "https://example.com"}
            ]
        )
        mock_get_retriever.return_value = mock_retriever

        # Test request
        request = SearchRequest(query="test query", top_k=5, use_mmr=True)

        # Call endpoint
        response = await search(request)

        # Verify response
        assert response.query == "test query"
        assert len(response.results) == 1
        assert response.total_results == 1
        assert response.results[0].text == "Relevant content"
        assert response.results[0].similarity_score == 0.92
        assert len(response.sources) == 1

        # Verify retriever was called correctly
        call_kwargs = mock_retriever.retrieve.call_args.kwargs
        assert call_kwargs["query"] == "test query"
        assert call_kwargs["top_k"] == 5
        assert call_kwargs["use_mmr"] is True
        assert call_kwargs["document_ids"] is None


@pytest.mark.asyncio
async def test_search_with_filters():
    """Test search with document ID filters."""
    from backend.app.api.routes.rag import search
    import uuid

    with patch("backend.app.api.routes.rag.get_retriever") as mock_get_retriever:
        mock_retriever = MagicMock()
        mock_retriever.retrieve = AsyncMock(return_value=[])
        mock_retriever.get_unique_sources = MagicMock(return_value=[])
        mock_get_retriever.return_value = mock_retriever

        doc_id_1 = str(uuid.uuid4())
        doc_id_2 = str(uuid.uuid4())
        request = SearchRequest(
            query="filtered query", top_k=3, use_mmr=False, document_ids=[doc_id_1, doc_id_2]
        )

        await search(request)

        # Verify filters were passed
        mock_retriever.retrieve.assert_called_once()
        call_args = mock_retriever.retrieve.call_args
        assert call_args.kwargs["document_ids"] == [doc_id_1, doc_id_2]
        assert call_args.kwargs["use_mmr"] is False


@pytest.mark.asyncio
async def test_search_validation():
    """Test search request validation."""
    # Empty query
    with pytest.raises(ValueError, match="Query cannot be empty"):
        SearchRequest(query="   ")

    # Invalid top_k
    with pytest.raises(ValueError):
        SearchRequest(query="test", top_k=0)

    with pytest.raises(ValueError):
        SearchRequest(query="test", top_k=100)


@pytest.mark.asyncio
async def test_ingest_text_ingestion_error():
    """Test text ingestion handling IngestionError."""
    from backend.app.api.routes.rag import ingest_text
    from backend.rag.ingestion import IngestionError
    from fastapi import HTTPException

    with patch("backend.app.api.routes.rag._get_ingestion_pipeline") as mock_get_pipeline:
        mock_pipeline = MagicMock()
        mock_pipeline.ingest_text = AsyncMock(
            side_effect=IngestionError("Failed to generate embeddings")
        )
        mock_get_pipeline.return_value = mock_pipeline

        request = IngestTextRequest(text="Test content")

        # Should raise HTTPException with 400 status
        with pytest.raises(HTTPException) as exc_info:
            await ingest_text(request)

        assert exc_info.value.status_code == 400
        assert "Failed to generate embeddings" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_search_internal_error():
    """Test search handling internal errors."""
    from backend.app.api.routes.rag import search
    from fastapi import HTTPException

    with patch("backend.app.api.routes.rag.get_retriever") as mock_get_retriever:
        mock_retriever = MagicMock()
        mock_retriever.retrieve = AsyncMock(side_effect=Exception("Database connection failed"))
        mock_get_retriever.return_value = mock_retriever

        request = SearchRequest(query="test query")

        # Should raise HTTPException with 500 status
        with pytest.raises(HTTPException) as exc_info:
            await search(request)

        assert exc_info.value.status_code == 500
        assert "Search failed" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_embedding_provider_not_configured():
    """Test handling missing OpenAI API key."""
    from backend.rag import get_embedding_provider

    with patch("backend.app.core.settings.get_settings") as mock_settings:
        mock_config = MagicMock()
        mock_config.openai_api_key = None
        mock_settings.return_value = mock_config

        # Should raise ValueError (not HTTPException, since this is at the module level)
        with pytest.raises(ValueError, match="OpenAI API key not configured"):
            get_embedding_provider()
