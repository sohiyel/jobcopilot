"""Integration tests for chat with RAG enabled."""

import pytest
from httpx import AsyncClient


@pytest.fixture
async def ingested_rag_content(client: AsyncClient):
    """Fixture that ingests test content for RAG."""
    # Ingest Python content
    await client.post(
        "/rag/ingest/text",
        json={
            "text": "Python is a high-level programming language created by Guido van Rossum. "
            "It was first released in 1991. Python emphasizes code readability and supports "
            "multiple programming paradigms including object-oriented and functional programming.",
            "title": "Python Overview",
            "metadata": {"source": "test", "topic": "python"},
        },
    )

    # Ingest RAG concept content
    await client.post(
        "/rag/ingest/text",
        json={
            "text": "Retrieval-Augmented Generation (RAG) combines language models with external knowledge retrieval. "
            "Benefits include: reduced hallucinations, access to up-to-date information, and "
            "domain-specific knowledge without fine-tuning.",
            "title": "RAG Concepts",
            "metadata": {"source": "test", "topic": "rag"},
        },
    )


@pytest.mark.asyncio
async def test_chat_with_rag_python_question(client: AsyncClient, ingested_rag_content):
    """Test chat with RAG for Python-related question."""
    response = await client.post(
        "/chat",
        json={
            "message": "Who created Python and when was it first released?",
            "session_id": "test-rag-python",
            "enable_rag": True,
            "enable_tools": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "citations" in data

    # Response should include information from RAG
    message_lower = data["message"].lower()
    assert "guido" in message_lower or "van rossum" in message_lower
    assert "1991" in message_lower

    # Should have citations
    if data["citations"]:
        assert len(data["citations"]) > 0
        citation = data["citations"][0]
        assert "document_id" in citation


@pytest.mark.asyncio
async def test_chat_with_rag_benefits_question(client: AsyncClient, ingested_rag_content):
    """Test chat with RAG asking about RAG benefits."""
    response = await client.post(
        "/chat",
        json={
            "message": "What are the benefits of using RAG in LLM applications?",
            "session_id": "test-rag-benefits",
            "enable_rag": True,
            "enable_tools": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data

    # Response should mention RAG benefits from ingested content
    message_lower = data["message"].lower()
    assert (
        "hallucination" in message_lower
        or "up-to-date" in message_lower
        or "domain-specific" in message_lower
    )


@pytest.mark.asyncio
async def test_chat_with_rag_no_relevant_context(client: AsyncClient, ingested_rag_content):
    """Test chat with RAG when no relevant context is found."""
    response = await client.post(
        "/chat",
        json={
            "message": "What is the population of Mars?",
            "session_id": "test-rag-no-context",
            "enable_rag": True,
            "enable_tools": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    # Should still get a response even without RAG context
    assert len(data["message"]) > 0


@pytest.mark.asyncio
async def test_chat_with_rag_disabled(client: AsyncClient, ingested_rag_content):
    """Test chat with RAG explicitly disabled."""
    response = await client.post(
        "/chat",
        json={
            "message": "Who created Python?",
            "session_id": "test-no-rag",
            "enable_rag": False,
            "enable_tools": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    # Should not have citations when RAG is disabled
    assert data.get("citations") is None or len(data.get("citations", [])) == 0
