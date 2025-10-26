"""Tests for chat with RAG enabled."""

import pytest


@pytest.mark.asyncio
async def test_rag_citation_format():
    """Test that RAG citation objects are properly formatted."""
    from backend.app.api.schemas.chat import Citation

    citation = Citation(
        document_id="test-doc-id", title="Test Document", uri="https://example.com/doc"
    )

    assert citation.document_id == "test-doc-id"
    assert citation.title == "Test Document"
    assert citation.uri == "https://example.com/doc"


@pytest.mark.asyncio
async def test_rag_retrieval_context():
    """Test RAG retrieval context structure."""
    from backend.rag.retrieval import RetrievedContext

    context = RetrievedContext(
        text="Sample text",
        document_id="doc-123",
        document_title="Test Doc",
        source_uri="https://example.com",
        chunk_id=1,
        span_idx=0,
        similarity_score=0.95,
    )

    citation = context.to_citation()
    assert "[Test Doc]" in citation
    assert "(https://example.com)" in citation
