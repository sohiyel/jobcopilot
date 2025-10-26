"""Integration tests for RAG ingestion endpoints."""

import io
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_rag_ingest_text(client: AsyncClient):
    """Test ingesting plain text into RAG."""
    response = await client.post(
        "/rag/ingest/text",
        json={
            "text": "Python is a high-level, interpreted programming language. "
            "It was created by Guido van Rossum and first released in 1991.",
            "title": "Introduction to Python Programming",
            "metadata": {
                "source": "integration_test",
                "topic": "programming",
            },
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data
    assert "chunks_created" in data
    assert data["chunks_created"] > 0
    assert "title" in data
    assert data["title"] == "Introduction to Python Programming"


@pytest.mark.asyncio
async def test_rag_ingest_multiple_texts(client: AsyncClient):
    """Test ingesting multiple text documents."""
    # Ingest first document
    response1 = await client.post(
        "/rag/ingest/text",
        json={
            "text": "JavaScript is a versatile programming language primarily used for web development. "
            "It was created by Brendan Eich in 1995.",
            "title": "Introduction to JavaScript",
            "metadata": {"source": "integration_test", "topic": "programming"},
        },
    )

    assert response1.status_code == 200
    data1 = response1.json()
    doc_id_1 = data1["document_id"]

    # Ingest second document
    response2 = await client.post(
        "/rag/ingest/text",
        json={
            "text": "TypeScript is a superset of JavaScript that adds static typing. "
            "It was developed by Microsoft and first released in 2012.",
            "title": "Introduction to TypeScript",
            "metadata": {"source": "integration_test", "topic": "programming"},
        },
    )

    assert response2.status_code == 200
    data2 = response2.json()
    doc_id_2 = data2["document_id"]

    # Documents should have different IDs
    assert doc_id_1 != doc_id_2


@pytest.mark.asyncio
async def test_rag_ingest_file(client: AsyncClient):
    """Test ingesting a file into RAG."""
    # Create a test file in memory
    file_content = b"""Retrieval-Augmented Generation (RAG)

RAG is a technique that combines the power of large language models with external knowledge retrieval.
It works by first retrieving relevant documents from a knowledge base, then using those documents as context
for the language model to generate more accurate and informed responses.

Benefits of RAG:
- Reduces hallucinations by grounding responses in factual data
- Allows models to access up-to-date information
- Enables domain-specific knowledge without fine-tuning
"""

    files = {"file": ("test_document.txt", io.BytesIO(file_content), "text/plain")}

    response = await client.post("/rag/ingest/file", files=files)

    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data
    assert "chunks_created" in data
    assert data["chunks_created"] > 0


@pytest.mark.asyncio
async def test_rag_ingest_empty_text_validation(client: AsyncClient):
    """Test that empty text is rejected."""
    response = await client.post(
        "/rag/ingest/text",
        json={"text": ""},
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_rag_ingest_url_invalid_validation(client: AsyncClient):
    """Test that invalid URL is rejected."""
    response = await client.post(
        "/rag/ingest/url",
        json={"url": "not-a-valid-url"},
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
