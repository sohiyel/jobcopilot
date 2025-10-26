"""Tests for RAG retrieval logic."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from backend.rag.retrieval import RAGRetriever, RetrievedContext
from backend.rag.models import Chunk


@pytest.fixture
def mock_embedding_provider():
    """Create a mock embedding provider."""
    provider = MagicMock()
    provider.embed_text = AsyncMock(return_value=[0.1] * 1536)
    provider.embed_texts = AsyncMock(return_value=[[0.1] * 1536, [0.2] * 1536])
    return provider


@pytest.fixture
def mock_vector_store():
    """Create a mock vector store."""
    store = MagicMock()
    return store


@pytest.fixture
def retriever(mock_embedding_provider, mock_vector_store):
    """Create a RAGRetriever instance."""
    return RAGRetriever(
        embedding_provider=mock_embedding_provider,
        vector_store=mock_vector_store,
        top_k=5,
        mmr_diversity=0.3,
        min_similarity=0.5,
    )


@pytest.mark.asyncio
async def test_retrieve_basic(retriever, mock_embedding_provider, mock_vector_store):
    """Test basic retrieval without MMR."""
    # Mock search results (using JobCopilot schema)
    mock_chunk1 = MagicMock(spec=Chunk)
    mock_chunk1.id = 1
    mock_chunk1.document_id = "doc-1"
    mock_chunk1.text = "First chunk"
    mock_chunk1.chunk_index = 0

    mock_chunk2 = MagicMock(spec=Chunk)
    mock_chunk2.id = 2
    mock_chunk2.document_id = "doc-2"
    mock_chunk2.text = "Second chunk"
    mock_chunk2.chunk_index = 1

    mock_vector_store.search_similar = AsyncMock(
        return_value=[(mock_chunk1, 0.95), (mock_chunk2, 0.85)]
    )

    # Mock documents (using JobCopilot schema)
    mock_doc1 = MagicMock()
    mock_doc1.file_name = "Document 1"
    mock_doc1.storage_path = "user123/doc1.pdf"

    mock_doc2 = MagicMock()
    mock_doc2.file_name = "Document 2"
    mock_doc2.storage_path = "user123/doc2.pdf"

    mock_vector_store.get_document = AsyncMock(side_effect=[mock_doc1, mock_doc2])

    # Retrieve
    results = await retriever.retrieve(query="test query", user_id="test-user-123", top_k=2, use_mmr=False)

    # Verify
    assert len(results) == 2
    assert results[0].text == "First chunk"
    assert results[0].document_id == "doc-1"
    assert results[0].document_title == "Document 1"  # file_name mapped to document_title
    assert results[0].similarity_score == 0.95
    assert results[1].similarity_score == 0.85

    # Verify embedding was generated
    mock_embedding_provider.embed_text.assert_called_once_with("test query")


@pytest.mark.asyncio
async def test_retrieve_with_mmr(retriever, mock_embedding_provider, mock_vector_store):
    """Test retrieval with MMR diversity."""
    # Create multiple chunks (using JobCopilot schema)
    chunks = []
    for i in range(6):
        chunk = MagicMock(spec=Chunk)
        chunk.id = i
        chunk.document_id = f"doc-{i}"
        chunk.text = f"Chunk {i}"
        chunk.chunk_index = i
        chunks.append((chunk, 0.9 - (i * 0.05)))

    mock_vector_store.search_similar = AsyncMock(return_value=chunks)

    # Mock documents (using JobCopilot schema)
    async def mock_get_doc(doc_id):
        doc = MagicMock()
        doc.file_name = f"Doc {doc_id}"
        doc.storage_path = f"user/{doc_id}.pdf"
        return doc

    mock_vector_store.get_document = AsyncMock(side_effect=mock_get_doc)

    # Retrieve with MMR
    results = await retriever.retrieve(query="test query", user_id="test-user-123", top_k=3, use_mmr=True)

    # Verify we got diverse results
    assert len(results) == 3
    # MMR should select diverse chunks, not just top 3
    assert all(isinstance(r, RetrievedContext) for r in results)


@pytest.mark.asyncio
async def test_retrieve_empty_query(retriever):
    """Test retrieval with empty query."""
    results = await retriever.retrieve(query="", user_id="test-user-123")
    assert results == []

    results = await retriever.retrieve(query="   ", user_id="test-user-123")
    assert results == []


@pytest.mark.asyncio
async def test_retrieve_no_results(retriever, mock_embedding_provider, mock_vector_store):
    """Test retrieval when no results found."""
    mock_vector_store.search_similar = AsyncMock(return_value=[])

    results = await retriever.retrieve(query="test query", user_id="test-user-123")

    assert results == []


@pytest.mark.asyncio
async def test_retrieve_with_document_filter(retriever, mock_embedding_provider, mock_vector_store):
    """Test retrieval with document ID filter."""
    import uuid
    doc_uuid = str(uuid.uuid4())

    mock_chunk = MagicMock(spec=Chunk)
    mock_chunk.id = 1
    mock_chunk.document_id = doc_uuid
    mock_chunk.text = "Filtered chunk"
    mock_chunk.chunk_index = 0

    mock_vector_store.search_similar = AsyncMock(return_value=[(mock_chunk, 0.9)])

    mock_doc = MagicMock()
    mock_doc.file_name = "Specific Doc"
    mock_doc.storage_path = "user/specific.pdf"
    mock_vector_store.get_document = AsyncMock(return_value=mock_doc)

    # Retrieve with filter (pass valid UUID)
    results = await retriever.retrieve(query="test", user_id="test-user-123", document_ids=[doc_uuid], use_mmr=False)

    # Verify filter was passed
    mock_vector_store.search_similar.assert_called_once()
    # Note: document_ids get converted to UUIDs in the retriever
    assert len(results) == 1


def test_retrieved_context_to_citation():
    """Test citation formatting."""
    context = RetrievedContext(
        text="Sample text",
        document_id="doc-123",
        document_title="Test Document",
        source_uri="https://example.com/doc",
        chunk_id=1,
        span_idx=0,
        similarity_score=0.9,
    )

    citation = context.to_citation()
    assert "[Test Document]" in citation
    assert "(https://example.com/doc)" in citation


def test_retrieved_context_citation_fallbacks():
    """Test citation with missing fields."""
    # No title
    context = RetrievedContext(
        text="Sample",
        document_id="doc-123",
        document_title=None,
        source_uri="https://example.com",
        chunk_id=1,
        span_idx=0,
        similarity_score=0.9,
    )
    citation = context.to_citation()
    assert "[Unknown]" in citation

    # No URI (fallback to doc ID)
    context = RetrievedContext(
        text="Sample",
        document_id="doc-456",
        document_title="Test",
        source_uri=None,
        chunk_id=1,
        span_idx=0,
        similarity_score=0.9,
    )
    citation = context.to_citation()
    assert "(doc-456)" in citation


def test_format_contexts_for_prompt(retriever):
    """Test formatting contexts for prompt inclusion."""
    contexts = [
        RetrievedContext(
            text="First context",
            document_id="doc-1",
            document_title="Doc 1",
            source_uri="https://example.com/1",
            chunk_id=1,
            span_idx=0,
            similarity_score=0.95,
        ),
        RetrievedContext(
            text="Second context",
            document_id="doc-2",
            document_title="Doc 2",
            source_uri="https://example.com/2",
            chunk_id=2,
            span_idx=0,
            similarity_score=0.85,
        ),
    ]

    # With citations
    formatted = retriever.format_contexts_for_prompt(contexts, include_citations=True)
    assert "[1]" in formatted
    assert "[2]" in formatted
    assert "First context" in formatted
    assert "Second context" in formatted
    assert "Source:" in formatted

    # Without citations
    formatted_no_cite = retriever.format_contexts_for_prompt(contexts, include_citations=False)
    assert "Source:" not in formatted_no_cite
    assert "First context" in formatted_no_cite


def test_format_contexts_empty(retriever):
    """Test formatting empty contexts."""
    formatted = retriever.format_contexts_for_prompt([])
    assert formatted == ""


def test_get_unique_sources(retriever):
    """Test extracting unique sources from contexts."""
    contexts = [
        RetrievedContext(
            text="Text 1",
            document_id="doc-1",
            document_title="Doc 1",
            source_uri="https://example.com/1",
            chunk_id=1,
            span_idx=0,
            similarity_score=0.9,
        ),
        RetrievedContext(
            text="Text 2",
            document_id="doc-1",  # Same document
            document_title="Doc 1",
            source_uri="https://example.com/1",
            chunk_id=2,
            span_idx=1,
            similarity_score=0.85,
        ),
        RetrievedContext(
            text="Text 3",
            document_id="doc-2",
            document_title="Doc 2",
            source_uri="https://example.com/2",
            chunk_id=3,
            span_idx=0,
            similarity_score=0.8,
        ),
    ]

    sources = retriever.get_unique_sources(contexts)

    # Should have 2 unique sources
    assert len(sources) == 2
    assert sources[0]["document_id"] == "doc-1"
    assert sources[1]["document_id"] == "doc-2"


def test_apply_mmr_basic(retriever):
    """Test MMR algorithm basics."""
    # Create mock chunks with embeddings
    query_embedding = [1.0, 0.0, 0.0] + [0.0] * 1533

    chunk1 = MagicMock(spec=Chunk)
    chunk1.embedding = [0.9, 0.1, 0.0] + [0.0] * 1533  # Similar to query

    chunk2 = MagicMock(spec=Chunk)
    chunk2.embedding = [0.85, 0.15, 0.0] + [0.0] * 1533  # Similar to chunk1

    chunk3 = MagicMock(spec=Chunk)
    chunk3.embedding = [0.0, 1.0, 0.0] + [0.0] * 1533  # Different direction

    candidates = [(chunk1, 0.9), (chunk2, 0.85), (chunk3, 0.7)]

    # Apply MMR
    results = retriever._apply_mmr(
        query_embedding=query_embedding, candidates=candidates, top_k=2, diversity=0.5
    )

    # Should select chunk1 and chunk3 (diverse)
    assert len(results) == 2
    # First should be highest scoring
    assert results[0][0] == chunk1


def test_apply_mmr_no_embeddings(retriever):
    """Test MMR when chunks don't have embeddings."""
    query_embedding = [1.0, 0.0, 0.0] + [0.0] * 1533

    chunk1 = MagicMock(spec=Chunk)
    chunk1.embedding = None

    candidates = [(chunk1, 0.9)]

    # Should fallback to just returning top-k
    results = retriever._apply_mmr(
        query_embedding=query_embedding, candidates=candidates, top_k=1, diversity=0.5
    )

    assert len(results) == 1


def test_apply_mmr_empty_candidates(retriever):
    """Test MMR with empty candidates."""
    query_embedding = [1.0, 0.0, 0.0] + [0.0] * 1533

    results = retriever._apply_mmr(
        query_embedding=query_embedding, candidates=[], top_k=5, diversity=0.5
    )

    assert results == []


@pytest.mark.asyncio
async def test_retrieve_respects_top_k_override(
    retriever, mock_embedding_provider, mock_vector_store
):
    """Test that top_k parameter overrides default."""
    chunks = []
    for i in range(5):
        chunk = MagicMock(spec=Chunk)
        chunk.id = i
        chunk.document_id = f"doc-{i}"
        chunk.text = f"Chunk {i}"
        chunk.chunk_index = i
        chunks.append((chunk, 0.9 - (i * 0.05)))

    mock_vector_store.search_similar = AsyncMock(return_value=chunks)

    async def mock_get_doc(doc_id):
        doc = MagicMock()
        doc.file_name = f"Doc {doc_id}"
        doc.storage_path = f"user/{doc_id}.pdf"
        return doc

    mock_vector_store.get_document = AsyncMock(side_effect=mock_get_doc)

    # Request only 2 results
    results = await retriever.retrieve(query="test", user_id="test-user-123", top_k=2, use_mmr=False)

    assert len(results) == 2
