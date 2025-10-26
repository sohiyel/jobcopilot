"""Integration tests for RAG search functionality."""

import pytest
from httpx import AsyncClient


@pytest.fixture
async def ingested_documents(client: AsyncClient):
    """Fixture that ingests test documents and returns their IDs."""
    # Ingest Python document
    response1 = await client.post(
        "/rag/ingest/text",
        json={
            "text": "Python is a high-level programming language created by Guido van Rossum in 1991. "
            "It emphasizes code readability and supports multiple programming paradigms.",
            "title": "Python Programming",
            "metadata": {"source": "test", "topic": "python"},
        },
    )
    doc_id_1 = response1.json()["document_id"]

    # Ingest JavaScript document
    response2 = await client.post(
        "/rag/ingest/text",
        json={
            "text": "JavaScript is a versatile programming language created by Brendan Eich in 1995. "
            "It is primarily used for web development and runs in web browsers.",
            "title": "JavaScript Programming",
            "metadata": {"source": "test", "topic": "javascript"},
        },
    )
    doc_id_2 = response2.json()["document_id"]

    return {"python": doc_id_1, "javascript": doc_id_2}


@pytest.mark.asyncio
async def test_rag_search_basic(client: AsyncClient, ingested_documents):
    """Test basic RAG search functionality."""
    response = await client.post(
        "/rag/search",
        json={
            "query": "Who created Python and when?",
            "top_k": 3,
            "use_mmr": True,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert len(data["results"]) > 0

    # First result should be relevant to Python
    first_result = data["results"][0]
    assert "text" in first_result
    assert "similarity_score" in first_result
    assert "document_id" in first_result


@pytest.mark.asyncio
async def test_rag_search_with_document_filter(client: AsyncClient, ingested_documents):
    """Test RAG search with document ID filter."""
    python_doc_id = ingested_documents["python"]

    response = await client.post(
        "/rag/search",
        json={
            "query": "programming language",
            "top_k": 5,
            "use_mmr": False,
            "document_ids": [python_doc_id],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "results" in data

    # All results should be from the Python document
    for result in data["results"]:
        assert result["document_id"] == python_doc_id


@pytest.mark.asyncio
async def test_rag_search_javascript_query(client: AsyncClient, ingested_documents):
    """Test RAG search for JavaScript-related content."""
    response = await client.post(
        "/rag/search",
        json={
            "query": "What is JavaScript used for?",
            "top_k": 3,
            "use_mmr": True,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert len(data["results"]) > 0

    # Results should mention JavaScript or web development
    first_result_text = data["results"][0]["text"].lower()
    assert "javascript" in first_result_text or "web" in first_result_text


@pytest.mark.asyncio
async def test_rag_search_empty_query_validation(client: AsyncClient):
    """Test that empty query is rejected."""
    response = await client.post(
        "/rag/search",
        json={"query": ""},
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_rag_search_with_mmr_disabled(client: AsyncClient, ingested_documents):
    """Test RAG search with MMR diversity disabled."""
    response = await client.post(
        "/rag/search",
        json={
            "query": "programming language creator",
            "top_k": 3,
            "use_mmr": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert len(data["results"]) > 0
